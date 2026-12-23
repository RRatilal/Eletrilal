import React, { useCallback, useEffect, useRef, useState } from "react";
import * as fabric from "fabric";
import { useFabricCanvas, ESCALA_PX_POR_METRO } from "../../hooks/useFabricCanvas";
import { useCanvasCurveHandle } from "./useCanvasCurveHandle";
import { useCanvasAnotacoes } from "./useCanvasAnotacoes";
import { api } from "../../api/client";
import { useToast } from "../Toast/Toast";
import "./Canvas.css";

/**
 * Área principal de desenho — ocupa toda a tela (fullscreen).
 * Suporta: drag-and-drop de componentes, modo de desenho de cabos,
 * criação e manipulação interativa de divisões (rooms),
 * Delete para apagar componentes, cabos e divisões.
 */
export default function Canvas({
  projectId,
  geometria,
  componentes,
  conexoes,
  rooms = [],
  modoCabo,
  modoFitaLed,
  plantaTravada = false,
  onComponenteCriado,
  onComponenteAtualizado,
  onComponenteApagado,
  onConexaoCriada,
  onConexaoApagada,
  onCaboOrigemSelecionada,
  onRoomAtualizada,
  onRoomApagada,
  onGeometriaAtualizada,
  onGravarUndo,
  gridVisivel,
  onCanvasRef,
  floorPlanModifications,
  floorPlanPosition,
  rotulosCircuito = null,
  anotacoes = [],
  modoAnotacao = null,
  onAnotacaoCriar,
  onAnotacaoAtualizar,
  onAnotacoesApagadas,
  onSairModoAnotacao,
}) {
  const containerRef = useRef(null);
  const canvasElRef = useRef(null);
  const appliedFloorPlanModsRef = useRef(null);
  const {
    fabricCanvasRef, pronto,
    desenharGeometria, desenharComponente, desenharFitaLed,
    desenharConexao, desenharRoom, atualizarConexoes, encontrarComponenteEm,
    limpar, setGridVisible, carregarFiacao, ocultarFiacao, toggleFloorPlanLock, exportarPNG,
    definirRotulosCircuito,
    geometriaRef, floorPlanGroupRef, floorPlanScaleRef,
    floorPlanClipRectRef, floorPlanModeRef,
  } = useFabricCanvas(canvasElRef, containerRef);
  const desenhadosRef = useRef(new Set());
  const ultimosCabosRef = useRef([]); // IDs dos cabos criados no modo actual
  const toast = useToast();
  const [caboOrigem, setCaboOrigem] = useState(null);
  const [fitaLedPontos, setFitaLedPontos] = useState([]);
  const fitaLedPontosRef = useRef([]);
  useEffect(() => { fitaLedPontosRef.current = fitaLedPontos; }, [fitaLedPontos]);
  const fitaLedTempLine = useRef(null);
  const fitaLedTempCircles = useRef([]);
  // Definida mais abaixo (precisa do callbacksRef); o pai chama-a pelo onCanvasRef.
  const apagarSelecaoRef = useRef(null);

  // Cotas e textos sobre a planta
  const { sincronizarAnotacoes } = useCanvasAnotacoes({
    fabricCanvasRef,
    pronto,
    anotacoes,
    modo: modoAnotacao,
    onCriar: onAnotacaoCriar,
    onAtualizar: onAnotacaoAtualizar,
    onApagar: onAnotacoesApagadas,
    onSairModo: onSairModoAnotacao,
  });

  // Números dos circuitos junto aos componentes (null = ocultos)
  useEffect(() => {
    if (pronto) definirRotulosCircuito(rotulosCircuito);
  }, [pronto, rotulosCircuito, definirRotulosCircuito]);

  // Forward do fabricCanvasRef e refs do floor plan para o componente pai
  useEffect(() => {
    if (pronto && fabricCanvasRef.current && onCanvasRef) {
      onCanvasRef({
        canvas: fabricCanvasRef.current,
        exportarPNG,
        carregarFiacao,
        ocultarFiacao,
        toggleFloorPlanLock,
        geometriaRef,
        floorPlanGroupRef,
        floorPlanScaleRef,
        floorPlanClipRectRef,
        floorPlanModeRef,
        apagarSelecao: () => apagarSelecaoRef.current?.() ?? false,
      });
    }
  }, [pronto, fabricCanvasRef, exportarPNG, carregarFiacao, ocultarFiacao, toggleFloorPlanLock, geometriaRef, floorPlanGroupRef,
      floorPlanScaleRef, floorPlanClipRectRef, floorPlanModeRef, onCanvasRef]);

  // ─── Alça Interativa de Edição de Curva (Condutos) ───
  useCanvasCurveHandle(fabricCanvasRef, pronto, toast);

  const componentesRef = useRef(componentes);
  useEffect(() => { componentesRef.current = componentes; }, [componentes]);

  const desenhadasRoomsRef = useRef(new Set());
  const handleRoomModifiedRef = useRef(null);
  // Encaminha sempre para o handler mais recente (as divisões vivem mais do que o render).
  const onRoomModified = useCallback((grupo, coordenadas) => handleRoomModifiedRef.current?.(grupo, coordenadas), []);

  // ─── Duplicação de Componente com Clique Direito (Mouse Button 2) ───
  useEffect(() => {
    const canvas = fabricCanvasRef.current;
    if (!pronto || !canvas) return;

    async function handleRightClickDuplicate(options) {
      const e = options.e;
      if (!e) return;

      const isRightClick = e.button === 2 || options.button === 3;
      if (isRightClick) {
        if (typeof e.preventDefault === "function") e.preventDefault();
        if (typeof e.stopPropagation === "function") e.stopPropagation();

        const target = options.target || (canvas.findTarget ? canvas.findTarget(e) : null);
        const componentId = target?.data?.componentId || target?.group?.data?.componentId;
        if (componentId) {
          const orig = componentesRef.current.find((c) => c.id === componentId);
          if (!orig) return;

          const pointer = canvas.getScenePoint?.(e) || canvas.getPointer(e);
          const novoX = pointer.x / ESCALA_PX_POR_METRO;
          const novoY = -pointer.y / ESCALA_PX_POR_METRO;

          try {
            const novocomp = await api.criarComponente(projectId, {
              tipo: orig.tipo,
              x: novoX,
              y: novoY,
              rotacao: orig.rotacao || 0,
              scale_x: orig.scale_x || 1.0,
              scale_y: orig.scale_y || 1.0,
              potencia_w: orig.potencia_w || 0,
              rotulo: orig.rotulo || "",
              circuit_id: orig.circuit_id || null,
            });
            onComponenteCriado?.(novocomp);
            toast.success("Componente duplicado!");
          } catch (err) {
            toast.error(`Erro ao duplicar componente: ${err.message}`);
          }
        }
      }
    }

    canvas.on("mouse:down", handleRightClickDuplicate);
    return () => {
      canvas.off("mouse:down", handleRightClickDuplicate);
    };
  }, [pronto, fabricCanvasRef, projectId, onComponenteCriado, toast]);

  // Sincronizar visibilidade da grelha
  useEffect(() => {
    if (pronto) setGridVisible(gridVisivel);
  }, [gridVisivel, pronto, setGridVisible]);

  // Desenha a geometria + componentes na inicialização/alterações estruturais de geometria
  useEffect(() => {
    if (!pronto) return;
    limpar();
    desenhadosRef.current = new Set();
    desenhadasRoomsRef.current = new Set();

    // 1. Desenhar a planta DXF de fundo
    const geoResult = desenharGeometria(geometria);
    if (geoResult?.modo === "agrupado" && geoResult.totalObjetos > 0) {
      toast.info(`Planta com ${geoResult.totalObjetos.toLocaleString()} linhas — modo agrupado (sem seleção individual de linhas)`);
    }
    if (plantaTravada && floorPlanGroupRef?.current) {
      floorPlanGroupRef.current.set({
        selectable: false,
        evented: false,
        hoverCursor: "default",
      });
    }

    // 2. Divisões: o limpar() acima apagou-as e o efeito incremental de rooms
    // não volta a correr (rooms não mudou), por isso são redesenhadas aqui —
    // antes dos componentes, para ficarem por baixo deles.
    rooms.forEach((r) => {
      desenharRoom(r, { onModified: onRoomModified });
      desenhadasRoomsRef.current.add(r.id);
    });

    // 3. Desenhar componentes elétricos
    // Via ref: este efeito só corre quando a geometria muda, e um handleModified
    // capturado aqui ficaria obsoleto (undo gravaria o estado da abertura).
    const onCompModified = (grupo) => callbacksRef.current.handleModified?.(grupo);
    componentes.forEach((c) => {
      if (desenhadosRef.current.has(c.id)) return;
      desenhadosRef.current.add(c.id);
      if (c.tipo === "lampada_led_fita") {
        try {
          const rotulo = JSON.parse(c.rotulo || "{}");
          if (rotulo.pontos && rotulo.pontos.length >= 2) {
            desenharFitaLed(rotulo.pontos, c.id);
          } else {
            desenharComponente(c, { onModified: onCompModified });
          }
        } catch {
          desenharComponente(c, { onModified: onCompModified });
        }
      } else {
        desenharComponente(c, { onModified: onCompModified });
      }
    });

    // 4. Desenhar conexões elétricas (cabos)
    conexoes.forEach((con) => desenharConexao(con, componentes));

    // 4b. Cotas e textos (o limpar() acima também os tirou)
    sincronizarAnotacoes();

    // 5. Render único no fim
    fabricCanvasRef.current?.requestRenderAll();
    
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pronto, geometria]);

  // ─── Sincronização incremental de divisões (rooms) ───
  useEffect(() => {
    const canvas = fabricCanvasRef.current;
    if (!pronto || !canvas) return;

    const existingRoomObjects = canvas.getObjects().filter((o) => o.data?.roomId);
    const currentRoomIds = new Set(rooms.map((r) => r.id));

    // Remover rooms eliminadas
    existingRoomObjects.forEach((obj) => {
      if (!currentRoomIds.has(obj.data.roomId)) {
        canvas.remove(obj);
        desenhadasRoomsRef.current.delete(obj.data.roomId);
      }
    });

    // Adicionar rooms novas
    let alterou = false;
    rooms.forEach((r) => {
      if (!desenhadasRoomsRef.current.has(r.id)) {
        desenharRoom(r, { onModified: onRoomModified });
        desenhadasRoomsRef.current.add(r.id);
        alterou = true;
      }
    });

    if (alterou || existingRoomObjects.length !== currentRoomIds.size) {
      canvas.requestRenderAll();
    }
  }, [pronto, rooms, desenharRoom, fabricCanvasRef, onRoomModified]);

  // ─── Sincronizar travamento da planta (lock/unlock) ───
  useEffect(() => {
    const canvas = fabricCanvasRef.current;
    const grupo = floorPlanGroupRef?.current;
    if (!pronto || !canvas || !grupo) return;
    grupo.set({
      selectable: !plantaTravada,
      evented: !plantaTravada,
      hoverCursor: plantaTravada ? "default" : "pointer",
    });
    if (plantaTravada) {
      canvas.discardActiveObject();
    }
    canvas.requestRenderAll();
  }, [plantaTravada, pronto, fabricCanvasRef, floorPlanGroupRef]);

  // ─── Aplicar posição guardada da planta + floor plan modifications após geometria carregar ───
  useEffect(() => {
    const canvas = fabricCanvasRef.current;
    const grupo = floorPlanGroupRef?.current;
    if (!pronto || !canvas || !grupo) return;

    // Aplicar posição guardada (arrasto da planta)
    if (floorPlanPosition && (floorPlanPosition.left !== 0 || floorPlanPosition.top !== 0)) {
      grupo.set({ left: floorPlanPosition.left, top: floorPlanPosition.top });
      grupo.setCoords();
    }

    if (!floorPlanModifications) return;
    // Só aplicar uma vez por objecto de modificações
    if (appliedFloorPlanModsRef.current === floorPlanModifications) return;

    const mode = floorPlanModeRef?.current;
    if (!mode) return;

    // Re-aplicar clipPath (crop)
    if (floorPlanModifications.clipRect) {
      if (mode === "individual") {
        const clipRect = new fabric.Rect({
          left: floorPlanModifications.clipRect.left - (grupo.left || 0),
          top: floorPlanModifications.clipRect.top - (grupo.top || 0),
          width: floorPlanModifications.clipRect.width,
          height: floorPlanModifications.clipRect.height,
          originX: "left",
          originY: "top",
        });
        grupo.set("clipPath", clipRect);
        grupo.setCoords();
      } else if (mode === "agrupado" && floorPlanClipRectRef) {
        floorPlanClipRectRef.current = { ...floorPlanModifications.clipRect };
      }
    }

    // Re-aplicar escala (calibração) — modo individual
    if (floorPlanModifications.scale && floorPlanModifications.scale !== 1) {
      if (mode === "individual") {
        grupo.set({ scaleX: floorPlanModifications.scale, scaleY: floorPlanModifications.scale });
        grupo.setCoords();
      }
      // Modo agrupado: a escala já está aplicada nos dados de geometria
    }

    canvas.requestRenderAll();
    appliedFloorPlanModsRef.current = floorPlanModifications;
  }, [pronto, geometria, floorPlanModifications, floorPlanPosition, fabricCanvasRef, floorPlanGroupRef, floorPlanModeRef, floorPlanClipRectRef]);

  // Adiciona componentes criados dinamicamente
  useEffect(() => {
    if (!pronto) return;
    let adicionou = false;
    const onCompModified = (grupo) => callbacksRef.current.handleModified?.(grupo);
    componentes.forEach((c) => {
      if (desenhadosRef.current.has(c.id)) return;
      desenhadosRef.current.add(c.id);
      if (c.tipo === "lampada_led_fita") {
        try {
          const rotulo = JSON.parse(c.rotulo || "{}");
          if (rotulo.pontos && rotulo.pontos.length >= 2) {
            desenharFitaLed(rotulo.pontos, c.id);
          } else {
            desenharComponente(c, { onModified: onCompModified });
          }
        } catch {
          desenharComponente(c, { onModified: onCompModified });
        }
      } else {
        desenharComponente(c, { onModified: onCompModified });
      }
      adicionou = true;
    });
    if (adicionou) fabricCanvasRef.current?.requestRenderAll();
  }, [componentes, pronto, desenharComponente, desenharFitaLed, fabricCanvasRef]);

  // Atualiza conexões — usa requestRenderAll internamente.
  // Só reage a mudanças de conexões: os símbolos existentes não são
  // reposicionados quando `componentes` muda (ex.: undo sem planta, PATCH
  // falhado), e redesenhar os cabos a partir do estado separava-os dos símbolos.
  // componentesRef é atualizado por um efeito declarado antes deste.
  useEffect(() => {
    if (!pronto) return;
    atualizarConexoes(conexoes, componentesRef.current);
  }, [conexoes, pronto, atualizarConexoes]);

  // ─── Modo de desenho de cabos ───────────────────────────────────────────
  useEffect(() => {
    if (!pronto || !modoCabo) {
      if (caboOrigem) {
        const canvas = fabricCanvasRef.current;
        if (canvas) {
          const origObj = canvas.getObjects().find((o) => o.data?.componentId === caboOrigem);
          if (origObj) {
            origObj.set({ stroke: origObj._origStroke || null, strokeWidth: 1 });
            delete origObj._origStroke;
            canvas.requestRenderAll();
          }
        }
      }
      setCaboOrigem(null);
      return;
    }

    const canvas = fabricCanvasRef.current;
    if (!canvas) return;

    canvas.setCursor("crosshair");
    canvas.selection = false;

    function handleClick(opt) {
      const pointer = canvas.getPointer(opt.e);
      const compId = encontrarComponenteEm({ x: pointer.x, y: pointer.y }, opt.target);
      if (!compId) return;

      if (!caboOrigem) {
        setCaboOrigem(compId);
        callbacksRef.current.onCaboOrigemSelecionada?.(compId);

        const targetObj = canvas.getObjects().find((o) => o.data?.componentId === compId);
        if (targetObj) {
          targetObj._origStroke = targetObj.stroke;
          targetObj.set({ stroke: "#22c55e", strokeWidth: 3 });
          canvas.requestRenderAll();
        }
        toast.info("Clique no componente de destino para criar o cabo");
      } else {
        if (compId === caboOrigem) {
          toast.warning("Clique num componente diferente");
          return;
        }
        const origObj = canvas.getObjects().find((o) => o.data?.componentId === caboOrigem);
        if (origObj) {
          origObj.set({ stroke: origObj._origStroke || null, strokeWidth: 1 });
          delete origObj._origStroke;
        }
        callbacksRef.current.criarConexao?.(caboOrigem, compId);
        setCaboOrigem(null);
        callbacksRef.current.onCaboOrigemSelecionada?.(null);
      }
    }

    canvas.on("mouse:down", handleClick);

    return () => {
      canvas.off("mouse:down", handleClick);
      if (canvas.upperCanvasEl) {
        canvas.setCursor("default");
        canvas.selection = true;
      }
      if (caboOrigem) {
        const origObj = canvas.getObjects().find((o) => o.data?.componentId === caboOrigem);
        if (origObj) {
          origObj.set({ stroke: origObj._origStroke || null, strokeWidth: 1 });
          delete origObj._origStroke;
          if (canvas.upperCanvasEl) canvas.requestRenderAll();
        }
      }
    };
  }, [pronto, modoCabo, caboOrigem, encontrarComponenteEm, fabricCanvasRef, toast]);

  useEffect(() => {
    if (!modoCabo) {
      setCaboOrigem(null);
      ultimosCabosRef.current = [];
    }
  }, [modoCabo]);

  // ─── Modo de desenho Fita LED ─────────────────────────────────────────────
  useEffect(() => {
    const canvas = fabricCanvasRef.current;
    if (!pronto || !modoFitaLed) {
      // Limpar temporários ao sair
      if (fitaLedTempLine.current && canvas) {
        canvas.remove(fitaLedTempLine.current);
        fitaLedTempLine.current = null;
      }
      fitaLedTempCircles.current.forEach((c) => { if (canvas) canvas.remove(c); });
      fitaLedTempCircles.current = [];
      setFitaLedPontos([]);
      return;
    }
    if (!canvas) return;

    canvas.setCursor("crosshair");
    canvas.selection = false;

    function handleClick(opt) {
      const pointer = canvas.getPointer(opt.e);
      const px = pointer.x;
      const py = pointer.y;

      setFitaLedPontos((prev) => {
        const novos = [...prev, { x: px, y: py }];

        // Desenhar círculo no ponto
        const circle = new fabric.Circle({
          left: px - 4, top: py - 4,
          radius: 4, fill: "#f59e0b", stroke: "#ffffff", strokeWidth: 1.5,
          selectable: false, evented: false,
        });
        fitaLedTempCircles.current.push(circle);
        canvas.add(circle);

        // Se houver 2+ pontos, desenhar/atualizar linha
        if (novos.length >= 2) {
          if (fitaLedTempLine.current) canvas.remove(fitaLedTempLine.current);
          const pathParts = novos.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`);
          const pathStr = pathParts.join(' ');
          const line = new fabric.Path(pathStr, {
            stroke: "#f59e0b", strokeWidth: 4, fill: "transparent",
            selectable: false, evented: false,
          });
          canvas.add(line);
          fitaLedTempLine.current = line;
        }

        canvas.requestRenderAll();
        return novos;
      });
    }

    function handleDblClick() {
      callbacksRef.current.finalizarFitaLed?.();
    }

    canvas.on("mouse:down", handleClick);
    canvas.on("mouse:dblclick", handleDblClick);

    return () => {
      canvas.off("mouse:down", handleClick);
      canvas.off("mouse:dblclick", handleDblClick);
      if (canvas.upperCanvasEl) {
        canvas.setCursor("default");
        canvas.selection = true;
      }
    };
  }, [pronto, modoFitaLed, fabricCanvasRef]);

  async function finalizarFitaLed() {
    const canvas = fabricCanvasRef.current;
    const pontos = fitaLedPontosRef.current;
    if (pontos.length < 2) {
      toast.warning("Adicione pelo menos 2 pontos para criar a fita LED");
      return;
    }

    // Remover temporários
    if (fitaLedTempLine.current && canvas) {
      canvas.remove(fitaLedTempLine.current);
      fitaLedTempLine.current = null;
    }
    fitaLedTempCircles.current.forEach((c) => { if (canvas) canvas.remove(c); });
    fitaLedTempCircles.current = [];

    // Coordenadas mundo (converter px para metros)
    const pontosMundo = pontos.map((p) => ({
      x: p.x / ESCALA_PX_POR_METRO,
      y: -p.y / ESCALA_PX_POR_METRO,
    }));

    try {
      const rotulo = JSON.stringify({ pontos: pontosMundo, localizacao: "teto" });
      const { x, y } = pontosMundo[0];
      const novoComponente = await api.criarComponente(projectId, {
        tipo: "lampada_led_fita",
        x, y,
        potencia_w: 0,
        rotulo,
      });
      onComponenteCriado?.(novoComponente);
      toast.success("Fita de LED criada! (Duplo clique p/ finalizar)");
    } catch (err) {
      toast.error(`Erro ao criar fita LED: ${err.message}`);
    }

    setFitaLedPontos([]);
    canvas.requestRenderAll();
  }

  // Evitar stale closures mantendo referências atualizadas em refs
  const callbacksRef = useRef({});
  callbacksRef.current = {
    modoCabo,
    modoFitaLed,
    caboOrigem,
    onCaboOrigemSelecionada,
    executarRemocoes,
    desfazerUltimoCabo,
    handleModified,
    criarConexao,
    finalizarFitaLed,
    ultimosCabosIds: ultimosCabosRef.current,
  };

  // Apaga o que está selecionado (componentes, cabos, divisões, linhas do DXF).
  // Usado pela tecla Delete e pelo botão "Apagar" da barra superior.
  // Devolve false se não havia nada apagável selecionado.
  const apagarSelecao = useCallback(() => {
    const c = fabricCanvasRef.current;
    const activeObject = c?.getActiveObject();
    if (!activeObject) return false;

    const isMulti = activeObject.type === "activeSelection";
    const objectsToDelete = isMulti ? [...activeObject.getObjects()] : [activeObject];

    const componentesParaApagar = [];
    const conexoesParaApagar = [];
    const roomsParaApagar = [];
    const dxfParaApagar = [];
    const anotacoesParaApagar = [];

    objectsToDelete.forEach((obj) => {
      if (obj.data?.anotacaoId) {
        anotacoesParaApagar.push(obj);
      } else if (obj.data?.componentId) {
        componentesParaApagar.push(obj);
      } else if (obj.data?.connectionId) {
        conexoesParaApagar.push(obj);
      } else if (obj.data?.roomId) {
        roomsParaApagar.push(obj);
      } else if (obj.data?.isDxfGeometry) {
        dxfParaApagar.push(obj);
      }
    });

    if (
      componentesParaApagar.length === 0 &&
      conexoesParaApagar.length === 0 &&
      roomsParaApagar.length === 0 &&
      dxfParaApagar.length === 0 &&
      anotacoesParaApagar.length === 0
    ) {
      return false;
    }

    c.discardActiveObject();
    callbacksRef.current.executarRemocoes?.(
      componentesParaApagar,
      conexoesParaApagar,
      roomsParaApagar,
      dxfParaApagar,
      anotacoesParaApagar
    );
    return true;
  }, [fabricCanvasRef]);
  apagarSelecaoRef.current = apagarSelecao;

  useEffect(() => {
    function handleKeyDown(e) {
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT") return;

      const c = fabricCanvasRef.current;
      if (!c) return;

      if (e.key === "Delete" || e.key === "Backspace") {
        if (apagarSelecao()) e.preventDefault();
      }

      // Ctrl+Z: undo last cable (only in cable mode)
      // App-level handler already skips Ctrl+Z when modoCabo is active
      if ((e.ctrlKey || e.metaKey) && e.key === "z" && !e.shiftKey) {
        if (callbacksRef.current.ultimosCabosIds.length > 0) {
          e.preventDefault();
          callbacksRef.current.desfazerUltimoCabo?.();
        }
      }

      if (e.key === "Escape") {
        if (callbacksRef.current.caboOrigem) {
          setCaboOrigem(null);
          callbacksRef.current.onCaboOrigemSelecionada?.(null);
          toast.info("Desenho de cabo cancelado");
        }
        if (fitaLedPontosRef.current.length > 0) {
          // Limpar temporários
          if (fitaLedTempLine.current && c) c.remove(fitaLedTempLine.current);
          fitaLedTempCircles.current.forEach((cir) => { if (c) c.remove(cir); });
          fitaLedTempCircles.current = [];
          setFitaLedPontos([]);
          c.requestRenderAll();
          toast.info("Desenho de fita LED cancelado");
        }
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [fabricCanvasRef, toast, apagarSelecao]);

  async function executarRemocoes(componentesParaApagar, conexoesParaApagar, roomsParaApagar, dxfParaApagar, anotacoesParaApagar = []) {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return;

    if (anotacoesParaApagar.length > 0) {
      anotacoesParaApagar.forEach((obj) => canvas.remove(obj));
      const ids = anotacoesParaApagar.map((obj) => obj.data.anotacaoId);
      setTimeout(() => onAnotacoesApagadas?.(ids), 0);
    }

    // 1. Remover fisicamente do Canvas de forma síncrona imediata
    // Isso dá feedback instantâneo ao utilizador
    if (dxfParaApagar.length > 0) {
      dxfParaApagar.forEach((obj) => canvas.remove(obj));
    }

    if (conexoesParaApagar.length > 0) {
      conexoesParaApagar.forEach((obj) => {
        const { connectionId } = obj.data;
        const glowObj = canvas.getObjects().find(
          (o) => o.data?.isConnectionGlow && o.data?.connectionId === connectionId
        );
        if (glowObj) canvas.remove(glowObj);
        canvas.remove(obj);
      });
    }

    if (componentesParaApagar.length > 0) {
      componentesParaApagar.forEach((obj) => {
        // Remover glow associado
        const glowObj = canvas.getObjects().find(
          (o) => o.data?.isLedStripGlow && o.data?.componentId === obj.data?.componentId
        );
        if (glowObj) canvas.remove(glowObj);
        canvas.remove(obj);
        desenhadosRef.current.delete(obj.data.componentId);
      });
    }

    if (roomsParaApagar.length > 0) {
      roomsParaApagar.forEach((obj) => canvas.remove(obj));
    }

    canvas.renderAll();

    // 2. Agendar as atualizações de estado e chamadas de API para o próximo tick do event loop.
    // Isto evita loops recursivos síncronos (stack overflow) com o Fabric.js.
    setTimeout(() => {
      // Gravar undo uma vez
      if (dxfParaApagar.length > 0 || componentesParaApagar.length > 0 || conexoesParaApagar.length > 0 || roomsParaApagar.length > 0) {
        onGravarUndo?.();
      }

      // Atualizar Geometria DXF
      if (dxfParaApagar.length > 0) {
        reconstruirGeometria();
        const txt = dxfParaApagar.length === 1 ? "Linha removida" : `${dxfParaApagar.length} linhas removidas`;
        toast.info(txt);
      }

      // Atualizar Conexões (API batch + React State)
      if (conexoesParaApagar.length > 0) {
        const connectionIds = conexoesParaApagar.map((obj) => obj.data.connectionId);
        onConexaoApagada?.(connectionIds);
        api.apagarConexoesBatch(connectionIds).catch((err) => console.warn("Erro API batch conexoes:", err));
      }

      // Atualizar Componentes (API batch + React State)
      if (componentesParaApagar.length > 0) {
        const componentIds = componentesParaApagar.map((obj) => obj.data.componentId);
        onComponenteApagado?.(componentIds);
        api.apagarComponentesBatch(componentIds).catch((err) => console.error("Erro API batch componentes:", err));
      }

      // Atualizar Divisões (API batch + React State)
      if (roomsParaApagar.length > 0) {
        const roomIds = roomsParaApagar.map((obj) => obj.data.roomId);
        onRoomApagada?.(roomIds);
        api.apagarRoomsBatch(roomIds).catch((err) => console.error("Erro API batch rooms:", err));
        toast.success(roomIds.length === 1 ? "Divisão removida" : `${roomIds.length} divisões removidas`);
      }
    }, 0);
  }

  async function criarConexao(origemId, destinoId) {
    const jaExiste = (conexoes || []).some(
      (c) =>
        (c.origem_id === origemId && c.destino_id === destinoId) ||
        (c.origem_id === destinoId && c.destino_id === origemId)
    );
    if (jaExiste) {
      toast.warning("Já existe uma conexão entre estes dois componentes.");
      return;
    }

    try {
      const novaConexao = await api.criarConexao(projectId, {
        origem_id: origemId,
        destino_id: destinoId,
      });
      onConexaoCriada?.(novaConexao);
      // Registar para permitir Ctrl+Z desfazer
      ultimosCabosRef.current.push(novaConexao.id);
      toast.success("Cabo criado  (Ctrl+Z para desfazer)");
    } catch (err) {
      toast.error(err.message);
    }
  }

  async function desfazerUltimoCabo() {
    const ids = ultimosCabosRef.current;
    if (ids.length === 0) {
      toast.info("Nenhum cabo para desfazer");
      return;
    }
    const connectionId = ids.pop();

    const canvas = fabricCanvasRef.current;
    if (canvas) {
      // Remover linhas do canvas (tanto a linha principal como o glow)
      const linhas = canvas.getObjects().filter(
        (o) => o.data?.connectionId === connectionId
      );
      linhas.forEach((l) => canvas.remove(l));
      canvas.requestRenderAll();
    }

    try {
      await api.apagarConexao(connectionId);
      onConexaoApagada?.(connectionId);
      toast.success("Último cabo desfeito");
    } catch (err) {
      toast.error(`Erro ao desfazer cabo: ${err.message}`);
    }
  }

  function reconstruirGeometria() {
    if (!onGeometriaAtualizada) return;
    const canvas = fabricCanvasRef.current;
    if (!canvas) return;

    // Se a geometria está em modo agrupado (Path único), não tentar reconstruir
    // a partir de objetos individuais — preservar os dados originais
    const hasGroupedPath = canvas.getObjects().some(
      (obj) => obj.data?.isGroupedPath
    );
    if (hasGroupedPath) {
      // Nada a reconstruir — a geometria agrupada não é editável individualmente
      return;
    }

    const linhas = [];
    const circulos = [];
    canvas.getObjects().forEach((obj) => {
      if (!obj.data?.isDxfGeometry) return;
      if (obj.type === "line") {
        linhas.push({
          x1: Math.round(obj.x1 / ESCALA_PX_POR_METRO * 10000) / 10000,
          y1: Math.round(-obj.y1 / ESCALA_PX_POR_METRO * 10000) / 10000,
          x2: Math.round(obj.x2 / ESCALA_PX_POR_METRO * 10000) / 10000,
          y2: Math.round(-obj.y2 / ESCALA_PX_POR_METRO * 10000) / 10000,
        });
      } else if (obj.type === "circle") {
        const cx = (obj.left + obj.radius) / ESCALA_PX_POR_METRO;
        const cy = -(obj.top + obj.radius) / ESCALA_PX_POR_METRO;
        circulos.push({
          cx: Math.round(cx * 10000) / 10000,
          cy: Math.round(cy * 10000) / 10000,
          raio: Math.round(obj.radius / ESCALA_PX_POR_METRO * 10000) / 10000,
        });
      }
    });
    onGeometriaAtualizada((prev) => ({
      ...prev,
      linhas,
      circulos,
    }));
  }

  async function handleModified(grupo) {
    const { componentId } = grupo.data;
    const x = grupo.left / ESCALA_PX_POR_METRO;
    const y = -grupo.top / ESCALA_PX_POR_METRO;
    const scale_x = grupo.scaleX || 1.0;
    const scale_y = grupo.scaleY || 1.0;
    const rotacao = grupo.angle || 0.0;
    try {
      const atualizado = await api.atualizarComponente(componentId, { x, y, scale_x, scale_y, rotacao });
      onComponenteAtualizado?.(atualizado);
    } catch (err) {
      toast.error(`Erro ao atualizar componente: ${err.message}`);
    }
  }

  async function handleRoomModified(grupo, coordenadas) {
    const { roomId } = grupo.data;
    // `coordenadas` já vem em metros do mundo, com a forma original da divisão
    // (desenharRoom aplica a deslocação/escala do grupo a todos os vértices).
    const geojsonObj = { type: "Polygon", coordinates: [coordenadas] };

    try {
      const atualizada = await api.atualizarRoom(roomId, {
        poligono_geojson: JSON.stringify(geojsonObj)
      });
      onRoomAtualizada?.(atualizada);
    } catch (err) {
      toast.error(`Erro ao atualizar divisão: ${err.message}`);
    }
  }
  handleRoomModifiedRef.current = handleRoomModified;

  async function handleDrop(e) {
    e.preventDefault();
    if (modoCabo || modoFitaLed) return;
    const tipo = e.dataTransfer.getData("tipo-componente");
    if (!tipo || !projectId) return;

    const canvas = fabricCanvasRef.current;
    const rect = canvasElRef.current.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;

    // Converter coordenadas de ecrã para mundo, considerando zoom e pan
    const zoom = canvas ? canvas.getZoom() : 1;
    const vpt = canvas ? canvas.viewportTransform : [1, 0, 0, 1, 0, 0];
    const x = (px - vpt[4]) / zoom / ESCALA_PX_POR_METRO;
    const y = -((py - vpt[5]) / zoom) / ESCALA_PX_POR_METRO;

    try {
      const novoComponente = await api.criarComponente(projectId, {
        tipo,
        x,
        y,
        potencia_w: 0,
        rotulo: tipo,
      });
      onComponenteCriado?.(novoComponente);
    } catch (err) {
      toast.error(`Erro ao criar componente: ${err.message}`);
    }
  }

  return (
    <div
      ref={containerRef}
      className={`editor-canvas-area ${modoCabo ? "modo-cabo" : ""}`}
      onDrop={handleDrop}
      onDragOver={(e) => e.preventDefault()}
      onContextMenu={(e) => e.preventDefault()}
    >
      <canvas ref={canvasElRef} id="fabric-canvas" />
      <div className="canvas-coords" id="canvas-coords" />

      {modoCabo && (
        <div className="cable-mode-banner">
          {caboOrigem
            ? "🔗 Clique no componente de destino (Esc para cancelar)"
            : "🔗 Clique no componente de origem"
          }
        </div>
      )}
      {modoFitaLed && (
        <div className="cable-mode-banner" style={{ background: "#f59e0bdd" }}>
          💡 Clique para adicionar pontos — Duplo clique para finalizar (Esc cancela)
        </div>
      )}
    </div>
  );
}
