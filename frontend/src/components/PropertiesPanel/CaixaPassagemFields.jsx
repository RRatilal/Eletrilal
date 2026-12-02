import React from "react";

export default function CaixaPassagemFields({
  electricalData: ed,
  setElectricalData: setEd,
  loading: ld,
  getCaixaDados,
  handleSalvarCaixa,
}) {
  const dados = getCaixaDados();

  function atualizarCampo(campo, valorPadrao, val, aninhado = false) {
    const finalVal = val || valorPadrao;
    handleSalvarCaixa({ ...getCaixaDados(), [campo]: finalVal });
    if (setEd) {
      setEd((prev) => ({
        ...prev,
        [campo]: aninhado ? { ...(prev?.[campo] || {}), value: finalVal } : finalVal,
      }));
    }
  }

  return (
    <>
      <label>
        <span className="field-label">Nome</span>
        <input
          type="text"
          defaultValue={ed?.nome?.value ?? dados.nome}
          placeholder="CX1"
          onBlur={(e) => atualizarCampo("nome", "CX1", e.target.value, true)}
          disabled={ld["caixa"]}
        />
      </label>
      <label>
        <span className="field-label">Descrição</span>
        <input
          type="text"
          defaultValue={ed?.descricao ?? dados.descricao}
          placeholder="PVC 4x4"
          onBlur={(e) => atualizarCampo("descricao", "PVC 4x4", e.target.value)}
          disabled={ld["caixa"]}
        />
      </label>
      <label>
        <span className="field-label">Altura (mm)</span>
        <input
          type="text"
          defaultValue={ed?.altura?.value ?? dados.altura}
          placeholder="280,00"
          onBlur={(e) => atualizarCampo("altura", "280,00", e.target.value, true)}
          disabled={ld["caixa"]}
        />
      </label>
      <label>
        <span className="field-label">Tamanho</span>
        <input
          type="text"
          defaultValue={ed?.tamanho ?? dados.tamanho}
          placeholder="100x100"
          onBlur={(e) => atualizarCampo("tamanho", "100x100", e.target.value)}
          disabled={ld["caixa"]}
        />
      </label>
    </>
  );
}
