import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../../api/client";
import "../ExportPdf/ExportPdfModal.css";
import "./OrcamentoModal.css";

/**
 * Orçamento / lista de materiais. As quantidades vêm do servidor; os preços
 * unitários escrevem-se aqui e ficam guardados neste browser (são a tabela de
 * preços do utilizador, partilhada por todos os projetos).
 */
export const CHAVE_PRECOS = "electrilal_precos_orcamento";
const euros = new Intl.NumberFormat("pt-PT", { style: "currency", currency: "EUR" });
const quantidades = new Intl.NumberFormat("pt-PT", { maximumFractionDigits: 1 });

function lerPrecos() {
  try {
    const guardado = JSON.parse(localStorage.getItem(CHAVE_PRECOS) || "{}");
    return guardado && typeof guardado === "object" ? guardado : {};
  } catch {
    return {};
  }
}

function gravarPrecos(precos) {
  try {
    localStorage.setItem(CHAVE_PRECOS, JSON.stringify(precos));
  } catch {
    // localStorage indisponível: os preços valem só para esta sessão
  }
}

const numeroCsv = (n) => String(Math.round(n * 100) / 100).replace(".", ",");
const textoCsv = (t) => `"${String(t ?? "").replace(/"/g, '""')}"`;

export function linhasCsv(itens, precos) {
  const linhas = [["Categoria", "Descrição", "Unidade", "Quantidade", "Preço unitário (€)", "Total (€)"].map(textoCsv).join(";")];
  for (const item of itens) {
    const preco = Number(precos[item.chave]) || 0;
    linhas.push([
      textoCsv(item.categoria), textoCsv(item.descricao + (item.estimado ? " (estimado)" : "")), textoCsv(item.unidade),
      numeroCsv(item.quantidade), numeroCsv(preco), numeroCsv(item.quantidade * preco),
    ].join(";"));
  }
  const total = itens.reduce((s, i) => s + i.quantidade * (Number(precos[i.chave]) || 0), 0);
  linhas.push(["", textoCsv("Total"), "", "", "", numeroCsv(total)].join(";"));
  return linhas;
}

export default function OrcamentoModal({ projeto, onClose }) {
  const [dados, setDados] = useState(null);
  const [erro, setErro] = useState(null);
  const [precos, setPrecos] = useState(lerPrecos);

  useEffect(() => {
    let ativo = true;
    api.obterOrcamento(projeto.id)
      .then((r) => { if (ativo) setDados(r); })
      .catch((e) => { if (ativo) setErro(e.message); });
    return () => { ativo = false; };
  }, [projeto.id]);

  useEffect(() => { gravarPrecos(precos); }, [precos]);

  useEffect(() => {
    const fechar = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", fechar);
    return () => window.removeEventListener("keydown", fechar);
  }, [onClose]);

  const itens = useMemo(() => dados?.itens ?? [], [dados]);
  const grupos = useMemo(() => {
    const porCategoria = new Map();
    for (const item of itens) {
      if (!porCategoria.has(item.categoria)) porCategoria.set(item.categoria, []);
      porCategoria.get(item.categoria).push(item);
    }
    return [...porCategoria.entries()];
  }, [itens]);
  const total = itens.reduce((s, i) => s + i.quantidade * (Number(precos[i.chave]) || 0), 0);
  const semPreco = itens.filter((i) => !(Number(precos[i.chave]) > 0)).length;

  function mudarPreco(chave, valor) {
    setPrecos((atual) => {
      const novo = { ...atual };
      if (valor === "" || Number.isNaN(Number(valor))) delete novo[chave];
      else novo[chave] = Math.max(0, Number(valor));
      return novo;
    });
  }

  function exportarCsv() {
    const conteudo = "﻿" + linhasCsv(itens, precos).join("\r\n");
    const url = URL.createObjectURL(new Blob([conteudo], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `Orcamento_${String(projeto.nome || "projeto").replace(/[^\w-]+/g, "_")}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return createPortal(
    <div className="export-pdf-overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="export-pdf-modal orc-modal" role="dialog" aria-modal="true" aria-labelledby="orc-titulo">
        <header className="export-pdf-header">
          <div>
            <span className="export-pdf-kicker">ORÇAMENTO</span>
            <h2 id="orc-titulo">{projeto.nome}</h2>
            <p>Lista de materiais a partir da planta. Escreva os preços unitários — ficam guardados neste browser.</p>
          </div>
          <button type="button" className="export-pdf-close" onClick={onClose} aria-label="Fechar">×</button>
        </header>

        <div className="export-pdf-body">
          {erro && <div className="export-pdf-error" role="alert">{erro}</div>}
          {!dados && !erro && <p className="orc-a-carregar">A calcular as quantidades…</p>}
          {dados && itens.length === 0 && <p className="orc-a-carregar">Ainda não há componentes na planta.</p>}
          {itens.length > 0 && (
            <table className="orc-tabela">
              <thead>
                <tr>
                  <th>Material</th>
                  <th className="orc-num">Qtd.</th>
                  <th className="orc-num">Preço unit.</th>
                  <th className="orc-num">Total</th>
                </tr>
              </thead>
              {grupos.map(([categoria, lista]) => (
                <tbody key={categoria}>
                  <tr className="orc-categoria"><th colSpan={4}>{categoria}</th></tr>
                  {lista.map((item) => {
                    const preco = precos[item.chave];
                    const linha = item.quantidade * (Number(preco) || 0);
                    return (
                      <tr key={item.chave}>
                        <td>
                          {item.descricao}
                          {item.estimado && <span className="orc-estimado" title="Quantidade estimada">estimado</span>}
                        </td>
                        <td className="orc-num">{quantidades.format(item.quantidade)} {item.unidade}</td>
                        <td className="orc-num">
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            inputMode="decimal"
                            aria-label={`Preço unitário de ${item.descricao}`}
                            value={preco ?? ""}
                            placeholder="0,00"
                            onChange={(e) => mudarPreco(item.chave, e.target.value)}
                          />
                        </td>
                        <td className="orc-num">{linha ? euros.format(linha) : "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              ))}
              <tfoot>
                <tr>
                  <th colSpan={3}>Total{semPreco ? ` (${semPreco} sem preço)` : ""}</th>
                  <th className="orc-num">{euros.format(total)}</th>
                </tr>
              </tfoot>
            </table>
          )}
          {dados?.notas?.length > 0 && (
            <ul className="orc-notas">
              {dados.notas.map((nota) => <li key={nota}>{nota}</li>)}
            </ul>
          )}
        </div>

        <footer className="export-pdf-footer">
          <button type="button" className="export-pdf-secondary" onClick={onClose}>Fechar</button>
          <button type="button" className="export-pdf-primary" onClick={exportarCsv} disabled={itens.length === 0}>
            Exportar CSV
          </button>
        </footer>
      </div>
    </div>,
    document.body,
  );
}
