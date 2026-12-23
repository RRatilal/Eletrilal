import React from "react";
import "./LegendaCircuitos.css";

/**
 * Legenda dos circuitos sobre a planta (número e cor iguais aos rótulos
 * junto aos componentes). Aparece com o botão "Circuitos na planta".
 */
export default function LegendaCircuitos({ linhas = [], onFechar }) {
  return (
    <div className="legenda-circuitos" role="region" aria-label="Legenda dos circuitos">
      <div className="legenda-cabecalho">
        <span>Circuitos</span>
        <button type="button" className="legenda-fechar" onClick={onFechar} aria-label="Ocultar circuitos na planta">
          ×
        </button>
      </div>
      {linhas.length === 0 ? (
        <p className="legenda-vazia">Ainda não há circuitos — use "Dividir circuitos automaticamente".</p>
      ) : (
        <ul className="legenda-lista">
          {linhas.map((linha) => (
            <li key={linha.id}>
              <span className="legenda-numero" style={{ background: linha.cor }}>{linha.numero}</span>
              <span className="legenda-nome" title={linha.nome}>{linha.nome}</span>
              <span className="legenda-pontos" title="Pontos no circuito">{linha.pontos}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
