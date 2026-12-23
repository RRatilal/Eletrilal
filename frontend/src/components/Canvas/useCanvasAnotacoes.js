import { useCallback, useEffect, useRef } from "react";
import * as fabric from "fabric";
import { ESCALA_PX_POR_METRO } from "../../hooks/useFabricCanvas";

/**
 * Cotas e textos sobre a planta.
 *
 * - Desenha as anotações do projeto (sincroniza com a lista vinda da API).
 * - Modo "cota": clique no 1.º ponto, clique no 2.º (Shift alinha na horizontal
 *   ou vertical); fica no modo até Esc. Modo "texto": clique onde escrever.
 * - Mover uma cota ou um texto, ou editar o texto (duplo clique), grava logo.
 *
 * Coordenadas guardadas em metros (y para cima), como os componentes.
 */

const S = ESCALA_PX_POR_METRO;
const COR = "#0ea5e9";
const FONTE = "'Spline Sans Mono', monospace";
export const TAMANHO_TEXTO_PADRAO_M = 0.25;

const paraPx = (x, y) => ({ x: x * S, y: -y * S });
const paraM = (px, py) => ({ x: px / S, y: -py / S });

export function formatarMetros(valor) {
  return `${valor.toFixed(2).replace(".", ",")} m`;
}

/** Linha, traços oblíquos nas pontas e a medida a meio (coordenadas do canvas). */
function objetosDaCota(p1, p2) {
  const angulo = Math.atan2(p2.y - p1.y, p2.x - p1.x);
  const tx = 5 * Math.cos(angulo + Math.PI / 4);
  const ty = 5 * Math.sin(angulo + Math.PI / 4);
  const traco = { stroke: COR, strokeWidth: 1.2 };
  const comprimento = Math.hypot(p2.x - p1.x, p2.y - p1.y) / S;
  let graus = (angulo * 180) / Math.PI;
  if (graus > 90 || graus <= -90) graus += 180;
  const rad = (graus * Math.PI) / 180;
  // A medida fica do lado "de cima" do texto
  const nx = Math.sin(rad);
  const ny = -Math.cos(rad);
  return [
    new fabric.Line([p1.x, p1.y, p2.x, p2.y], traco),
    new fabric.Line([p1.x - tx, p1.y - ty, p1.x + tx, p1.y + ty], traco),
    new fabric.Line([p2.x - tx, p2.y - ty, p2.x + tx, p2.y + ty], traco),
    new fabric.Text(formatarMetros(comprimento), {
      left: (p1.x + p2.x) / 2 + nx * 8,
      top: (p1.y + p2.y) / 2 + ny * 8,
      originX: "center",
      originY: "center",
      angle: graus,
      fontSize: 10,
      fontFamily: FONTE,
      fill: COR,
    }),
  ];
}

const SO_MOVER = {
  hasControls: false,
  lockRotation: true,
  lockScalingX: true,
  lockScalingY: true,
  hoverCursor: "move",
};

