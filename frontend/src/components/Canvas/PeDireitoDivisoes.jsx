import React, { useState } from "react";
import SeccaoExpansivel from "./SeccaoExpansivel";

export const PE_DIREITO_PADRAO_M = 2.8;
const MIN = 2.0;
const MAX = 6.0;
const metros = (v) => String(Math.round(v * 100) / 100).replace(".", ",");
const valido = (v) => !Number.isNaN(v) && v >= MIN && v <= MAX;

/** Pé-direito de cada divisão na vista 3D, com um campo para aplicar o mesmo a todas. */
export default function PeDireitoDivisoes({ rooms, alturas, onMudar, onMudarTodas }) {
  const [todas, setTodas] = useState(String(PE_DIREITO_PADRAO_M));
  const valores = rooms.map((r) => alturas[r.id] || PE_DIREITO_PADRAO_M);
  const minimo = Math.min(...valores);
  const maximo = Math.max(...valores);
  const resumo = `${rooms.length} divisões · ${minimo === maximo ? metros(minimo) : `${metros(minimo)}–${metros(maximo)}`} m`;

  return (
    <SeccaoExpansivel titulo="Pé-direito por divisão" resumo={resumo}>
      <div className="pd-todas">
        <span>Todas as divisões</span>
        <input
          type="number" min={MIN} max={MAX} step="0.1"
          value={todas}
          aria-label="Pé-direito para todas as divisões"
          onChange={(e) => setTodas(e.target.value)}
        />
        <span className="pd-unidade">m</span>
        <button
          type="button"
          className="pd-aplicar"
          disabled={!valido(parseFloat(todas))}
          onClick={() => onMudarTodas(parseFloat(todas))}
        >
          Aplicar
        </button>
      </div>
      <div className="pd-lista">
        {rooms.map((r) => (
          <label key={r.id} className="pd-linha">
            <span className="pd-nome" title={r.nome}>{r.nome || `Divisão ${r.id}`}</span>
            <input
              type="number" min={MIN} max={MAX} step="0.1"
              value={alturas[r.id] || PE_DIREITO_PADRAO_M}
              onChange={(e) => {
                const valor = parseFloat(e.target.value);
                if (valido(valor)) onMudar(r.id, valor);
              }}
            />
            <span className="pd-unidade">m</span>
          </label>
        ))}
      </div>
    </SeccaoExpansivel>
  );
}
