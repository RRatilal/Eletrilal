import React, { useState, useRef, useEffect } from "react";
import {
  IconRenderer,
  IconLampada, IconLampadaArandela, IconLampadaSpot,
  IconLampadaTubular, IconLampadaLed, IconLampadaPendente, IconLampadaJardim,
  IconTomada, IconTomadaMedia, IconTomadaAlta,
  IconTomadaTrifasica, IconTomadaSensor, IconTomadaDupla, IconTomadaTripla,
  IconTelefonia, IconDados, IconTv, IconCampainha, IconCamera,
  IconPassagemSobe, IconPassagemDesce, IconCaixaPassagem,
  IconInterruptorSimples, IconInterruptorDuplo, IconInterruptorTriplo,
  IconInterruptorIntermediario, IconInterruptorParalelo,
  IconInterruptorDimmer, IconInterruptorPulsador,
  IconQuadro, IconQuadroParcial,
} from "../Icons/ElectricalIcons";
import {
  IconDivisao,
  IconModoCabo,
  IconFitaLed,
  IconSetaBaixo,
} from "./ToolbarIcons";
import "./ComponentToolbar.css";

const CATEGORIAS = [
  {
    id: "lampadas",
    label: "Lâmpadas",
    icon: IconLampada,
    items: [
      { tipo: "lampada_simples", label: "Ponto de Luz (Teto)", icon: IconLampada },
      { tipo: "lampada_arandela", label: "Arandela (Parede)", icon: IconLampadaArandela },
      { tipo: "lampada_spot", label: "Spot / Olho de Boi", icon: IconLampadaSpot },
      { tipo: "lampada_tubular", label: "Lâmpada Tubular", icon: IconLampadaTubular },
      { tipo: "lampada_led", label: "Fita de LED", icon: IconLampadaLed },
      { tipo: "lampada_pendente", label: "Lustre / Pendente", icon: IconLampadaPendente },
      { tipo: "lampada_jardim", label: "LED Jardim / Espeto", icon: IconLampadaJardim },
    ]
  },
  {
    id: "tomadas",
    label: "Tomadas",
    icon: IconTomada,
    items: [
      { tipo: "tomada_baixa", label: "Tomada Baixa", icon: IconTomada },
      { tipo: "tomada_media", label: "Tomada Média", icon: IconTomadaMedia },
      { tipo: "tomada_alta", label: "Tomada Alta", icon: IconTomadaAlta },
      { tipo: "tomada_trifasica", label: "Tomada Trifásica", icon: IconTomadaTrifasica },
      { tipo: "tomada_sensor", label: "Tomada c/ Sensor", icon: IconTomadaSensor },
      { tipo: "tomada_dupla", label: "Tomada Dupla", icon: IconTomadaDupla },
      { tipo: "tomada_tripla", label: "Tomada Tripla", icon: IconTomadaTripla },
    ]
  },
  {
    id: "telecom",
    label: "Comunicações",
    icon: IconTelefonia,
    items: [
      { tipo: "telefonia", label: "Telefone (RJ11)", icon: IconTelefonia },
      { tipo: "dados", label: "Rede Dados (RJ45)", icon: IconDados },
      { tipo: "tv", label: "Tomada TV", icon: IconTv },
      { tipo: "campainha", label: "Campainha / Interfone", icon: IconCampainha },
      { tipo: "camera", label: "Câmara CCTV", icon: IconCamera },
    ]
  },
  {
    id: "passagem",
    label: "Caixas de Passagem",
    icon: IconPassagemSobe,
    items: [
      { tipo: "caixa_passagem", label: "Caixa de Passagem", icon: IconCaixaPassagem },
      { tipo: "passagem_sobe", label: "Passagem Sobe", icon: IconPassagemSobe },
      { tipo: "passagem_desce", label: "Passagem Desce", icon: IconPassagemDesce },
    ]
  },
  {
    id: "interruptores",
    label: "Interruptores",
    icon: IconInterruptorSimples,
    items: [
      { tipo: "interruptor_simples", label: "Interruptor Simples", icon: IconInterruptorSimples },
      { tipo: "interruptor_duplo", label: "Interruptor Duplo", icon: IconInterruptorDuplo },
      { tipo: "interruptor_triplo", label: "Interruptor Triplo", icon: IconInterruptorTriplo },
      { tipo: "interruptor_intermediario", label: "Interruptor Interm.", icon: IconInterruptorIntermediario },
      { tipo: "interruptor_paralelo", label: "Interruptor Paralelo", icon: IconInterruptorParalelo },
      { tipo: "interruptor_dimmer", label: "Interruptor Dimmer", icon: IconInterruptorDimmer },
      { tipo: "interruptor_pulsador", label: "Pulsador Campainha", icon: IconInterruptorPulsador },
    ]
  }
];