export function useCanvasAnotacoes({
  fabricCanvasRef,
  pronto,
  anotacoes = [],
  modo = null,
  onCriar,
  onAtualizar,
  onApagar,
  onSairModo,
}) {
  const objetosRef = useRef(new Map()); // id → { obj, chave }
  const anotacoesRef = useRef(anotacoes);
  anotacoesRef.current = anotacoes;
  const callbacksRef = useRef({});
  callbacksRef.current = { onCriar, onAtualizar, onApagar, onSairModo };

  const dadosAtuais = (id) => anotacoesRef.current.find((a) => a.id === id)?.dados;

  const criarObjeto = useCallback((anotacao) => {
    const { id, tipo, dados } = anotacao;
    if (tipo === "cota") {
      const grupo = new fabric.Group(objetosDaCota(paraPx(dados.x1, dados.y1), paraPx(dados.x2, dados.y2)), SO_MOVER);
      grupo.data = { anotacaoId: id, tipoAnotacao: "cota", centro0: grupo.getCenterPoint() };
      grupo.on("modified", () => {
        const c = grupo.getCenterPoint();
        const dx = (c.x - grupo.data.centro0.x) / S;
        const dy = -(c.y - grupo.data.centro0.y) / S;
        const atual = dadosAtuais(id) || dados;
        if (Math.abs(dx) + Math.abs(dy) < 1e-6) return;
        callbacksRef.current.onAtualizar?.(id, {
          x1: atual.x1 + dx, y1: atual.y1 + dy, x2: atual.x2 + dx, y2: atual.y2 + dy,
        });
      });
      return grupo;
    }

    const p = paraPx(dados.x, dados.y);
    const texto = new fabric.IText(dados.texto, {
      ...SO_MOVER,
      left: p.x,
      top: p.y,
      originX: "left",
      originY: "top",
      fontSize: (dados.tamanho || TAMANHO_TEXTO_PADRAO_M) * S,
      fontFamily: FONTE,
      fill: COR,
    });
    texto.data = { anotacaoId: id, tipoAnotacao: "texto" };
    texto.on("modified", () => {
      if (texto.isEditing) return;
      const atual = dadosAtuais(id) || dados;
      const m = paraM(texto.left, texto.top);
      if (Math.abs(m.x - atual.x) + Math.abs(m.y - atual.y) < 1e-6) return;
      callbacksRef.current.onAtualizar?.(id, { ...atual, x: m.x, y: m.y });
    });
    texto.on("editing:exited", () => {
      const novo = (texto.text || "").trim();
      const atual = dadosAtuais(id) || dados;
      if (!novo) callbacksRef.current.onApagar?.([id]);
      else if (novo !== atual.texto) callbacksRef.current.onAtualizar?.(id, { ...atual, texto: novo });
    });
    return texto;
  }, []);

  /** Põe no canvas as anotações em falta ou alteradas e tira as apagadas. */
  const sincronizar = useCallback(() => {
    const canvas = fabricCanvasRef.current;
    if (!canvas) return;
    const mapa = objetosRef.current;
    const presentes = new Set(canvas.getObjects());
    const ids = new Set(anotacoesRef.current.map((a) => a.id));
    for (const [id, registo] of mapa) {
      if (!ids.has(id)) {
        canvas.remove(registo.obj);
        mapa.delete(id);
      }
    }
    for (const anotacao of anotacoesRef.current) {
      const chave = JSON.stringify(anotacao.dados);
      const registo = mapa.get(anotacao.id);
      if (registo && presentes.has(registo.obj) && registo.chave === chave) continue;
      if (registo?.obj.isEditing) continue;
      const estavaSelecionado = registo && canvas.getActiveObject() === registo.obj;
      if (registo) canvas.remove(registo.obj);
      const obj = criarObjeto(anotacao);
      canvas.add(obj);
      mapa.set(anotacao.id, { obj, chave });
      if (estavaSelecionado) canvas.setActiveObject(obj);
    }
    canvas.requestRenderAll();
  }, [fabricCanvasRef, criarObjeto]);

  useEffect(() => {
    if (pronto) sincronizar();
  }, [pronto, anotacoes, sincronizar]);

  // ─── Modos de criação ───────────────────────────────────────────────
  useEffect(() => {
    const canvas = fabricCanvasRef.current;
    if (!pronto || !canvas || !modo) return undefined;

    const anterior = {
      skipTargetFind: canvas.skipTargetFind,
      selection: canvas.selection,
      defaultCursor: canvas.defaultCursor,
    };
    canvas.skipTargetFind = true;
    canvas.selection = false;
    canvas.defaultCursor = "crosshair";
    canvas.discardActiveObject();
    canvas.requestRenderAll();

    let p1 = null;
    let temporarios = [];
    const limparTemporarios = () => {
      temporarios.forEach((o) => canvas.remove(o));
      temporarios = [];
    };
    const pontoDe = (opt) => {
      const p = canvas.getScenePoint?.(opt.e) || canvas.getPointer(opt.e);
      return { x: p.x, y: p.y };
    };
    const alinhar = (a, b, e) => {
      if (!e?.shiftKey) return b;
      return Math.abs(b.x - a.x) >= Math.abs(b.y - a.y) ? { x: b.x, y: a.y } : { x: a.x, y: b.y };
    };

    function escreverTexto(p) {
      const texto = new fabric.IText("", {
        left: p.x, top: p.y, originX: "left", originY: "top",
        fontSize: TAMANHO_TEXTO_PADRAO_M * S, fontFamily: FONTE, fill: COR, hasControls: false,
      });
      canvas.add(texto);
      canvas.setActiveObject(texto);
      texto.enterEditing();
      texto.on("editing:exited", () => {
        const valor = (texto.text || "").trim();
        canvas.remove(texto);
        canvas.requestRenderAll();
        if (!valor) return;
        const m = paraM(texto.left, texto.top);
        callbacksRef.current.onCriar?.("texto", { x: m.x, y: m.y, texto: valor, tamanho: TAMANHO_TEXTO_PADRAO_M });
      });
    }

    function aoCarregar(opt) {
      if (opt.e?.button !== undefined && opt.e.button !== 0) return; // botão do meio = pan
      const p = pontoDe(opt);
      if (modo === "texto") {
        callbacksRef.current.onSairModo?.();
        escreverTexto(p);
        return;
      }
      if (!p1) {
        p1 = p;
        return;
      }
      const p2 = alinhar(p1, p, opt.e);
      limparTemporarios();
      const m1 = paraM(p1.x, p1.y);
      const m2 = paraM(p2.x, p2.y);
      p1 = null;
      canvas.requestRenderAll();
      if (Math.hypot(m2.x - m1.x, m2.y - m1.y) < 0.05) return;
      callbacksRef.current.onCriar?.("cota", { x1: m1.x, y1: m1.y, x2: m2.x, y2: m2.y });
    }

    function aoMover(opt) {
      if (modo !== "cota" || !p1) return;
      const p2 = alinhar(p1, pontoDe(opt), opt.e);
      limparTemporarios();
      temporarios = objetosDaCota(p1, p2).map((o) => {
        o.set({ selectable: false, evented: false, opacity: 0.75 });
        canvas.add(o);
        return o;
      });
      canvas.requestRenderAll();
    }

    function aoTeclar(e) {
      if (e.key !== "Escape") return;
      if (p1) {
        p1 = null;
        limparTemporarios();
        canvas.requestRenderAll();
      } else {
        callbacksRef.current.onSairModo?.();
      }
    }

    canvas.on("mouse:down", aoCarregar);
    canvas.on("mouse:move", aoMover);
    window.addEventListener("keydown", aoTeclar);
    return () => {
      canvas.off("mouse:down", aoCarregar);
      canvas.off("mouse:move", aoMover);
      window.removeEventListener("keydown", aoTeclar);
      limparTemporarios();
      canvas.skipTargetFind = anterior.skipTargetFind;
      canvas.selection = anterior.selection;
      canvas.defaultCursor = anterior.defaultCursor;
      canvas.requestRenderAll();
    };
  }, [pronto, modo, fabricCanvasRef]);

  return { sincronizarAnotacoes: sincronizar };
}
