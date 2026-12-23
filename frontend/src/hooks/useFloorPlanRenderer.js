/**
 * useFloorPlanRenderer.js — Renderização de planta, componentes, conexões e divisões.
 * Extraído de useFabricCanvas.js para melhor organização.
 *
 * Depende de: useMagneticSnap (ESCALA_PX_POR_METRO, indexarLinhasGeometria)
 */
import { useCallback, useRef } from "react";
import * as fabric from "fabric";
import { ESCALA_PX_POR_METRO, indexarLinhasGeometria } from "./useMagneticSnap";
import { criarGrupoComponente } from "./floorPlanComponentFactory";

const LIMITE_OBJETOS_INDIVIDUAIS = 2000;

/**
 * Hook com as funções de renderização da planta, componentes, conexões e divisões.
 */
export function useFloorPlanRenderer(fabricCanvasRef, geometriaRef, floorPlanGroupRef, floorPlanScaleRef, floorPlanClipRectRef, floorPlanModeRef, wallLinesSpatialGridRef) {
  /** Modo individual: fabric.Lines num fabric.Group */
  const _desenharGeometriaIndividual = useCallback((geometria, totalObjetos, canvas) => {
    const attrs = { stroke: "#4b5563", strokeWidth: 1.5, strokeUniform: true, selectable: false, evented: false };
    const dxfObjects = [];

    (geometria.linhas || []).forEach((l) => {
      dxfObjects.push(new fabric.Line(
        [l.x1 * ESCALA_PX_POR_METRO, -l.y1 * ESCALA_PX_POR_METRO, l.x2 * ESCALA_PX_POR_METRO, -l.y2 * ESCALA_PX_POR_METRO],
        attrs
      ));
    });

    (geometria.polilinhas || []).forEach((poli) => {
      if (!poli.pontos || poli.pontos.length < 2) return;
      for (let i = 0; i < poli.pontos.length - 1; i++) {
        const p1 = poli.pontos[i], p2 = poli.pontos[i + 1];
        dxfObjects.push(new fabric.Line(
          [p1.x * ESCALA_PX_POR_METRO, -p1.y * ESCALA_PX_POR_METRO, p2.x * ESCALA_PX_POR_METRO, -p2.y * ESCALA_PX_POR_METRO],
          attrs
        ));
      }
      if (poli.fechada && poli.pontos.length > 2) {
        const pLast = poli.pontos[poli.pontos.length - 1], pFirst = poli.pontos[0];
        dxfObjects.push(new fabric.Line(
          [pLast.x * ESCALA_PX_POR_METRO, -pLast.y * ESCALA_PX_POR_METRO, pFirst.x * ESCALA_PX_POR_METRO, -pFirst.y * ESCALA_PX_POR_METRO],
          attrs
        ));
      }
    });

    (geometria.circulos || []).forEach((c) => {
      dxfObjects.push(new fabric.Circle({
        left: c.cx * ESCALA_PX_POR_METRO - c.raio * ESCALA_PX_POR_METRO,
        top: -c.cy * ESCALA_PX_POR_METRO - c.raio * ESCALA_PX_POR_METRO,
        radius: c.raio * ESCALA_PX_POR_METRO,
        fill: "transparent", stroke: "#4b5563", strokeWidth: 1.5, strokeUniform: true, selectable: false, evented: false,
      }));
    });

    const grupo = new fabric.Group(dxfObjects, {
      selectable: true, evented: true, hoverCursor: "pointer",
      cornerColor: "#ffa62b", cornerStrokeColor: "#ffa62b", borderColor: "#ffa62b80",
      cornerSize: 7, cornerStyle: "circle", transparentCorners: false, padding: 2,
    });
    grupo.electricalData = { type: "floorplan" };
    floorPlanGroupRef.current = grupo;
    canvas.add(grupo);
    canvas.sendObjectToBack(grupo);
    return { modo: "individual", totalObjetos, group: grupo };
  }, [floorPlanGroupRef]);

  /** Modo agrupado: guarda dados para render nativo 2D + invisible rect */
  const _desenharGeometriaAgrupada = useCallback((geometria, totalObjetos, canvas) => {
    const converter = (x, y) => ({ px: x * ESCALA_PX_POR_METRO, py: -y * ESCALA_PX_POR_METRO });
    const data = { linhas: [], polilinhas: [], circulos: [] };

    (geometria.linhas || []).forEach((l) => {
      const p1 = converter(l.x1, l.y1), p2 = converter(l.x2, l.y2);
      data.linhas.push({ x1: p1.px, y1: p1.py, x2: p2.px, y2: p2.py });
    });

    (geometria.polilinhas || []).forEach((poli) => {
      if (!poli.pontos || poli.pontos.length < 2) return;
      const pts = poli.pontos.map((p) => { const c = converter(p.x, p.y); return { x: c.px, y: c.py }; });
      data.polilinhas.push({ pontos: pts, fechada: poli.fechada });
    });

    (geometria.circulos || []).forEach((c) => {
      const cx = c.cx * ESCALA_PX_POR_METRO, cy = -c.cy * ESCALA_PX_POR_METRO, r = c.raio * ESCALA_PX_POR_METRO;
      if (r >= 0.5) data.circulos.push({ cx, cy, raio: r });
    });

    geometriaRef.current = data;

    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const l of data.linhas) {
      if (l.x1 < minX) minX = l.x1;
      if (l.y1 < minY) minY = l.y1;
      if (l.x2 > maxX) maxX = l.x2;
      if (l.y2 > maxY) maxY = l.y2;
    }
    for (const p of data.polilinhas) {
      for (const pt of p.pontos) {
        if (pt.x < minX) minX = pt.x;
        if (pt.y < minY) minY = pt.y;
        if (pt.x > maxX) maxX = pt.x;
        if (pt.y > maxY) maxY = pt.y;
      }
    }
    for (const c of data.circulos) {
      if (c.cx - c.raio < minX) minX = c.cx - c.raio;
      if (c.cy - c.raio < minY) minY = c.cy - c.raio;
      if (c.cx + c.raio > maxX) maxX = c.cx + c.raio;
      if (c.cy + c.raio > maxY) maxY = c.cy + c.raio;
    }

    const bboxWidth = maxX - minX || 100;
    const bboxHeight = maxY - minY || 100;

    const invisRect = new fabric.Rect({
      left: minX, top: minY, width: bboxWidth, height: bboxHeight,
      fill: "rgba(0,0,0,0.005)", stroke: "transparent",
      selectable: true, evented: true, hoverCursor: "pointer",
      cornerColor: "#ffa62b", cornerStrokeColor: "#ffa62b", borderColor: "#ffa62b80",
      cornerSize: 7, cornerStyle: "circle", transparentCorners: false, padding: 2,
    });
    invisRect._floorPlanInitialLeft = minX;
    invisRect._floorPlanInitialTop = minY;
    invisRect.electricalData = { type: "floorplan" };
    floorPlanGroupRef.current = invisRect;
    canvas.add(invisRect);
    canvas.sendObjectToBack(invisRect);
    return { modo: "agrupado", totalObjetos };
  }, [geometriaRef, floorPlanGroupRef]);

  /**
   * Desenha a geometria da planta no canvas.
   * Modo individual (< 2000 objetos): cada linha é um fabric.Line num fabric.Group.
   * Modo agrupado (>= 2000 objetos): render nativo 2D context + invisible rect.
   */
  const desenharGeometria = useCallback((geometria) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas || !geometria) {
      geometriaRef.current = null;
      floorPlanGroupRef.current = null;
      floorPlanScaleRef.current = 1;
      floorPlanClipRectRef.current = null;
      floorPlanModeRef.current = null;
      return { modo: "individual", totalObjetos: 0 };
    }

    floorPlanScaleRef.current = 1;
    floorPlanClipRectRef.current = null;

    // Indexar linhas para magnetic snap
    indexarLinhasGeometria(geometria, wallLinesSpatialGridRef);

    geometriaRef.current = null;

    const nLinhas = (geometria.linhas || []).length;
    let nSegmentosPoli = 0;
    (geometria.polilinhas || []).forEach((poli) => {
      if (!poli.pontos || poli.pontos.length < 2) return;
      nSegmentosPoli += poli.pontos.length - 1;
      if (poli.fechada && poli.pontos.length > 2) nSegmentosPoli += 1;
    });
    const nCirculos = (geometria.circulos || []).length;
    const totalObjetos = nLinhas + nSegmentosPoli + nCirculos;

    if (totalObjetos >= LIMITE_OBJETOS_INDIVIDUAIS) {
      floorPlanModeRef.current = "agrupado";
      return _desenharGeometriaAgrupada(geometria, totalObjetos, canvas);
    } else {
      floorPlanModeRef.current = "individual";
      geometriaRef.current = structuredClone(geometria);
      return _desenharGeometriaIndividual(geometria, totalObjetos, canvas);
    }
  }, [fabricCanvasRef, geometriaRef, floorPlanGroupRef, floorPlanScaleRef, floorPlanClipRectRef, floorPlanModeRef, wallLinesSpatialGridRef, _desenharGeometriaAgrupada, _desenharGeometriaIndividual]);

  const componentObjectsMapRef = useRef(new Map());
  const connectionObjectsMapRef = useRef(new Map());

  const registrarConexaoNoMap = (origemId, destinoId, pathObj) => {
    if (!connectionObjectsMapRef.current.has(origemId)) {
      connectionObjectsMapRef.current.set(origemId, new Set());
    }
    if (!connectionObjectsMapRef.current.has(destinoId)) {
      connectionObjectsMapRef.current.set(destinoId, new Set());
    }
    connectionObjectsMapRef.current.get(origemId).add(pathObj);
    connectionObjectsMapRef.current.get(destinoId).add(pathObj);
  };

  /**
   * Atualiza as coordenadas dos paths ligados a um componente específico em tempo real durante o arraste.
   * Utiliza connectionObjectsMapRef para lookup O(1) e evita alocações desnecessárias.
   */
  const atualizarLinhasDoComponente = useCallback((componentId, left, top) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return;

    const conexoesDoComp = connectionObjectsMapRef.current.get(componentId);
    if (!conexoesDoComp || conexoesDoComp.size === 0) return;

    conexoesDoComp.forEach((obj) => {
      const pathArr = obj.path;
      if (!pathArr || pathArr.length < 2) return;

      let origX = pathArr[0][1];
      let origY = pathArr[0][2];

      const lastIdx = pathArr.length - 1;
      const targetCmd = pathArr[lastIdx];
      let destX = targetCmd[0] === "Q" ? targetCmd[3] : targetCmd[1];
      let destY = targetCmd[0] === "Q" ? targetCmd[4] : targetCmd[2];

      if (obj.data.origemId === componentId) {
        origX = left;
        origY = top;
      }
      if (obj.data.destinoId === componentId) {
        destX = left;
        destY = top;
      }

      let minX, maxX, minY, maxY;
      if (targetCmd[0] === "Q") {
        const hx = targetCmd[1];
        const hy = targetCmd[2];
        pathArr[0][1] = origX;
        pathArr[0][2] = origY;
        pathArr[lastIdx][3] = destX;
        pathArr[lastIdx][4] = destY;
        minX = Math.min(origX, destX, hx);
        maxX = Math.max(origX, destX, hx);
        minY = Math.min(origY, destY, hy);
        maxY = Math.max(origY, destY, hy);
      } else {
        pathArr[0][1] = origX;
        pathArr[0][2] = origY;
        pathArr[1][1] = destX;
        pathArr[1][2] = destY;
        minX = Math.min(origX, destX);
        maxX = Math.max(origX, destX);
        minY = Math.min(origY, destY);
        maxY = Math.max(origY, destY);
      }

      const w = Math.max(maxX - minX, 1);
      const h = Math.max(maxY - minY, 1);
      // Os pontos do path estão em coordenadas absolutas do canvas: o pathOffset
      // tem de ser o centro da caixa nesse espaço (e não w/2, h/2), senão o cabo
      // é desenhado deslocado de (minX, minY) após arrastar um componente.
      const centro = new fabric.Point(minX + w / 2, minY + h / 2);
      obj.set({ width: w, height: h, pathOffset: centro });
      obj.setPositionByOrigin(centro, "center", "center");
      obj.setCoords();
    });
    canvas.requestRenderAll();
  }, [fabricCanvasRef]);

  /**
   * Desenha um componente elétrico no canvas.
   * Anexa evento 'moving' para atualizar conexões em tempo real.
   */
  const desenhorComponente = useCallback((componente, { onModified } = {}) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return null;
    const grupo = criarGrupoComponente(componente, onModified);
    componentObjectsMapRef.current.set(componente.id, grupo);

    // Atualizar conexões em tempo real durante o arraste
    grupo.on("moving", () => {
      atualizarLinhasDoComponente(componente.id, grupo.left, grupo.top);
    });
    canvas.add(grupo);
    return grupo;
  }, [fabricCanvasRef, atualizarLinhasDoComponente]);

  /**
   * Desenha uma conexão (conduto) entre dois componentes como um fabric.Path (reta ou curva).
   */
  const desenharConexao = useCallback((conexao, componentes) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return null;

    const origem = componentes.find((c) => c.id === conexao.origem_id);
    const destino = componentes.find((c) => c.id === conexao.destino_id);
    if (!origem || !destino) return null;

    const x1 = origem.x * ESCALA_PX_POR_METRO;
    const y1 = -origem.y * ESCALA_PX_POR_METRO;
    const x2 = destino.x * ESCALA_PX_POR_METRO;
    const y2 = -destino.y * ESCALA_PX_POR_METRO;

    const c1_x = conexao.c1_x != null ? conexao.c1_x * ESCALA_PX_POR_METRO : null;
    const c1_y = conexao.c1_y != null ? -conexao.c1_y * ESCALA_PX_POR_METRO : null;

    const isCurved = c1_x != null && c1_y != null;
    const pathData = isCurved
      ? `M ${x1} ${y1} Q ${c1_x} ${c1_y} ${x2} ${y2}`
      : `M ${x1} ${y1} L ${x2} ${y2}`;

    const isSubterraneo = conexao.localizacao === "subterraneo";
    const strokeDashArray = isSubterraneo ? [8, 4] : null;

    // Hit-target transparente para facilitar seleção de condutos estreitos.
    // perPixelTargetFind: hit-testing por PIXEL do traço (14px), sem bounding box
    // retangular — resolve o problema de clicar num conduto e selecionar outro
    // quando os bounding boxes de condutos próximos/cruzados se sobrepõem.
    const glowPath = new fabric.Path(pathData, {
      stroke: "rgba(0, 0, 0, 0.02)", // alpha > 0 (margem segura) para o teste de pixel funcionar
      strokeWidth: 14,
      fill: "transparent",
      selectable: true,
      evented: true,
      perPixelTargetFind: true,
      hasBorders: false,
      hasControls: false,
      hoverCursor: "pointer",
    });
    glowPath.data = {
      isConnectionGlow: true,
      connectionId: conexao.id,
      origemId: conexao.origem_id,
      destinoId: conexao.destino_id,
    };

    // Delegação: clicar no glow seleciona o conduto visível real (pathObj)
    glowPath.on("selected", () => {
      const realPath = canvas.getObjects().find(
        (o) => o.data?.isConnection && o.data.connectionId === glowPath.data.connectionId
      );
      if (realPath && realPath !== glowPath) {
        canvas.setActiveObject(realPath);
        canvas.requestRenderAll();
      }
    });

    // Objeto Path principal do conduto
    const pathObj = new fabric.Path(pathData, {
      stroke: "#000000",
      strokeWidth: 3,
      strokeDashArray,
      fill: "transparent",
      selectable: true,
      evented: true,
      // Hit-testing por pixel: só o traço real (3px) é clicável, nunca o
      // bounding box retangular — condutos cruzados não roubam cliques
      perPixelTargetFind: true,
      hoverCursor: "pointer",
      hasBorders: false,
      hasControls: false,
      padding: 6,
    });

    pathObj.data = {
      isConnection: true,
      connectionId: conexao.id,
      origemId: conexao.origem_id,
      destinoId: conexao.destino_id,
      tipoCabo: conexao.tipo_cabo,
      isCurved,
      c1_x: conexao.c1_x,
      c1_y: conexao.c1_y,
    };

    pathObj.electricalData = {
      type: "conduto",
      connectionId: conexao.id,
      origemId: conexao.origem_id,
      destinoId: conexao.destino_id,
      tipoCabo: conexao.tipo_cabo || "",
      localizacao: conexao.localizacao || "teto_parede",
      circuitos_bloqueados: conexao.circuitos_bloqueados || [],
      c1_x: conexao.c1_x,
      c1_y: conexao.c1_y,
    };

    // Mudança de cor: vermelho quando selecionado, preto quando desselecionado
    pathObj.on("selected", () => {
      pathObj.set("stroke", "#ef4444");
      canvas.requestRenderAll();
    });
    pathObj.on("deselected", () => {
      pathObj.set("stroke", "#000000");
      canvas.requestRenderAll();
    });

    canvas.add(glowPath);
    canvas.add(pathObj);
    canvas.sendObjectToBack(glowPath);
    canvas.sendObjectToBack(pathObj);

    registrarConexaoNoMap(conexao.origem_id, conexao.destino_id, pathObj);
    if (glowPath) registrarConexaoNoMap(conexao.origem_id, conexao.destino_id, glowPath);

    return pathObj;
  }, [fabricCanvasRef]);

  /**
   * Atualiza as posições de todas as conexões no canvas.
   * Reutiliza objetos existentes quando possível (evita flickering).
   */
  const atualizarConexoes = useCallback((conexoes, componentes) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return;

    const existingLines = new Map();
    const existingIds = new Set();
    canvas.getObjects().forEach((obj) => {
      if (obj.data?.isConnection) {
        existingLines.set(obj.data.connectionId, { ...(existingLines.get(obj.data.connectionId) || {}), line: obj });
        existingIds.add(obj.data.connectionId);
      } else if (obj.data?.isConnectionGlow) {
        existingLines.set(obj.data.connectionId, { ...(existingLines.get(obj.data.connectionId) || {}), glow: obj });
        existingIds.add(obj.data.connectionId);
      }
    });

    const targetIds = new Set(conexoes.map((c) => c.id));

    // Remover conexões que já não existem
    for (const id of existingIds) {
      if (!targetIds.has(id)) {
        const entry = existingLines.get(id);
        if (entry?.line) canvas.remove(entry.line);
        if (entry?.glow) canvas.remove(entry.glow);
      }
    }

    const compMap = new Map(componentes.map((c) => [c.id, c]));

    conexoes.forEach((con) => {
      const origem = compMap.get(con.origem_id);
      const destino = compMap.get(con.destino_id);
      if (!origem || !destino) return;

      const x1 = origem.x * ESCALA_PX_POR_METRO;
      const y1 = -origem.y * ESCALA_PX_POR_METRO;
      const x2 = destino.x * ESCALA_PX_POR_METRO;
      const y2 = -destino.y * ESCALA_PX_POR_METRO;

      const c1_x = con.c1_x != null ? con.c1_x * ESCALA_PX_POR_METRO : null;
      const c1_y = con.c1_y != null ? -con.c1_y * ESCALA_PX_POR_METRO : null;
      const isCurved = c1_x != null && c1_y != null;

      const pathDataString = isCurved
        ? `M ${x1} ${y1} Q ${c1_x} ${c1_y} ${x2} ${y2}`
        : `M ${x1} ${y1} L ${x2} ${y2}`;

      const isSubterraneo = con.localizacao === "subterraneo";
      const strokeDashArray = isSubterraneo ? [8, 4] : null;

      const existing = existingLines.get(con.id);
      if (existing?.line) {
        const tempPath = new fabric.Path(pathDataString);
        existing.line.set({
          path: tempPath.path,
          left: tempPath.left,
          top: tempPath.top,
          width: tempPath.width,
          height: tempPath.height,
          pathOffset: tempPath.pathOffset,
          strokeDashArray,
        });
        existing.line.data = {
          ...existing.line.data,
          isCurved,
          c1_x: con.c1_x,
          c1_y: con.c1_y,
        };
        existing.line.electricalData = {
          type: "conduto",
          connectionId: con.id,
          origemId: con.origem_id,
          destinoId: con.destino_id,
          tipoCabo: con.tipo_cabo || "",
          localizacao: con.localizacao || "teto_parede",
          circuitos_bloqueados: con.circuitos_bloqueados || [],
          c1_x: con.c1_x,
          c1_y: con.c1_y,
        };
        existing.line.setCoords();
        registrarConexaoNoMap(con.origem_id, con.destino_id, existing.line);

        if (existing.glow) {
          existing.glow.set({
            path: tempPath.path,
            left: tempPath.left,
            top: tempPath.top,
            width: tempPath.width,
            height: tempPath.height,
            pathOffset: tempPath.pathOffset,
          });
          existing.glow.setCoords();
          registrarConexaoNoMap(con.origem_id, con.destino_id, existing.glow);
        }

        // Garantir ordem z
        canvas.sendObjectToBack(existing.line);
        canvas.sendObjectToBack(existing.glow || existing.line);
      } else {
        // Não existe ainda, desenhar novo
        desenharConexao(con, componentes);
      }
    });

    canvas.requestRenderAll();
  }, [fabricCanvasRef, desenharConexao]);

  /**
   * Encontra um componente no ponto do canvas utilizando a Map indexada componentObjectsMapRef.
   */
  const encontrarComponenteEm = useCallback((pointer, optTarget = null) => {
    if (optTarget && optTarget.data?.componentId) {
      return optTarget.data.componentId;
    }
    if (optTarget && optTarget.group?.data?.componentId) {
      return optTarget.group.data.componentId;
    }

    const ponto = new fabric.Point(pointer.x, pointer.y);
    for (const [id, obj] of componentObjectsMapRef.current.entries()) {
      if (obj.containsPoint && obj.containsPoint(ponto)) {
        return id;
      }
      const bounds = obj.getBoundingRect();
      if (pointer.x >= bounds.left && pointer.x <= bounds.left + bounds.width &&
          pointer.y >= bounds.top && pointer.y <= bounds.top + bounds.height) {
        return id;
      }
    }
    return null;
  }, []);

  /**
   * Desenha uma divisão (room) como retângulo semi-transparente no canvas.
   */
  const desenharRoom = useCallback((room, { onModified } = {}) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return;

    let geojson;
    try {
      geojson = JSON.parse(room.poligono_geojson);
    } catch {
      console.error("Erro ao fazer parse do GeoJSON da room:", room.poligono_geojson);
      return;
    }

    const coords = geojson.coordinates?.[0];
    if (!coords || coords.length < 4) return;

    // Polígono completo (as divisões importadas podem ter mais de 4 vértices;
    // antes usava-se só o 1.º e o 3.º ponto como cantos de um retângulo).
    const pontos = coords.map(([x, y]) => ({ x: x * ESCALA_PX_POR_METRO, y: -y * ESCALA_PX_POR_METRO }));
    const fechado = pontos.length > 1
      && pontos[0].x === pontos[pontos.length - 1].x && pontos[0].y === pontos[pontos.length - 1].y;
    const vertices = fechado ? pontos.slice(0, -1) : pontos;
    const xs = vertices.map((p) => p.x), ys = vertices.map((p) => p.y);
    const left = Math.min(...xs), top = Math.min(...ys);
    const width = Math.max(...xs) - left, height = Math.max(...ys) - top;

    if (width < 2 || height < 2) return;

    const rect = new fabric.Polygon(vertices, {
      fill: "rgba(59, 130, 246, 0.05)",
      stroke: "rgba(59, 130, 246, 0.3)",
      strokeWidth: 1.5,
      strokeDashArray: [5, 5],
      cornerColor: "#ffa62b",
      cornerStrokeColor: "#ffa62b",
      borderColor: "#ffa62b80",
      cornerSize: 6,
      cornerStyle: "circle",
      transparentCorners: false,
      padding: 2,
      selectable: true,
      evented: true,
      hoverCursor: "pointer",
    });
    rect.data = { roomId: room.id };

    // Rótulo no centro da divisão, com a largura dela (quebra de linha) para não
    // alargar o grupo: o handler de "modified" lê a posição da divisão em
    // grupo.left/top. Antes o rótulo ficava na origem (0,0) do mundo e o grupo
    // era depois deslocado, arrastando o retângulo para fora da planta.
    const label = new fabric.Textbox(room.nome || "Divisão", {
      width: Math.max(width - 6, 10),
      fontSize: 12,
      fill: "#ffa62b",
      fontWeight: "bold",
      textAlign: "center",
      originX: "center",
      originY: "center",
      left: left + width / 2,
      top: top + height / 2,
    });

    const group = new fabric.Group([rect, label], {
      selectable: true, evented: true, lockRotation: true,
    });
    group.setControlsVisibility({ mtr: false }); // a rotação não é gravada
    group.data = { roomId: room.id };

    if (onModified) {
      // Aplica a deslocação/escala do grupo aos vértices originais e entrega o
      // polígono resultante em coordenadas do mundo (anel fechado, como no GeoJSON).
      const origem = { left: group.left, top: group.top };
      group.on("modified", () => {
        const sx = group.scaleX || 1, sy = group.scaleY || 1;
        const arred = (v) => Math.round(v * 10000) / 10000;
        const coordenadas = coords.map(([x, y]) => [
          arred((group.left + (x * ESCALA_PX_POR_METRO - origem.left) * sx) / ESCALA_PX_POR_METRO),
          arred(-(group.top + (-y * ESCALA_PX_POR_METRO - origem.top) * sy) / ESCALA_PX_POR_METRO),
        ]);
        onModified(group, coordenadas);
      });
    }

    canvas.add(group);
    // Logo acima da planta e por baixo dos componentes: uma divisão por cima
    // taparia os cliques nos símbolos que estão dentro dela.
    const planta = floorPlanGroupRef.current;
    const indicePlanta = planta ? canvas.getObjects().indexOf(planta) : -1;
    if (indicePlanta >= 0) canvas.moveObjectTo(group, indicePlanta + 1);
  }, [fabricCanvasRef, floorPlanGroupRef]);

  /**
   * Limpa o canvas (remove todos os objetos, exceto o fundo).
   */
  const limpar = useCallback(() => {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return;
    canvas.clear();
    canvas.backgroundColor = (() => {
      try { return getComputedStyle(document.documentElement).getPropertyValue("--bg-canvas").trim() || "#e8ecf0"; }
      catch { return "#e8ecf0"; }
    })();
    componentObjectsMapRef.current.clear();
    connectionObjectsMapRef.current.clear();
    geometriaRef.current = null;
    floorPlanGroupRef.current = null;
    floorPlanScaleRef.current = 1;
    floorPlanClipRectRef.current = null;
    floorPlanModeRef.current = null;
  }, [fabricCanvasRef, geometriaRef, floorPlanGroupRef, floorPlanScaleRef, floorPlanClipRectRef, floorPlanModeRef]);

  /**
   * Desenha uma fita LED a partir de uma polyline de pontos.
   * Usa um fabric.Path com strokeDashArray para representar os LEDs (como conduto tracejado).
   */
  const desenharFitaLed = useCallback((pontos, componentId) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas || !pontos || pontos.length < 2) return null;

    // Converter pontos mundo → pixels
    const pts = pontos.map((p) => ({
      x: p.x * ESCALA_PX_POR_METRO,
      y: -p.y * ESCALA_PX_POR_METRO,
    }));

    // Path da polyline
    const pathParts = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`);
    const pathStr = pathParts.join(' ');

    // Glow transparente para facilitar seleção (como conduto)
    const glow = new fabric.Path(pathStr, {
      stroke: "rgba(0,0,0,0.001)",
      strokeWidth: 14,
      fill: "transparent",
      selectable: false,
      evented: false,
    });
    glow.data = { componentId, isLedStripGlow: true };

    // Linha tracejada laranja — o dashed representa os LEDs ao longo da fita
    const line = new fabric.Path(pathStr, {
      stroke: "#f59e0b",
      strokeWidth: 4,
      strokeDashArray: [3, 8],
      fill: "transparent",
      selectable: true,
      evented: true,
      hoverCursor: "pointer",
      hasBorders: false,
      hasControls: false,
      padding: 6,
    });
    line.data = { componentId, isLedStrip: true };
    line.electricalData = { type: "lampada_led_fita", componentId };

    // Mudança de cor: vermelho quando selecionado (como conduto)
    line.on("selected", () => {
      line.set("stroke", "#ef4444");
      canvas.requestRenderAll();
    });
    line.on("deselected", () => {
      line.set("stroke", "#f59e0b");
      canvas.requestRenderAll();
    });

    canvas.add(glow);
    canvas.add(line);
    canvas.sendObjectToBack(glow);
    canvas.sendObjectToBack(line);

    canvas.requestRenderAll();
    return line;
  }, [fabricCanvasRef]);

  return {
    desenharGeometria,
    desenharComponente: desenhorComponente,
    desenharConexao,
    atualizarConexoes,
    encontrarComponenteEm,
    desenharRoom,
    desenharFitaLed,
    limpar,
    atualizarLinhasDoComponente,
  };
}
