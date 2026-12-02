import React, { useState } from "react";
import { ESCALA_PX_POR_METRO } from "../../hooks/useFabricCanvas";
import { api } from "../../api/client";
import { useToast } from "../Toast/Toast";

export default function CondutoFields({
  conexao,
  electricalData,
  setElectricalData,
  canvasInstance,
  circuitos,
  loading,
  withLoading,
  onConexaoAtualizada,
}) {
  const toast = useToast();
  const conn = conexao;
  const [circuitoParaBloquear, setCircuitoParaBloquear] = useState("");

  const localizacao = electricalData?.localizacao || conn?.localizacao || "teto_parede";
  const circuitosBloqueados = electricalData?.circuitos_bloqueados || conn?.circuitos_bloqueados || [];
  const isCurved = electricalData?.c1_x != null && electricalData?.c1_y != null;

  async function handleCurvar() {
    if (!canvasInstance || !electricalData?.connectionId) return;
    const targetObj = canvasInstance.getObjects().find(
      (o) => o.data?.isConnection && o.data?.connectionId === electricalData.connectionId
    );
    if (!targetObj || !targetObj.path || targetObj.path.length < 2) return;

    const origX = targetObj.path[0][1];
    const origY = targetObj.path[0][2];
    const lastIdx = targetObj.path.length - 1;
    const destX = targetObj.path[lastIdx][3] ?? targetObj.path[lastIdx][1];
    const destY = targetObj.path[lastIdx][4] ?? targetObj.path[lastIdx][2];

    const mx = (origX + destX) / 2;
    const my = (origY + destY) / 2;
    const dx = destX - origX;
    const dy = destY - origY;
    const len = Math.hypot(dx, dy) || 1;
    const nx = -dy / len;
    const ny = dx / len;

    const c1_px = mx + nx * 40;
    const c1_py = my + ny * 40;

    const worldX = c1_px / ESCALA_PX_POR_METRO;
    const worldY = -c1_py / ESCALA_PX_POR_METRO;

    try {
      const atualizado = await api.atualizarConexao(electricalData.connectionId, {
        c1_x: worldX,
        c1_y: worldY,
      });
      onConexaoAtualizada?.(atualizado);
      if (setElectricalData) {
        setElectricalData((prev) => ({ ...prev, c1_x: worldX, c1_y: worldY }));
      }
      toast.success("Conduto curvado com sucesso!");
    } catch (err) {
      toast.error(`Erro ao curvar conduto: ${err.message}`);
    }
  }

  async function handleRemoverCurva() {
    if (!electricalData?.connectionId) return;
    try {
      const atualizado = await api.atualizarConexao(electricalData.connectionId, {
        c1_x: null,
        c1_y: null,
      });
      onConexaoAtualizada?.(atualizado);
      if (setElectricalData) {
        setElectricalData((prev) => ({ ...prev, c1_x: null, c1_y: null }));
      }
      toast.success("Curva removida do conduto");
    } catch (err) {
      toast.error(`Erro ao remover curva: ${err.message}`);
    }
  }

  function handleToggleEditarHandle() {
    if (!canvasInstance || !electricalData?.connectionId) return;
    const handleObj = canvasInstance.getObjects().find(
      (o) => o.data?.isCurveHandle && o.data?.connectionId === electricalData.connectionId
    );
    if (handleObj) {
      handleObj.set("visible", !handleObj.visible);
      canvasInstance.requestRenderAll();
      toast.info(handleObj.visible ? "Alça de edição exibida" : "Alça de edição oculta");
    } else {
      toast.info("Selecione novamente o conduto para exibir a alça de edição");
    }
  }

  function handleLocalizacaoChange(val) {
    if (setElectricalData) {
      setElectricalData((prev) => ({ ...prev, localizacao: val }));
    }
  }

  function resolverCircuitoBloqueado(item) {
    const chave = String(item);
    const porId = circuitos.find((c) => String(c.id) === chave);
    if (porId) return porId;
    if (!/^\d+$/.test(chave)) {
      return circuitos.find((c) => c.nome === chave) || null;
    }
    return null;
  }

  function handleAdicionarBloqueio() {
    if (!circuitoParaBloquear) return;
    const selecionado = circuitos.find((c) => String(c.id) === String(circuitoParaBloquear));
    const jaBloqueado = circuitosBloqueados.some((item) => {
      if (String(item) === String(circuitoParaBloquear)) return true;
      return selecionado?.nome && String(item) === selecionado.nome && !/^\d+$/.test(String(item));
    });
    if (jaBloqueado) {
      toast.warning("Este circuito já está bloqueado neste conduto.");
      return;
    }
    const novaLista = [...circuitosBloqueados, String(circuitoParaBloquear)];
    if (setElectricalData) {
      setElectricalData((prev) => ({ ...prev, circuitos_bloqueados: novaLista }));
    }
    setCircuitoParaBloquear("");
  }

  function handleRemoverBloqueio(item) {
    const novaLista = circuitosBloqueados.filter((c) => c !== item);
    if (setElectricalData) {
      setElectricalData((prev) => ({ ...prev, circuitos_bloqueados: novaLista }));
    }
  }

  const handleSalvarConduto = withLoading("conduto", async () => {
    if (!electricalData?.connectionId) return;
    try {
      const atualizado = await api.atualizarConexao(electricalData.connectionId, {
        localizacao,
        circuitos_bloqueados: circuitosBloqueados,
      });
      onConexaoAtualizada?.(atualizado);
      toast.success("Conduto atualizado com sucesso!");
    } catch (err) {
      toast.error(`Erro ao atualizar conduto: ${err.message}`);
    }
  });

  return (
    <div className="conduto-fields">
      <div className="field-group">
        <span className="field-group-title">Localização do Eletroduto</span>
        <label className="radio-label">
          <input
            type="radio"
            name="localizacao"
            value="teto_parede"
            checked={localizacao === "teto_parede"}
            onChange={() => handleLocalizacaoChange("teto_parede")}
          />
          <span>Teto/parede</span>
        </label>
        <label className="radio-label">
          <input
            type="radio"
            name="localizacao"
            value="subterraneo"
            checked={localizacao === "subterraneo"}
            onChange={() => handleLocalizacaoChange("subterraneo")}
          />
          <span>Subterrâneo</span>
        </label>
      </div>

      <div className="field-group">
        <span className="field-group-title">Curvas</span>
        <div className="button-row">
          {!isCurved ? (
            <button type="button" className="btn-action primary" onClick={handleCurvar}>
              ╭ Curvar
            </button>
          ) : (
            <>
              <button type="button" className="btn-action secondary" onClick={handleToggleEditarHandle}>
                ✏ Editar
              </button>
              <button type="button" className="btn-action danger" onClick={handleRemoverCurva}>
                🗑 Remover curva
              </button>
            </>
          )}
        </div>
      </div>

      <div className="field-group">
        <span className="field-group-title">Bloquear passagem de circuito</span>
        <div className="select-add-row">
          <select
            value={circuitoParaBloquear}
            onChange={(e) => setCircuitoParaBloquear(e.target.value)}
          >
            <option value="">Selecione um circuito...</option>
            {circuitos.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.nome}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn-add"
            onClick={handleAdicionarBloqueio}
            disabled={!circuitoParaBloquear}
          >
            + Adicionar
          </button>
        </div>

        <div className="blocked-list-container">
          <span className="field-sublabel">Circuitos bloqueados:</span>
          {circuitosBloqueados.length === 0 ? (
            <span className="empty-hint">Nenhum circuito bloqueado</span>
          ) : (
            <ul className="blocked-list">
              {circuitosBloqueados.map((item) => {
                const circResolvido = resolverCircuitoBloqueado(item);
                const rotulo = circResolvido?.nome || `Circuito ${item}`;
                return (
                  <li key={item} className="blocked-item">
                    <span>{rotulo}</span>
                    <button
                      type="button"
                      className="btn-remove-blocked"
                      onClick={() => handleRemoverBloqueio(item)}
                    >
                      ×
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      <button
        type="button"
        className="btn-submit-atualizar"
        onClick={handleSalvarConduto}
        disabled={loading["conduto"]}
      >
        {loading["conduto"] ? "A atualizar..." : "Atualizar"}
      </button>
    </div>
  );
}
