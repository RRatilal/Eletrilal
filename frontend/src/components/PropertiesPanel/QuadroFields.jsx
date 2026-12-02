import React, { useState } from "react";
import { api } from "../../api/client";
import { useToast } from "../Toast/Toast";

export default function QuadroFields({
  componente,
  componentes,
  electricalData: ed,
  setElectricalData: setEd,
  onComponenteAtualizado,
  atualizarNoCanvas,
}) {
  const toast = useToast();
  const isParcial = componente?.tipo === "quadro_parcial";
  const titulo = isParcial ? "Quadro Parcial (QP)" : "Quadro Geral (QGBT)";

  let parsedData = {
    rotulo: componente?.rotulo || (isParcial ? "QP - Anexo" : "QGBT"),
    incluir_idr: true,
    incluir_dps: true,
    tipo_fase: "trifasico",
    quadro_pai_id: null,
  };
  if (componente?.rotulo) {
    try {
      const obj = JSON.parse(componente.rotulo);
      if (obj && typeof obj === "object") {
        parsedData = { ...parsedData, ...obj };
      }
    } catch {}
  }

  const [rotuloVal, setRotuloVal] = useState(parsedData.rotulo || (isParcial ? "QP - Anexo" : "QGBT"));
  const [incluirIdr, setIncluirIdr] = useState(ed?.incluir_idr ?? parsedData.incluir_idr ?? true);
  const [incluirDps, setIncluirDps] = useState(ed?.incluir_dps ?? parsedData.incluir_dps ?? true);
  const [tipoFase, setTipoFase] = useState(ed?.tipo_fase ?? parsedData.tipo_fase ?? "trifasico");
  const [quadroPaiId, setQuadroPaiId] = useState(ed?.quadro_pai_id ?? parsedData.quadro_pai_id ?? "");

  const quadrosDisponiveis = componentes.filter(
    (c) => (c.tipo === "quadro" || c.tipo === "quadro_parcial") && c.id !== componente?.id
  );

  async function handleSalvarQuadro() {
    const novosDadosJson = JSON.stringify({
      nome: rotuloVal,
      rotulo: rotuloVal,
      incluir_idr: incluirIdr,
      incluir_dps: incluirDps,
      tipo_fase: tipoFase,
      quadro_pai_id: quadroPaiId ? parseInt(quadroPaiId, 10) : null,
    });

    try {
      const atualizado = await api.atualizarComponente(componente.id, {
        rotulo: novosDadosJson,
      });
      onComponenteAtualizado?.(atualizado);
      if (setEd) {
        setEd((prev) => ({
          ...prev,
          nome: { value: rotuloVal, visible: true },
          incluir_idr: incluirIdr,
          incluir_dps: incluirDps,
          tipo_fase: tipoFase,
          quadro_pai_id: quadroPaiId ? parseInt(quadroPaiId, 10) : null,
        }));
      }
      atualizarNoCanvas?.({
        comando: { value: rotuloVal, visible: true },
        rotulo: rotuloVal,
      });
      toast.success(`${titulo} atualizado com sucesso!`);
    } catch (err) {
      toast.error(`Erro ao atualizar quadro: ${err.message}`);
    }
  }

  return (
    <div className="quadro-form-box">
      <div className="quadro-form-group">
        <label className="quadro-field-label">Rótulo / Nome</label>
        <input
          type="text"
          className="quadro-input-text"
          value={rotuloVal}
          onChange={(e) => setRotuloVal(e.target.value)}
          placeholder={isParcial ? "QP - Anexo" : "QGBT"}
        />
      </div>

      <div className="quadro-checkbox-row">
        <span className="quadro-checkbox-text">
          {isParcial ? "Incluir IDR parcial" : "Incluir IDR geral"}
        </span>
        <input
          type="checkbox"
          className="quadro-custom-checkbox"
          checked={incluirIdr}
          onChange={(e) => setIncluirIdr(e.target.checked)}
        />
      </div>

      <div className="quadro-checkbox-row">
        <span className="quadro-checkbox-text">Incluir DPS</span>
        <input
          type="checkbox"
          className="quadro-custom-checkbox"
          checked={incluirDps}
          onChange={(e) => setIncluirDps(e.target.checked)}
        />
      </div>

      <fieldset className="quadro-phase-fieldset">
        <legend className="quadro-field-label">Tipo de fase da alimentação</legend>
        {[
          ["monofasico", "Monofásico · 1P+N · 220 V"],
          ["bifasico", "Bifásico · 2P · 380 V"],
          ["trifasico", "Trifásico · 3P+N · 380/220 V"],
        ].map(([valor, texto]) => (
          <label key={valor} className="radio-label quadro-phase-option">
            <input
              type="radio"
              name={`tipo-fase-quadro-${componente.id}`}
              value={valor}
              checked={tipoFase === valor}
              onChange={() => setTipoFase(valor)}
            />
            <span>{texto}</span>
          </label>
        ))}
      </fieldset>

      {isParcial && (
        <div className="quadro-form-group" style={{ marginTop: "12px" }}>
          <label className="quadro-field-label">Alimentado por (Quadro Pai)</label>
          <select
            className="quadro-select"
            value={quadroPaiId || ""}
            onChange={(e) => setQuadroPaiId(e.target.value)}
          >
            <option value="">Nenhum (Direto da Rede)</option>
            {quadrosDisponiveis.map((q) => {
              let labelQ = q.rotulo || q.tipo;
              try {
                const p = JSON.parse(q.rotulo);
                if (p?.nome) labelQ = p.nome;
              } catch {}
              return (
                <option key={q.id} value={q.id}>
                  {labelQ} ({q.tipo === "quadro" ? "Quadro Geral" : "Quadro Parcial"})
                </option>
              );
            })}
          </select>
        </div>
      )}

      <button
        type="button"
        className="btn-quadro-submit"
        onClick={handleSalvarQuadro}
      >
        Atualizar
      </button>
    </div>
  );
}