export default function ComponentToolbar({
  onCriarRoom,
  modoCabo,
  onToggleModoCabo,
  modoFitaLed,
  onToggleModoFitaLed,
}) {
  const [dropdownAberto, setDropdownAberto] = useState(null); // id de categoria ou "divisao"
  const [roomNome, setRoomNome] = useState("");
  const [roomLargura, setRoomLargura] = useState("4.00");
  const [roomAltura, setRoomAltura] = useState("4.00");

  const toolbarRef = useRef(null);

  // Fechar dropdowns ao clicar fora
  useEffect(() => {
    function clickOutside(e) {
      if (toolbarRef.current && !toolbarRef.current.contains(e.target)) {
        setDropdownAberto(null);
      }
    }
    document.addEventListener("mousedown", clickOutside);
    return () => document.removeEventListener("mousedown", clickOutside);
  }, []);

  function handleDragStart(e, tipo) {
    e.dataTransfer.setData("tipo-componente", tipo);
    e.dataTransfer.effectAllowed = "copy";
  }

  function handleCriarRoom() {
    if (!roomNome.trim() || !roomLargura || !roomAltura) return;
    onCriarRoom?.({
      nome: roomNome.trim(),
      largura: parseFloat(roomLargura),
      altura: parseFloat(roomAltura),
    });
    setRoomNome("");
    setDropdownAberto(null);
  }

  function toggleDropdown(id) {
    setDropdownAberto(dropdownAberto === id ? null : id);
  }

  return (
    <div className="component-toolbar" ref={toolbarRef}>
      {/* ─── Desenho ─────────────────────────────────────────────── */}
      <div className="ctb-group">
        <div className="toolbar-item-wrapper">
          <button
            type="button"
            className={`tbtn ctb-btn ${dropdownAberto === "divisao" ? "active" : ""}`}
            onClick={() => toggleDropdown("divisao")}
            aria-expanded={dropdownAberto === "divisao"}
            aria-haspopup="true"
            aria-label="Divisão manual"
            data-tip={dropdownAberto === "divisao" ? "Fechar divisão manual" : "Divisão manual"}
          >
            <IconDivisao size={19} />
          </button>

          {dropdownAberto === "divisao" && (
            <div className="toolbar-dropdown-menu room-creator-dropdown">
              <h4>Criar Divisão Manual</h4>
              <div className="dropdown-field">
                <label>Nome da Divisão</label>
                <input
                  placeholder="Ex: Sala, Quarto..."
                  value={roomNome}
                  onChange={(e) => setRoomNome(e.target.value)}
                />
              </div>
              <div className="dropdown-row">
                <div className="dropdown-field">
                  <label>Largura (m)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={roomLargura}
                    onChange={(e) => setRoomLargura(e.target.value)}
                  />
                </div>
                <div className="dropdown-field">
                  <label>Comprimento (m)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={roomAltura}
                    onChange={(e) => setRoomAltura(e.target.value)}
                  />
                </div>
              </div>
              <button className="dropdown-action-btn" onClick={handleCriarRoom}>
                ＋ Adicionar ao Canvas
              </button>
            </div>
          )}
        </div>

        <button
          type="button"
          className={`tbtn ctb-btn ${modoCabo ? "active" : ""}`}
          onClick={onToggleModoCabo}
          aria-pressed={!!modoCabo}
          data-tip={modoCabo ? "Sair do modo cabo (Esc)" : "Modo cabo"}
          aria-label={modoCabo ? "Sair do modo cabo" : "Desenhar cabo entre componentes"}
        >
          <IconModoCabo size={19} />
        </button>

        <button
          type="button"
          className={`tbtn ctb-btn ${modoFitaLed ? "active" : ""}`}
          onClick={onToggleModoFitaLed}
          aria-pressed={!!modoFitaLed}
          data-tip={modoFitaLed ? "Sair do modo fita LED (Esc)" : "Fita de LED"}
          aria-label={modoFitaLed ? "Sair do modo fita LED" : "Desenhar fita de LED (polyline)"}
        >
          <IconFitaLed size={19} />
        </button>
      </div>

      <div className="tbar-divider" />

      {/* ─── Componentes ─────────────────────────────────────────── */}
      <div className="ctb-group">
        {CATEGORIAS.map((cat) => (
          <div key={cat.id} className="toolbar-item-wrapper">
            <button
              type="button"
              className={`tbtn ctb-btn ctb-cat ${dropdownAberto === cat.id ? "active" : ""}`}
              onClick={() => toggleDropdown(cat.id)}
              aria-expanded={dropdownAberto === cat.id}
              aria-haspopup="true"
              aria-label={cat.label}
              data-tip={dropdownAberto === cat.id ? `Fechar ${cat.label}` : cat.label}
            >
              <IconRenderer IconComponent={cat.icon} size={18} />
              <IconSetaBaixo size={9} />
            </button>

            {dropdownAberto === cat.id && (
              <div className="toolbar-dropdown-menu components-grid-dropdown">
                <div className="dropdown-hint">Arraste os símbolos para a planta:</div>
                <div className="dropdown-grid">
                  {cat.items.map((item) => (
                    <div
                      key={item.tipo}
                      className="dropdown-component-item"
                      draggable
                      onDragStart={(e) => handleDragStart(e, item.tipo)}
                      title={`Arraste ${item.label} para a planta`}
                    >
                      <div className={`dropdown-component-icon type-${cat.id}`}>
                        <IconRenderer IconComponent={item.icon} size={32} />
                      </div>
                      <span className="dropdown-component-label">{item.label}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="tbar-divider" />

      {/* ─── Quadros ─────────────────────────────────────────────── */}
      <div className="ctb-group">
        <div
          className="tbtn ctb-btn ctb-drag"
          draggable
          onDragStart={(e) => handleDragStart(e, "quadro")}
          title="Arraste o Quadro Geral (QGBT) para o canvas"
          data-tip="Quadro Geral (QGBT)"
          aria-label="Arrastar o Quadro Geral (QGBT)"
          role="button"
        >
          <IconRenderer IconComponent={IconQuadro} size={18} />
        </div>
        <div
          className="tbtn ctb-btn ctb-drag"
          draggable
          onDragStart={(e) => handleDragStart(e, "quadro_parcial")}
          title="Arraste o Quadro Parcial (ex: Anexo) para o canvas"
          data-tip="Quadro Parcial (QP)"
          aria-label="Arrastar o Quadro Parcial (QP)"
          role="button"
        >
          <IconRenderer IconComponent={IconQuadroParcial} size={18} />
        </div>
      </div>
    </div>
  );
}
