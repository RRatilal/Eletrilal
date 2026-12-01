import React, { useRef } from "react";
import { api } from "../../api/client";
import { useToast } from "../Toast/Toast";
import { useTema } from "../../hooks/ThemeContext";
import {
  IconVoltar,
  IconCarregarDXF,
  IconPlantaPDF,
  IconPdfParaDxf,
  IconExportarPDF,
  IconExportarDXF,
  IconExportarPNG,
  IconVista3D,
  IconGrelha,
  IconFiacao,
  IconSol,
  IconLua,
  IconPainel,
} from "./ToolbarIcons";
import "./Toolbar.css";

const ESTADO_AUTOSAVE = {
  guardado: "Guardado automaticamente",
  pendente: "A guardar...",
  "a-guardar": "A guardar...",
};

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
}) {
  const inputRef = useRef(null);
  const toast = useToast();
  const { tema, alternarTema } = useTema();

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
      {/* ─── Marca / projeto ─────────────────────────────────────── */}
      <div className="tbar-left">
        <button
          type="button"
          className="tbtn"
          onClick={onVoltar}
          data-tip="Voltar aos projetos"
          aria-label="Voltar aos projetos"
        >
          <IconVoltar />
        </button>

        <div className="tbar-divider" />

        <div className="tbar-brand" title={projeto?.nome || "Sem projeto"}>
          <span className="brand-wordmark">Electrilal</span>
          <span className="brand-sep">/</span>
          <span className="brand-projeto">{projeto?.nome || "Sem projeto"}</span>
        </div>

        {autosaveEstado && (
          <span
            className={`autosave-dot ${autosaveEstado}`}
            data-tip={ESTADO_AUTOSAVE[autosaveEstado]}
            aria-label={ESTADO_AUTOSAVE[autosaveEstado]}
          />
        )}
      </div>

      {/* ─── Ações ───────────────────────────────────────────────── */}
      <div className="tbar-right">
        {/* Ficheiros: importar */}
        <div className="tbar-cluster">
          <button
            type="button"
            className="tbtn"
            disabled={!projeto}
            onClick={() => inputRef.current && inputRef.current.click()}
            data-tip="Carregar planta DXF"
            aria-label="Carregar planta DXF"
          >
            <IconCarregarDXF />
          </button>
          <input
            type="file"
            accept=".dxf"
            ref={inputRef}
            style={{ display: "none" }}
            onChange={handleFileChange}
          />
          <button
            type="button"
            className="tbtn"
            disabled={!projeto}
            onClick={onImportarPlantaPDF}
            data-tip="Importar planta PDF"
            aria-label="Importar planta PDF"
          >
            <IconPlantaPDF />
          </button>
          <button
            type="button"
            className="tbtn"
            disabled={!projeto}
            onClick={onPdfToDxf}
            data-tip="PDF para DXF"
            aria-label="Converter PDF para DXF"
          >
            <IconPdfParaDxf />
          </button>
        </div>

        <div className="tbar-divider" />

        {/* Exportar */}
        <div className="tbar-cluster">
          <button
            type="button"
            className="tbtn"
            disabled={!projeto}
            onClick={onExportarPDF}
            data-tip="Exportar PDF"
            aria-label="Exportar PDF"
          >
            <IconExportarPDF />
          </button>
          <button
            type="button"
            className="tbtn"
            disabled={!projeto}
            onClick={handleExportarDxf}
            data-tip="Exportar DXF"
            aria-label="Exportar DXF"
          >
            <IconExportarDXF />
          </button>
          <button
            type="button"
            className="tbtn"
            disabled={!projeto || modo3D}
            onClick={onExportarPNG}
            data-tip="Exportar PNG"
            aria-label="Exportar imagem PNG"
          >
            <IconExportarPNG />
          </button>
        </div>

        <div className="tbar-divider" />

        {/* Vista */}
        <div className="tbar-cluster">
          <button
            type="button"
            className={`tbtn ${modo3D ? "active" : ""}`}
            disabled={!projeto}
            onClick={onToggleModo3D}
            data-tip={modo3D ? "Voltar à vista 2D" : "Ver em 3D"}
            aria-label={modo3D ? "Voltar à vista 2D" : "Ver em 3D"}
          >
            <IconVista3D />
          </button>
          <button
            type="button"
            className={`tbtn ${gridVisivel ? "active" : ""}`}
            disabled={!projeto}
            onClick={onToggleGrid}
            data-tip={gridVisivel ? "Ocultar grelha" : "Mostrar grelha"}
            aria-label={gridVisivel ? "Ocultar grelha" : "Mostrar grelha"}
          >
            <IconGrelha />
          </button>
          <button
            type="button"
            className={`tbtn ${fiacaoVisivel ? "active" : ""}`}
            disabled={!projeto || modo3D}
            onClick={onToggleFiacao}
            data-tip={fiacaoVisivel ? "Ocultar fiação" : "Mostrar fiação"}
            aria-label={fiacaoVisivel ? "Ocultar fiação dos eletrodutos" : "Mostrar fiação dos eletrodutos"}
          >
            <IconFiacao />
          </button>
        </div>

        <div className="tbar-divider" />

        {/* Utilitários */}
        <div className="tbar-cluster tbar-cluster-edge">
          <button
            type="button"
            className="tbtn"
            onClick={alternarTema}
            data-tip={tema === "dark" ? "Modo claro" : "Modo escuro"}
            aria-label={tema === "dark" ? "Mudar para o modo claro" : "Mudar para o modo escuro"}
          >
            {tema === "dark" ? <IconSol /> : <IconLua />}
          </button>
          <button
            type="button"
            className={`tbtn ${painelDireitoAberto ? "active" : ""}`}
            onClick={onTogglePainelDireito}
            data-tip="Painel de propriedades"
            aria-label="Abrir ou fechar o painel de propriedades"
          >
            <IconPainel />
          </button>
        </div>
      </div>
    </div>
  );
}
