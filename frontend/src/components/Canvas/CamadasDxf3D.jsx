import React, { useMemo, useState } from "react";
import SeccaoExpansivel from "./SeccaoExpansivel";
import {
  TIPOS_CAMADA, agruparCamadas, contarEntidadesPorCamada, tipoDoGrupo,
} from "../../utils/camadasDxf";

const ALTURA_PADRAO_M = 2.8;

function SeletorTipo({ valor, onEscolher, rotulo }) {
  return (
    <div className="tipo-seletor" role="radiogroup" aria-label={rotulo}>
      {TIPOS_CAMADA.map((t) => (
        <button
          key={t.valor}
          type="button"
          role="radio"
          aria-checked={valor === t.valor}
          className={`tipo-opcao ${valor === t.valor ? "ativa" : ""}`}
          title={t.nome}
          aria-label={t.nome}
          onClick={() => onEscolher(t.valor)}
        >
          {t.icone}
        </button>
      ))}
      {valor == null && <span className="tipo-misto" title="As camadas deste grupo têm tipos diferentes">misto</span>}
    </div>
  );
}

/**
 * Camadas do DXF na vista 3D: agrupadas pelo nome (as canetas do ArchiCAD
 * ficam juntas), só as que têm desenho, com o tipo escolhido por ícones e a
 * altura das paredes. Cada grupo pode abrir-se para mudar uma camada sozinha.
 */
export default function CamadasDxf3D({ geometria, configs, alturas, onTipo, onAltura, onRepor }) {
  const [filtro, setFiltro] = useState("");
  const [abertos, setAbertos] = useState({});
  const contagem = useMemo(() => contarEntidadesPorCamada(geometria), [geometria]);
  const nomes = useMemo(() => Object.keys(configs), [configs]);
  const grupos = useMemo(() => agruparCamadas(nomes, contagem), [nomes, contagem]);

  const porTipo = {};
  for (const g of grupos) {
    const tipo = tipoDoGrupo(g, configs) ?? "misto";
    porTipo[tipo] = (porTipo[tipo] || 0) + 1;
  }
  const resumo = [
    `${grupos.length} grupos`,
    ...TIPOS_CAMADA.filter((t) => porTipo[t.valor]).map((t) => `${t.icone} ${porTipo[t.valor]}`),
    porTipo.misto ? `misto ${porTipo.misto}` : null,
  ].filter(Boolean).join(" · ");

  const termo = filtro.trim().toLowerCase();
  const visiveis = termo
    ? grupos.filter((g) => g.base.toLowerCase().includes(termo) || g.camadas.some((c) => c.toLowerCase().includes(termo)))
    : grupos;

  return (
    <SeccaoExpansivel titulo="Camadas da planta (3D)" resumo={resumo}>
      <p className="camadas-ajuda">
        Escolha como cada camada aparece no 3D. Só aparecem as camadas com desenho; as que diferem só na caneta estão juntas.
      </p>
      {grupos.length > 6 && (
        <input
          type="search"
          className="camadas-filtro"
          placeholder="Procurar camada…"
          value={filtro}
          aria-label="Procurar camada"
          onChange={(e) => setFiltro(e.target.value)}
        />
      )}
      <ul className="camadas-lista">
        {visiveis.map((g) => {
          const tipo = tipoDoGrupo(g, configs);
          const aberto = !!abertos[g.base];
          const varias = g.camadas.length > 1;
          return (
            <li key={g.base} className="camada-grupo">
              <div className="camada-cabecalho">
                {varias ? (
                  <button
                    type="button"
                    className={`camada-expandir ${aberto ? "aberto" : ""}`}
                    aria-expanded={aberto}
                    aria-label={aberto ? `Fechar as camadas de ${g.base}` : `Ver as ${g.camadas.length} camadas de ${g.base}`}
                    onClick={() => setAbertos((a) => ({ ...a, [g.base]: !aberto }))}
                  >
                    ▸
                  </button>
                ) : (
                  <span className="camada-expandir-vazio" />
                )}
                <span className="camada-nome" title={g.camadas.join("\n")}>{g.base}</span>
                <span className="camada-contagem" title={`${g.entidades} elementos em ${g.camadas.length} camada(s)`}>
                  {varias ? `${g.camadas.length} cam. · ` : ""}{g.entidades}
                </span>
              </div>
              <div className="camada-controlos">
                <SeletorTipo valor={tipo} rotulo={`Tipo de ${g.base}`} onEscolher={(t) => onTipo(g.camadas, t)} />
                {tipo === "parede" && (
                  <label className="camada-altura" title="Altura das paredes desta camada">
                    <input
                      type="number" min="1" max="8" step="0.1"
                      value={alturas[g.camadas[0]] || ALTURA_PADRAO_M}
                      aria-label={`Altura das paredes de ${g.base}`}
                      onChange={(e) => {
                        const valor = parseFloat(e.target.value);
                        if (!Number.isNaN(valor) && valor >= 1 && valor <= 8) onAltura(g.camadas, valor);
                      }}
                    />
                    <span>m</span>
                  </label>
                )}
              </div>
              {aberto && (
                <ul className="camada-membros">
                  {g.camadas.map((c) => (
                    <li key={c}>
                      <span className="camada-membro-nome" title={c}>{c}</span>
                      <SeletorTipo valor={configs[c] || "mobiliario"} rotulo={`Tipo de ${c}`} onEscolher={(t) => onTipo([c], t)} />
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
        {visiveis.length === 0 && <li className="camadas-vazio">Nenhuma camada com esse nome.</li>}
      </ul>
      <button type="button" className="camadas-repor" onClick={onRepor}>Repor deteção automática</button>
    </SeccaoExpansivel>
  );
}
