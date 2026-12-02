import { useCallback, useEffect, useRef } from "react";
import * as fabric from "fabric";
import { ESCALA_PX_POR_METRO } from "../../hooks/useFabricCanvas";
import { api } from "../../api/client";

/**
 * Hook que gere a alça verde interactiva para editar curvas Bezier de condutos.
 */
export function useCanvasCurveHandle(fabricCanvasRef, pronto, toast) {
  const activeCurveHandleRef = useRef(null);

  const removerAlcaCurva = useCallback(() => {
    const canvas = fabricCanvasRef.current;
    if (activeCurveHandleRef.current && canvas) {
      canvas.remove(activeCurveHandleRef.current);
      activeCurveHandleRef.current = null;
      canvas.requestRenderAll();
    }
  }, [fabricCanvasRef]);

  useEffect(() => {
    const canvas = fabricCanvasRef.current;
    if (!pronto || !canvas) return;

    function atualizarAlcaCurva(target) {
      removerAlcaCurva();

      if (target?.data?.isConnectionGlow) {
        const realPath = canvas.getObjects().find(
          (o) => o.data?.isConnection && o.data.connectionId === target.data.connectionId
        );
        if (realPath) target = realPath;
      }

      if (!target || !target.data?.isConnection) return;

      let c1_x = target.data.c1_x;
      let c1_y = target.data.c1_y;

      if (c1_x == null || c1_y == null) {
        const pathArr = target.path;
        if (!pathArr || pathArr.length < 2) return;

        const origX = pathArr[0][1];
        const origY = pathArr[0][2];
        const lastIdx = pathArr.length - 1;
        const cmd = pathArr[lastIdx];
        const destX = cmd[0] === "Q" ? cmd[3] : cmd[1];
        const destY = cmd[0] === "Q" ? cmd[4] : cmd[2];

        c1_x = (origX + destX) / (2 * ESCALA_PX_POR_METRO);
        c1_y = -(origY + destY) / (2 * ESCALA_PX_POR_METRO);
      }

      const px = c1_x * ESCALA_PX_POR_METRO;
      const py = -c1_y * ESCALA_PX_POR_METRO;

      const handle = new fabric.Circle({
        left: px,
        top: py,
        radius: 7,
        fill: "#22c55e",
        stroke: "#ffffff",
        strokeWidth: 2,
        originX: "center",
        originY: "center",
        hasBorders: false,
        hasControls: false,
        hoverCursor: "move",
        selectable: true,
        evented: true,
      });

      handle.data = {
        isCurveHandle: true,
        connectionId: target.data.connectionId,
      };

      handle.on("moving", () => {
        const hx = handle.left;
        const hy = handle.top;
        const connObj = target;
        const glowObj = canvas.getObjects().find(
          (o) => o.data?.isConnectionGlow && o.data?.connectionId === target.data.connectionId
        );

        if (connObj?.path) {
          const origX = connObj.path[0][1];
          const origY = connObj.path[0][2];
          const destIndex = connObj.path.length - 1;
          const destX = connObj.path[destIndex][3] ?? connObj.path[destIndex][1];
          const destY = connObj.path[destIndex][4] ?? connObj.path[destIndex][2];

          const newPathStr = `M ${origX} ${origY} Q ${hx} ${hy} ${destX} ${destY}`;
          const newPath = new fabric.Path(newPathStr).path;

          connObj.set({ path: newPath });
          connObj.setCoords();
          if (glowObj) {
            glowObj.set({ path: newPath });
            glowObj.setCoords();
          }
        }
        canvas.requestRenderAll();
      });

      handle.on("modified", async () => {
        const worldX = handle.left / ESCALA_PX_POR_METRO;
        const worldY = -handle.top / ESCALA_PX_POR_METRO;
        try {
          await api.atualizarConexao(target.data.connectionId, {
            c1_x: worldX,
            c1_y: worldY,
          });
          target.data.c1_x = worldX;
          target.data.c1_y = worldY;
          if (target.electricalData) {
            target.electricalData.c1_x = worldX;
            target.electricalData.c1_y = worldY;
          }
          toast.success("Curva do conduto guardada");
        } catch (err) {
          toast.error(`Erro ao guardar curva: ${err.message}`);
        }
      });

      canvas.add(handle);
      canvas.bringObjectToFront(handle);
      activeCurveHandleRef.current = handle;
      canvas.requestRenderAll();
    }

    function onSelectionCreated(e) {
      atualizarAlcaCurva(e.selected?.[0]);
    }
    function onSelectionUpdated(e) {
      atualizarAlcaCurva(e.selected?.[0]);
    }
    function onSelectionCleared() {
      removerAlcaCurva();
    }

    canvas.on("selection:created", onSelectionCreated);
    canvas.on("selection:updated", onSelectionUpdated);
    canvas.on("selection:cleared", onSelectionCleared);

    return () => {
      canvas.off("selection:created", onSelectionCreated);
      canvas.off("selection:updated", onSelectionUpdated);
      canvas.off("selection:cleared", onSelectionCleared);
    };
  }, [pronto, fabricCanvasRef, removerAlcaCurva, toast]);

  return { removerAlcaCurva };
}
