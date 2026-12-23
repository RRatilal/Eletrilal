import React, { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import { useToast } from "../Toast/Toast";
import { useTema } from "../../hooks/ThemeContext";
import {
  IconVoltar,
  IconGuardar,
  IconCarregarDXF,
  IconPlantaPDF,
  IconPdfParaDxf,
  IconExportarPDF,
  IconExportarDXF,
  IconExportarPNG,
  IconOrcamento,
  IconDesfazer,
  IconRefazer,
  IconApagar,
  IconVista3D,
  IconGrelha,
  IconFiacao,
  IconCircuitosPlanta,
  IconSol,
  IconLua,
  IconPainel,
} from "./ToolbarIcons";
import "./Toolbar.css";

/**
 * Fila superior do editor — projeto, ficheiros, edição e vista.
 * As ferramentas de desenho e as ações automáticas ficam na fila 2
 * (ComponentToolbar), pela ordem do fluxo de trabalho.
 */

const ESTADO_AUTOSAVE = {
  guardado: "Guardado automaticamente",
  pendente: "A guardar...",
  "a-guardar": "A guardar...",
};

/** Nome do projeto editável no sítio: Enter ou sair do campo grava, Esc cancela. */
function NomeProjeto({ nome, onRenomear }) {
  const [valor, setValor] = useState(nome || "");
  const [aGravar, setAGravar] = useState(false);
  const cancelarRef = useRef(false);

  useEffect(() => {
    setValor(nome || "");
  }, [nome]);

  async function confirmar() {
    if (cancelarRef.current) {
      cancelarRef.current = false;
      setValor(nome || "");
      return;
    }
    const novo = valor.trim();
    if (!novo || novo === nome || !onRenomear) {
      setValor(nome || "");
      return;
    }
    setAGravar(true);
    const ok = await onRenomear(novo);
    setAGravar(false);
    if (!ok) setValor(nome || "");
  }

  return (
    <input
      className="tbar-nome-projeto"
      value={valor}
      disabled={aGravar || !onRenomear}
      maxLength={255}
      spellCheck={false}
      aria-label="Nome do projeto"
      title="Nome do projeto — clique para o mudar"
      onChange={(e) => setValor(e.target.value)}
      onBlur={confirmar}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.currentTarget.blur();
        if (e.key === "Escape") {
          cancelarRef.current = true;
          e.currentTarget.blur();
        }
      }}
    />
  );
}

/** Botão de ícone da barra (o texto da dica serve também de etiqueta acessível). */
function BotaoBarra({ dica, ativo = false, disabled = false, onClick, children, ...resto }) {
  return (
    <button
      type="button"
      className={`tbtn ${ativo ? "active" : ""}`}
      disabled={disabled}
      onClick={onClick}
      data-tip={dica}
      aria-label={resto["aria-label"] || dica}
      {...resto}
    >
      {children}
    </button>
  );
}

