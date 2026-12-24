import React, { useState } from "react";

/** Secção do painel 3D que abre e fecha; o resumo fica visível quando está fechada. */
export default function SeccaoExpansivel({ titulo, resumo, abertaInicial = false, children }) {
  const [aberta, setAberta] = useState(abertaInicial);
  return (
    <section className={`seccao-3d ${aberta ? "aberta" : ""}`}>
      <button
        type="button"
        className="seccao-3d-cabecalho"
        aria-expanded={aberta}
        onClick={() => setAberta((v) => !v)}
      >
        <svg className="seccao-3d-seta" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <polyline points="9 6 15 12 9 18" />
        </svg>
        <span className="seccao-3d-titulo">{titulo}</span>
        {resumo && <span className="seccao-3d-resumo">{resumo}</span>}
      </button>
      {aberta && <div className="seccao-3d-corpo">{children}</div>}
    </section>
  );
}
