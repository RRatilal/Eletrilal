/**
 * floorPlanComponentFactory.js — Construção de símbolos e grupos Fabric.js para componentes.
 */
import * as fabric from "fabric";
import { ESCALA_PX_POR_METRO } from "./useMagneticSnap";
import { criarElectricalData } from "./useCanvasIntegration";
import { createLampSymbol, createCaixaPassagemSymbol } from "../components/Canvas/SymbolFactory";

export const CORES_SIMBOLOS = {
  lampada: "#f59e0b",
  tomada: "#3b82f6",
  telecom: "#ec4899",
  passagem: "#8b5cf6",
  interruptor: "#22c55e",
  quadro: "#ef4444",
  outro: "#ffa62b",
};

function triangulo(cx, cy, largura, altura, cor) {
  const mh = altura / 2;
  const mw = largura / 2;
  return new fabric.Path(
    `M ${cx} ${cy - mh} L ${cx + mw} ${cy + mh} L ${cx - mw} ${cy + mh} Z`,
    { fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }
  );
}

function triComm(cor) {
  return new fabric.Path("M 0 -11 L 7 1 L -7 1 Z", {
    fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center",
  });
}

/**
 * Cria as formas visuais (fabric objects) para um dado tipo de componente.
 */
export function obterFormasDoSimbolo(tipo, cor) {
  const shapes = [];

  // ─── LÂMPADAS ──────────────────────────────────────
  if (tipo.startsWith("lampada")) {
    if (tipo === "lampada_simples" || tipo === "lampada") {
      shapes.push(new fabric.Circle({ radius: 10, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "lampada_arandela") {
      shapes.push(new fabric.Line([4.5, -9, 4.5, 9], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Path("M 4.5 -9 A 9 9 0 0 0 4.5 9 Z", { fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "lampada_spot") {
      shapes.push(new fabric.Rect({ width: 20, height: 20, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Circle({ radius: 5, fill: cor, stroke: cor, strokeWidth: 1, originX: "center", originY: "center" }));
    } else if (tipo === "lampada_tubular") {
      shapes.push(new fabric.Rect({ width: 24, height: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", angle: -45 }));
      shapes.push(new fabric.Line([-8.5, 8.5, -8.5, 11.5], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([8.5, -8.5, 8.5, -11.5], { stroke: cor, strokeWidth: 1.5 }));
    } else if (tipo === "lampada_pendente") {
      shapes.push(new fabric.Circle({ radius: 10, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Circle({ radius: 4, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "lampada_led" || tipo === "lampada_led_driver") {
      shapes.push(new fabric.Rect({ width: 26, height: 8, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", angle: -15, top: -4 }));
      shapes.push(new fabric.Rect({ width: 26, height: 8, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", angle: -15, top: 4 }));
    } else if (tipo === "lampada_led_fita") {
      shapes.push(new fabric.Line([-10, 0, 10, 0], { stroke: cor, strokeWidth: 3, strokeDashArray: [3, 4], originX: "center", originY: "center" }));
    } else if (tipo === "lampada_jardim") {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([0, 6, 0, -6], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Triangle({ width: 10, height: 10, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([0, -7, 0, -12], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else {
      shapes.push(new fabric.Circle({ radius: 10, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    }
  }

  // ─── TOMADAS ────────────────────────────────────────
  else if (tipo.startsWith("tomada")) {
    if (tipo === "tomada" || tipo === "tomada_baixa") {
      shapes.push(triangulo(0, -5, 16, 20, cor));
      shapes.push(new fabric.Line([0, 5, 0, 16], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "tomada_media") {
      shapes.push(triangulo(0, -5, 16, 20, cor));
      shapes.push(new fabric.Path("M 0 -15 L 0 5 L -8 5 Z", { fill: cor, stroke: "transparent", originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([0, 5, 0, 16], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "tomada_alta") {
      shapes.push(new fabric.Path("M 0 -15 L 8 5 L -8 5 Z", { fill: cor, stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([0, 5, 0, 16], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "tomada_dupla") {
      shapes.push(triangulo(0, -12, 13, 18, cor));
      shapes.push(triangulo(0, 3, 13, 18, cor));
      shapes.push(new fabric.Line([0, 12, 0, 18], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "tomada_piso") {
      shapes.push(new fabric.Rect({ width: 18, height: 18, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Path("M 5 0 L -9 -7 L -9 7 Z", { fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "tomada_tripla") {
      shapes.push(triangulo(0, -5, 16, 20, cor));
      shapes.push(new fabric.Line([0, 5, 0, 16], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([-6, -18, -6, -12], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([0, -20, 0, -14], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([6, -18, 6, -12], { stroke: cor, strokeWidth: 1.5 }));
    } else if (tipo === "tomada_trifasica") {
      shapes.push(new fabric.Circle({ radius: 11, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Circle({ radius: 4, fill: "transparent", stroke: "#ef4444", strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([0, 11, 0, 18], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "tomada_sensor") {
      shapes.push(triangulo(0, -5, 16, 20, cor));
      shapes.push(new fabric.Text("S", { fontSize: 7, fill: cor, fontWeight: "bold", originX: "center", originY: "center", top: -5 }));
      shapes.push(new fabric.Line([0, 5, 0, 16], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else {
      shapes.push(triangulo(0, -5, 16, 20, cor));
      shapes.push(new fabric.Line([0, 5, 0, 16], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    }
  }

  // ─── COMUNICAÇÕES ────────────────────────────────────
  else if (["telefonia", "dados", "tv", "campainha", "camera"].includes(tipo)) {
    if (tipo === "telefonia") {
      shapes.push(triComm(cor));
      shapes.push(new fabric.Path("M -5 -3 Q -5 3 0 3 Q 5 3 5 -3", { fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: 6 }));
      shapes.push(new fabric.Line([0, 1, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "dados") {
      shapes.push(triComm(cor));
      shapes.push(new fabric.Circle({ radius: 3, fill: "transparent", stroke: cor, strokeWidth: 1.2, originX: "center", originY: "center", top: 7 }));
      shapes.push(new fabric.Line([0, 1, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "tv") {
      shapes.push(triComm(cor));
      shapes.push(new fabric.Rect({ width: 10, height: 8, fill: "transparent", stroke: cor, strokeWidth: 1.2, originX: "center", originY: "center", top: 7, rx: 1, ry: 1 }));
      shapes.push(new fabric.Line([0, 1, 0, 7], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "campainha") {
      shapes.push(new fabric.Circle({ radius: 9, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Circle({ radius: 3, fill: cor, originX: "center", originY: "center" }));
      shapes.push(new fabric.Text("♪", { fontSize: 8, fill: cor, originX: "center", originY: "center", top: -1 }));
    } else if (tipo === "camera") {
      shapes.push(new fabric.Rect({ width: 14, height: 8, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", left: -3 }));
      shapes.push(new fabric.Path("M 4 -3 L 10 -5 L 10 5 L 4 3 Z", { fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([-10, 0, -10, 8], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    }
  }

  // ─── CAIXAS DE PASSAGEM ────────────────────────────────
  else if (tipo.startsWith("passagem")) {
    shapes.push(new fabric.Circle({ radius: 10, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    if (tipo === "passagem_sobe") {
      shapes.push(new fabric.Path("M 0 4 L 0 -6 M -4 -2 L 0 -6 L 4 -2", { stroke: cor, strokeWidth: 2, fill: "transparent", originX: "center", originY: "center" }));
    } else if (tipo === "passagem_desce") {
      shapes.push(new fabric.Path("M 0 -6 L 0 4 M -4 0 L 0 4 L 4 0", { stroke: cor, strokeWidth: 2, fill: "transparent", originX: "center", originY: "center" }));
    } else {
      shapes.push(new fabric.Line([-6, -6, 6, 6], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([-6, 6, 6, -6], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    }
  }

  // ─── INTERRUPTORES ──────────────────────────────────────
  else if (tipo.startsWith("interruptor")) {
    if (tipo === "interruptor_simples" || tipo === "interruptor") {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "interruptor_duplo") {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([0, -18, 0, -6], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "interruptor_triplo") {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([0, -12, 0, -18], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([0, -12, 5.2, -15], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([0, -12, -5.2, -15], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "interruptor_three_way" || tipo === "interruptor_paralelo") {
      shapes.push(new fabric.Circle({ radius: 6, fill: cor, stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "interruptor_bipolar") {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Path("M 0 -18 A 6 6 0 0 0 0 -6 Z", { fill: cor, stroke: "transparent", originX: "center", originY: "center" }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "interruptor_four_way" || tipo === "interruptor_intermediario") {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([-3, -20, 3, -14], { stroke: cor, strokeWidth: 1.5 }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    } else if (tipo === "sensor_presenca" || tipo === "interruptor_dimmer") {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Path("M 4 -17 A 3 3 0 0 1 7 -14", { stroke: cor, strokeWidth: 1.5 }));
    } else if (tipo === "interruptor_pulsador") {
      shapes.push(new fabric.Circle({ radius: 9, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
      shapes.push(new fabric.Circle({ radius: 4, fill: cor, stroke: cor, strokeWidth: 1, originX: "center", originY: "center" }));
    } else {
      shapes.push(new fabric.Circle({ radius: 6, fill: "transparent", stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center", top: -12 }));
      shapes.push(new fabric.Line([0, -6, 0, 10], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    }
  }

  // ─── QUADRO GERAL E PARCIAL ───────────────────────────
  else if (tipo === "quadro" || tipo === "quadro_parcial") {
    const isParcial = tipo === "quadro_parcial";
    const qCor = isParcial ? "#f97316" : cor;
    shapes.push(new fabric.Rect({ width: 24, height: 16, fill: "rgba(0,0,0,0.001)", stroke: qCor, strokeWidth: 2, originX: "center", originY: "center" }));
    if (isParcial) {
      shapes.push(new fabric.Path("M -12 8 L 12 -8", { stroke: qCor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    }
    shapes.push(new fabric.Path("M -2 -5 L -5 1 L 0 1 L 2 5 L 5 -1 L 0 -1 Z", { fill: qCor, stroke: "transparent", originX: "center", originY: "center" }));
  }

  // ─── CONTADOR (entrada de energia) ─────────────────────
  else if (tipo === "contador") {
    shapes.push(new fabric.Rect({ width: 26, height: 18, fill: "rgba(0,0,0,0.001)", stroke: cor, strokeWidth: 2, originX: "center", originY: "center" }));
    shapes.push(new fabric.Text("kWh", { fontSize: 9, fontWeight: "bold", fill: cor, originX: "center", originY: "center" }));
  }

  // ─── FALLBACK ────────────────────────────────────────
  else {
    shapes.push(new fabric.Circle({ radius: 10, fill: "transparent", stroke: cor, strokeWidth: 2, originX: "center", originY: "center" }));
    shapes.push(new fabric.Line([-6, -6, 6, 6], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
    shapes.push(new fabric.Line([-6, 6, 6, -6], { stroke: cor, strokeWidth: 1.5, originX: "center", originY: "center" }));
  }

  return shapes;
}

/**
 * Cria um fabric.Group com o símbolo do componente e dados associados.
 */
export function criarGrupoComponente(componente, onModified) {
  const tipo = componente.tipo;
  let categoria = "outro";
  if (tipo.startsWith("lampada")) categoria = "lampada";
  else if (tipo.startsWith("tomada")) categoria = "tomada";
  else if (["telefonia", "dados", "tv", "campainha", "camera"].includes(tipo)) categoria = "telecom";
  else if (tipo.startsWith("caixa_passagem")) categoria = "passagem";
  else if (tipo.startsWith("interruptor")) categoria = "interruptor";
  else if (tipo.startsWith("quadro")) categoria = "quadro";

  const cor = CORES_SIMBOLOS[categoria] || CORES_SIMBOLOS.outro;

  const comandoInicial = (() => {
    if (tipo.startsWith("caixa_passagem") && componente.rotulo) {
      try {
        const parsed = JSON.parse(componente.rotulo);
        if (parsed && typeof parsed === "object" && parsed.nome) return parsed.nome;
      } catch {}
      return componente.rotulo;
    }
    if (categoria === "lampada") {
      return componente.rotulo?.length === 1 ? componente.rotulo : "a";
    }
    if (categoria === "interruptor") {
      return componente.rotulo || "a";
    }
    return componente.rotulo || "";
  })();

  const electricalData = criarElectricalData(componente.tipo, (() => {
    if (tipo.startsWith("caixa_passagem") && componente.rotulo) {
      try {
        const parsed = JSON.parse(componente.rotulo);
        if (parsed && typeof parsed === "object" && "nome" in parsed) {
          return {
            nome: parsed.nome,
            descricao: parsed.descricao,
            altura: parsed.altura,
            tamanho: parsed.tamanho,
          };
        }
      } catch {}
      return { nome: componente.rotulo };
    }
    return {
      potencia_va: componente.potencia_w != null ? String(componente.potencia_w) : "100",
      tensao: "220",
      comando: comandoInicial,
      circuito: componente.circuit_id != null ? String(componente.circuit_id) : "",
      nome: comandoInicial,
      tipo_tomada: componente.rotulo?.toLowerCase().includes("media")
        ? "media" : componente.rotulo?.toLowerCase().includes("alta") ? "alta" : "baixa",
      altura: componente.rotulo || "Baixa",
    };
  })());

  const opcoesGrupo = (cornerStyle = "circle") => ({
    left: componente.x * ESCALA_PX_POR_METRO,
    top: -componente.y * ESCALA_PX_POR_METRO,
    scaleX: componente.scale_x ?? 1.0,
    scaleY: componente.scale_y ?? 1.0,
    angle: componente.rotacao || 0.0,
    originX: "center",
    originY: "center",
    cornerColor: "#ffa62b",
    cornerStrokeColor: "#ffa62b",
    borderColor: "#ffa62b80",
    cornerSize: 7,
    cornerStyle,
    transparentCorners: false,
    padding: 0,
    selectable: true,
    evented: true,
    subTargetCheck: false,
    hoverCursor: "pointer",
    hasControls: true,
    hasBorders: true,
    lockRotation: false,
  });

  let grupoCompleto;

  if (categoria === "lampada" && (tipo === "lampada" || tipo === "lampada_simples")) {
    grupoCompleto = new fabric.Group([createLampSymbol(electricalData)], opcoesGrupo("circle"));
  } else if (categoria === "passagem" && tipo === "caixa_passagem") {
    grupoCompleto = new fabric.Group([createCaixaPassagemSymbol(electricalData)], opcoesGrupo("rect"));
  } else {
    const symbolShapes = obterFormasDoSimbolo(tipo, cor);
    const labelOffsetX = 18;
    const isDark = document.documentElement.getAttribute("data-theme") !== "light";
    const textColor = isDark ? "#cbd5e1" : "#334155";

    function addLabel(key, offsetY) {
      const prop = electricalData[key];
      const textValue = prop && prop.value != null ? String(prop.value) : "";
      const visible = prop ? prop.visible === true : true;
      if (!visible || !textValue.trim()) return;

      const label = new fabric.IText(textValue, {
        fontSize: 8,
        fontFamily: "Inter, system-ui, sans-serif",
        fill: textColor,
        fontWeight: "500",
        originX: "left",
        originY: "center",
        left: labelOffsetX,
        top: offsetY,
        selectable: false,
        evented: false,
        visible: true,
      });
      label.data = { labelKey: key };
      symbolShapes.push(label);
    }

    if (categoria !== "interruptor" && categoria !== "quadro") {
      if (electricalData.circuito?.value) addLabel("circuito", -6);
      if (electricalData.comando?.value) addLabel("comando", 6);
      if (electricalData.potencia_va?.value && electricalData.potencia_va?.visible) addLabel("potencia_va", 14);
      if (electricalData.nome?.value) addLabel("nome", -14);
    }

    grupoCompleto = new fabric.Group(symbolShapes, opcoesGrupo("circle"));
  }

  grupoCompleto.data = { componentId: componente.id, tipo: componente.tipo };
  grupoCompleto.electricalData = electricalData;

  if (onModified) {
    grupoCompleto.on("modified", () => onModified(grupoCompleto));
  }

  return grupoCompleto;
}