export default function Toolbar({
  projeto,
  onUploadDxf,
  onImportarPlantaPDF,
  onPdfToDxf,
  onVoltar,
  painelDireitoAberto,
  onTogglePainelDireito,
  autosaveEstado,
  modo3D,
  onToggleModo3D,
  gridVisivel,
  onToggleGrid,
  fiacaoVisivel,
  onToggleFiacao,
  onExportarPNG,
  onExportarPDF,
  onRenomearProjeto,
  onGuardar,
  onDesfazer,
  onRefazer,
  onApagarSelecao,
  circuitosVisiveis = false,
  onToggleCircuitos,
  onOrcamento,
}) {
  const inputRef = useRef(null);
  const toast = useToast();
  const { tema, alternarTema } = useTema();
  const semProjeto = !projeto;

  async function handleFileChange(e) {
    const file = e.target.files[0];
    if (!file || !projeto) return;
    try {
      const resultado = await api.uploadDxf(projeto.id, file);
      onUploadDxf(resultado.geometria);
    } catch (err) {
      toast.error(`Erro no upload: ${err.message}`);
    } finally {
      e.target.value = "";
    }
  }

  function handleExportarDxf() {
    if (!projeto) return;
    window.open(api.exportarDxfUrl(projeto.id), "_blank");
    toast.info("A exportar DXF...");
  }

  return (
    <div className="toolbar-minimal">
      {/* ─── Projeto ─────────────────────────────────────────────── */}
      <div className="tbar-left">
        <BotaoBarra dica="Voltar aos projetos" onClick={onVoltar}>
          <IconVoltar />
        </BotaoBarra>

        <div className="tbar-divider" />

        <span className="brand-wordmark">Electrilal</span>
        <span className="brand-sep">/</span>
        <NomeProjeto nome={projeto?.nome} onRenomear={onRenomearProjeto} />

        {autosaveEstado && (
          <span
            className={`autosave-dot ${autosaveEstado}`}
            data-tip={ESTADO_AUTOSAVE[autosaveEstado]}
            aria-label={ESTADO_AUTOSAVE[autosaveEstado]}
          />
        )}
      </div>

      <div className="tbar-right">
        {/* ─── Ficheiro: guardar e importar ──────────────────────── */}
        <div className="tbar-cluster">
          <BotaoBarra dica="Guardar (Ctrl+S)" disabled={semProjeto || !onGuardar} onClick={onGuardar}>
            <IconGuardar />
          </BotaoBarra>
          <BotaoBarra
            dica="Carregar planta DXF"
            disabled={semProjeto}
            onClick={() => inputRef.current && inputRef.current.click()}
          >
            <IconCarregarDXF />
          </BotaoBarra>
          <input type="file" accept=".dxf" ref={inputRef} style={{ display: "none" }} onChange={handleFileChange} />
          <BotaoBarra dica="Importar planta PDF" disabled={semProjeto} onClick={onImportarPlantaPDF}>
            <IconPlantaPDF />
          </BotaoBarra>
          <BotaoBarra dica="PDF para DXF" aria-label="Converter PDF para DXF" disabled={semProjeto} onClick={onPdfToDxf}>
            <IconPdfParaDxf />
          </BotaoBarra>
        </div>

        <div className="tbar-divider" />

        {/* ─── Exportar ──────────────────────────────────────────── */}
        <div className="tbar-cluster">
          <BotaoBarra dica="Exportar PDF" disabled={semProjeto} onClick={onExportarPDF}>
            <IconExportarPDF />
          </BotaoBarra>
          <BotaoBarra dica="Exportar DXF" disabled={semProjeto} onClick={handleExportarDxf}>
            <IconExportarDXF />
          </BotaoBarra>
          <BotaoBarra dica="Exportar PNG" aria-label="Exportar imagem PNG" disabled={semProjeto || modo3D} onClick={onExportarPNG}>
            <IconExportarPNG />
          </BotaoBarra>
          <BotaoBarra dica="Orçamento (lista de materiais)" disabled={semProjeto || !onOrcamento} onClick={onOrcamento}>
            <IconOrcamento />
          </BotaoBarra>
        </div>

        <div className="tbar-divider" />

        {/* ─── Edição ────────────────────────────────────────────── */}
        <div className="tbar-cluster">
          <BotaoBarra dica="Desfazer (Ctrl+Z)" disabled={semProjeto || !onDesfazer} onClick={onDesfazer}>
            <IconDesfazer />
          </BotaoBarra>
          <BotaoBarra dica="Refazer (Ctrl+Shift+Z)" disabled={semProjeto || !onRefazer} onClick={onRefazer}>
            <IconRefazer />
          </BotaoBarra>
          <BotaoBarra
            dica="Apagar seleção (Delete)"
            disabled={semProjeto || modo3D || !onApagarSelecao}
            onClick={onApagarSelecao}
          >
            <IconApagar />
          </BotaoBarra>
        </div>

        <div className="tbar-divider" />

        {/* ─── Vista ─────────────────────────────────────────────── */}
        <div className="tbar-cluster">
          <BotaoBarra
            dica={modo3D ? "Voltar à vista 2D" : "Ver em 3D"}
            ativo={modo3D}
            disabled={semProjeto}
            onClick={onToggleModo3D}
          >
            <IconVista3D />
          </BotaoBarra>
          <BotaoBarra
            dica={gridVisivel ? "Ocultar grelha" : "Mostrar grelha"}
            ativo={gridVisivel}
            disabled={semProjeto}
            onClick={onToggleGrid}
          >
            <IconGrelha />
          </BotaoBarra>
          <BotaoBarra
            dica={fiacaoVisivel ? "Ocultar fiação" : "Mostrar fiação"}
            aria-label={fiacaoVisivel ? "Ocultar fiação dos eletrodutos" : "Mostrar fiação dos eletrodutos"}
            ativo={fiacaoVisivel}
            disabled={semProjeto || modo3D}
            onClick={onToggleFiacao}
          >
            <IconFiacao />
          </BotaoBarra>
          <BotaoBarra
            dica={circuitosVisiveis ? "Ocultar circuitos na planta" : "Circuitos na planta"}
            ativo={circuitosVisiveis}
            disabled={semProjeto || modo3D || !onToggleCircuitos}
            onClick={onToggleCircuitos}
          >
            <IconCircuitosPlanta />
          </BotaoBarra>
        </div>

        <div className="tbar-divider" />

        {/* ─── Utilitários ───────────────────────────────────────── */}
        <div className="tbar-cluster tbar-cluster-edge">
          <BotaoBarra
            dica={tema === "dark" ? "Modo claro" : "Modo escuro"}
            aria-label={tema === "dark" ? "Mudar para o modo claro" : "Mudar para o modo escuro"}
            onClick={alternarTema}
          >
            {tema === "dark" ? <IconSol /> : <IconLua />}
          </BotaoBarra>
          <BotaoBarra
            dica="Painel de propriedades"
            aria-label="Abrir ou fechar o painel de propriedades"
            ativo={painelDireitoAberto}
            onClick={onTogglePainelDireito}
          >
            <IconPainel />
          </BotaoBarra>
        </div>
      </div>
    </div>
  );
}
