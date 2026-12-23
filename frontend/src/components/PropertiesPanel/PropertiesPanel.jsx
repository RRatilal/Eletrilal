import React, { useState, useEffect, useRef } from "react";
import { api } from "../../api/client";
import { useToast } from "../Toast/Toast";
import CaixaPassagemFields from "./CaixaPassagemFields";
import QuadroFields from "./QuadroFields";
import CondutoFields from "./CondutoFields";
import "./PropertiesPanel.css";

const LABELS_TIPO = {
  lampada: "Lâmpada",
  lampada_simples: "Ponto de Luz (Teto)",
  lampada_arandela: "Arandela (Parede)",
  lampada_spot: "Spot / Olho de Boi",
  lampada_tubular: "Lâmpada Tubular",
  lampada_led: "Fita de LED",
  lampada_led_fita: "Fita de LED",
  lampada_pendente: "Lustre / Pendente",
  lampada_jardim: "LED Jardim / Espeto",

  tomada: "Tomada",
  tomada_baixa: "Tomada Baixa",
  tomada_media: "Tomada Média",
  tomada_alta: "Tomada Alta",
  tomada_trifasica: "Tomada Trifásica",
  tomada_sensor: "Tomada com Sensor",
  tomada_dupla: "Tomada Dupla",
  tomada_tripla: "Tomada Tripla",

  telefonia: "Telefone (RJ11)",
  dados: "Rede de Dados (RJ45)",
  tv: "Tomada TV Coaxial",
  campainha: "Campainha / Interfone",
  camera: "Câmara CCTV",

  caixa_passagem: "Caixa de Passagem",
  passagem_sobe: "Caixa de Passagem (Sobe)",
  passagem_desce: "Caixa de Passagem (Desce)",

  interruptor: "Interruptor",
  interruptor_simples: "Interruptor Simples",
  interruptor_duplo: "Interruptor Duplo",
  interruptor_triplo: "Interruptor Triplo",
  interruptor_intermediario: "Interruptor Intermediário",
  interruptor_paralelo: "Interruptor Paralelo",
  interruptor_dimmer: "Interruptor Dimmer",
  interruptor_pulsador: "Pulsador de Campainha",
  quadro: "Quadro Geral (QGBT)",
  quadro_parcial: "Quadro Parcial (QP)",
  contador: "Contador de energia",
};

function getCategory(tipo) {
  if (tipo.startsWith("lampada")) return "lampada";
  if (tipo.startsWith("tomada")) return "tomada";
  if (tipo.startsWith("interruptor")) return "interruptor";
  if (tipo.startsWith("quadro")) return "quadro";
  if (["telefonia", "dados", "tv", "campainha", "camera"].includes(tipo)) return "telecom";
  if (tipo.startsWith("passagem")) return "passagem";
  return "outro";
}

/**
 * PropertiesPanel — Painel do componente seleccionado.
 * Mostra apenas o componente que está seleccionado no canvas.
 */
export default function PropertiesPanel({
  aberto,
  componente,
  selectedComponents = [],
  selectedComponentIds = [],
  isMultiSelection = false,
  componentes = [],
  conexao,
  circuitos = [],
  onComponenteAtualizado,
  onComponenteApagado,
  onConexaoAtualizada,
  electricalData,
  setElectricalData,
  atualizarNoCanvas,
  canvasInstance,
  limparSelecao,
  onRefreshData,
}) {
  const toast = useToast();
  const [loading, setLoading] = useState({});

  function withLoading(key, fn) {
    return async (...args) => {
      setLoading((prev) => ({ ...prev, [key]: true }));
      try {
        await fn(...args);
      } finally {
        setLoading((prev) => ({ ...prev, [key]: false }));
      }
    };
  }

  async function atualizarPotencia(componentId, potencia) {
    try {
      const atualizado = await api.atualizarComponente(componentId, { potencia_w: Number(potencia) });
      onComponenteAtualizado(atualizado);
    } catch (err) {
      toast.error(`Erro ao atualizar: ${err.message}`);
    }
  }

  async function atualizarRotulo(componentId, rotulo) {
    try {
      const atualizado = await api.atualizarComponente(componentId, { rotulo });
      onComponenteAtualizado(atualizado);
    } catch (err) {
      toast.error(`Erro ao atualizar rótulo: ${err.message}`);
    }
  }

  async function atribuirCircuito(componentId, circuitId) {
    try {
      const atualizado = await api.atualizarComponente(componentId, {
        circuit_id: circuitId ? Number(circuitId) : null,
      });
      onComponenteAtualizado(atualizado);
    } catch (err) {
      toast.error(`Erro ao atribuir circuito: ${err.message}`);
    }
  }

  const handlePotencia = withLoading("potencia", atualizarPotencia);
  const handleRotulo = withLoading("rotulo", atualizarRotulo);
  const handleCircuito = withLoading("circuito", atribuirCircuito);

  // ─── Sincronizar canvas quando electricalData muda ─────────────────────
  const atualizarNoCanvasRef = useRef(atualizarNoCanvas);
  atualizarNoCanvasRef.current = atualizarNoCanvas;
  const isFirstRender = useRef(true);
  useEffect(() => {
    // Skip on initial mount (electricalData being set when component selected)
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }
    if (atualizarNoCanvasRef.current && electricalData) {
      atualizarNoCanvasRef.current();
    }
  }, [electricalData]);

  // ─── Helpers para guardar dados extra da caixa de passagem ─────────────
  function getCaixaDados() {
    // Tenta parsear rotulo como JSON; se falhar, assume que é o nome antigo
    try {
      const parsed = JSON.parse(componente.rotulo || "{}");
      if (parsed && typeof parsed === "object" && "nome" in parsed) {
        return parsed;
      }
    } catch {}
    // Fallback: rotulo é o nome antigo (string simples)
    return {
      nome: componente.rotulo || "CX1",
      descricao: "PVC 4x4",
      altura: "280,00",
      tamanho: "100x100",
    };
  }

  const handleSalvarCaixa = withLoading("caixa", async (dados) => {
    try {
      const atualizado = await api.atualizarComponente(componente.id, {
        rotulo: JSON.stringify(dados),
      });
      onComponenteAtualizado(atualizado);
    } catch (err) {
      toast.error(`Erro ao guardar: ${err.message}`);
    }
  });

  if (electricalData?.type === "conduto") {
    return (
      <div className={`properties-panel ${aberto ? "open" : "closed"}`}>
        <div className="panel-section">
          <div className="panel-section-header">
            <h3>Conduto</h3>
            <span className="badge">1</span>
          </div>
          <div className="cards-list">
            <div className="component-card">
              <CondutoFields
                conexao={conexao}
                electricalData={electricalData}
                setElectricalData={setElectricalData}
                canvasInstance={canvasInstance}
                circuitos={circuitos}
                loading={loading}
                withLoading={withLoading}
                onConexaoAtualizada={onConexaoAtualizada}
              />
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ─── Multi-Seleção ────────────────────────────────────────────────────────
  if (isMultiSelection || selectedComponents.length > 1) {
    const list = selectedComponents.length > 0 ? selectedComponents : [];
    const count = list.length;
    const sameType = count > 0 && list.every((c) => c.tipo === list[0].tipo);
    const commonTipo = sameType ? list[0].tipo : null;

    // Calcular valores comuns
    const allCircuits = list.map((c) => c.circuit_id);
    const commonCircuitId = allCircuits.every((c) => c === allCircuits[0]) ? allCircuits[0] : "__VARIOUS__";

    const allPowers = list.map((c) => c.potencia_w);
    const commonPotencia = allPowers.every((p) => p === allPowers[0]) ? allPowers[0] : "";

    const allRotations = list.map((c) => c.rotacao);
    const commonRotacao = allRotations.every((r) => r === allRotations[0]) ? allRotations[0] : "";

    const allLabels = list.map((c) => c.rotulo || "");
    const commonRotulo = allLabels.every((l) => l === allLabels[0]) ? allLabels[0] : "";

    async function atualizarEmLote(dadosNovos) {
      const targetIds = selectedComponentIds.length > 0 ? selectedComponentIds : list.map((c) => c.id);
      if (!targetIds || targetIds.length === 0) return;

      try {
        const atualizados = await api.atualizarComponentesLote(targetIds, dadosNovos);
        for (const item of atualizados) {
          onComponenteAtualizado?.(item);
        }
        if (dadosNovos.circuit_id !== undefined) {
          atualizarNoCanvas?.({ circuito: { value: dadosNovos.circuit_id, visible: false } });
        }
        if (dadosNovos.potencia_w !== undefined) {
          atualizarNoCanvas?.({ potencia_va: { value: String(dadosNovos.potencia_w), visible: false } });
        }
        if (dadosNovos.rotulo !== undefined) {
          atualizarNoCanvas?.({ comando: { value: dadosNovos.rotulo, visible: true }, rotulo: dadosNovos.rotulo });
        }
        if (onRefreshData) await onRefreshData();
        toast.success(`Propriedades atualizadas em ${targetIds.length} componentes!`);
      } catch (err) {
        toast.error(`Erro ao atualizar em lote: ${err.message}`);
      }
    }

    async function apagarSelecaoLote() {
      const targetIds = selectedComponentIds.length > 0 ? selectedComponentIds : list.map((c) => c.id);
      if (!targetIds || targetIds.length === 0) return;

      if (!window.confirm(`Tem a certeza que deseja apagar os ${targetIds.length} componentes seleccionados?`)) return;

      try {
        await Promise.all(targetIds.map((id) => api.apagarComponente(id)));
        for (const id of targetIds) {
          onComponenteApagado?.(id);
        }
        if (onRefreshData) await onRefreshData();
        limparSelecao?.();
        toast.success(`${targetIds.length} componentes apagados com sucesso.`);
      } catch (err) {
        toast.error(`Erro ao apagar componentes: ${err.message}`);
      }
    }

    const tipoCounts = list.reduce((acc, c) => {
      acc[c.tipo] = (acc[c.tipo] || 0) + 1;
      return acc;
    }, {});

    return (
      <div className={`properties-panel ${aberto ? "open" : "closed"}`}>
        <div className="panel-section">
          <div className="panel-section-header">
            <h3>
              {sameType
                ? `${count}x ${LABELS_TIPO[commonTipo] || commonTipo}`
                : `${count} Componentes`}
            </h3>
            <span className="badge multi-badge">{count}</span>
          </div>

          <div className="multi-selection-info" style={{ marginBottom: "12px" }}>
            {sameType ? (
              <div className="multi-type-tag" style={{ fontSize: "11px", color: "var(--accent-primary-hover)", fontWeight: 500 }}>
                ⚡ Todos do mesmo tipo ({LABELS_TIPO[commonTipo] || commonTipo})
              </div>
            ) : (
              <div className="multi-type-summary" style={{ display: "flex", flexWrap: "wrap", gap: "4px" }}>
                {Object.entries(tipoCounts).map(([t, cnt]) => (
                  <span key={t} className="type-chip" style={{ fontSize: "10px", padding: "2px 6px", borderRadius: "8px", background: "var(--bg-elevated)", border: "1px solid var(--border-subtle)" }}>
                    {cnt}x {LABELS_TIPO[t] || t}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="cards-list">
            <div className="component-card multi-card">
              <span className="field-group-title">Propriedades Partilhadas ({count} seleccionados)</span>

              {/* Circuito */}
              <label>
                <span className="field-label">Circuito</span>
                <select
                  value={commonCircuitId === "__VARIOUS__" ? "__VARIOUS__" : (commonCircuitId || "")}
                  onChange={(e) => {
                    const val = e.target.value;
                    if (val === "__VARIOUS__") return;
                    atualizarEmLote({ circuit_id: val ? Number(val) : null });
                  }}
                >
                  {commonCircuitId === "__VARIOUS__" && (
                    <option value="__VARIOUS__" disabled>
                      — Vários Circuitos —
                    </option>
                  )}
                  <option value="">Nenhum (Sem circuito)</option>
                  {circuitos.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.nome}
                    </option>
                  ))}
                </select>
              </label>

              {/* Potência */}
              <label>
                <span className="field-label">Potência (W)</span>
                <input
                  type="number"
                  key={`pot-${commonPotencia}`}
                  defaultValue={commonPotencia}
                  placeholder="— Vários —"
                  onBlur={(e) => {
                    const val = e.target.value;
                    if (val !== "" && Number(val) !== commonPotencia) {
                      atualizarEmLote({ potencia_w: Number(val) });
                    }
                  }}
                />
              </label>

              {/* Rotação */}
              <label>
                <span className="field-label">Rotação (º)</span>
                <input
                  type="number"
                  key={`rot-${commonRotacao}`}
                  defaultValue={commonRotacao}
                  placeholder="— Vários —"
                  onBlur={(e) => {
                    const val = e.target.value;
                    if (val !== "" && Number(val) !== commonRotacao) {
                      atualizarEmLote({ rotacao: Number(val) });
                    }
                  }}
                />
              </label>

              {/* Rótulo / Comandos */}
              {sameType && commonTipo && (
                <label>
                  <span className="field-label">
                    {commonTipo.startsWith("interruptor") ? "Comando(s)" : "Rótulo"}
                  </span>
                  <input
                    type="text"
                    key={`lbl-${commonRotulo}`}
                    defaultValue={commonRotulo}
                    placeholder="— Vários —"
                    onBlur={(e) => {
                      const val = e.target.value.trim();
                      if (val !== "" && val !== commonRotulo) {
                        atualizarEmLote({ rotulo: val });
                      }
                    }}
                  />
                </label>
              )}

              {/* Botão de Apagar Em Lote */}
              <div className="multi-actions" style={{ marginTop: "16px" }}>
                <button
                  className="btn-delete-circuit"
                  style={{ width: "100%" }}
                  onClick={apagarSelecaoLote}
                  title="Apagar todos os componentes seleccionados"
                >
                  ✕ Apagar Seleção ({count})
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (!componente) {
    return (
      <div className={`properties-panel ${aberto ? "open" : "closed"}`}>
        <div className="panel-section">
          <div className="panel-section-header">
            <h3>Componente</h3>
            <span className="badge">0</span>
          </div>
          <p className="hint">Seleccione um componente no canvas.</p>
        </div>
      </div>
    );
  }

  return (
    <div className={`properties-panel ${aberto ? "open" : "closed"}`}>
      {/* ─── Componente Seleccionado ─── */}
      <div className="panel-section">
        <div className="panel-section-header">
          <h3>{LABELS_TIPO[componente.tipo] || componente.tipo}</h3>
          <span className="badge">1</span>
        </div>

        <div className="cards-list">
          <div className="component-card" key={componente.id}>
            <div className="component-card-title">
              <span className={`comp-dot comp-dot-${getCategory(componente.tipo)}`} />
              {(() => {
                // Para caixa de passagem, parsear JSON e mostrar apenas o nome
                if (componente.tipo.startsWith("caixa_passagem") && componente.rotulo) {
                  try {
                    const parsed = JSON.parse(componente.rotulo);
                    if (parsed?.nome) return parsed.nome;
                  } catch {}
                  return componente.rotulo;
                }
                // Para fita LED, parsear JSON e mostrar apenas a localização
                if (componente.tipo === "lampada_led_fita" && componente.rotulo) {
                  try {
                    const parsed = JSON.parse(componente.rotulo);
                    if (parsed?.localizacao) {
                      return `Fita de LED (${parsed.localizacao === "teto" ? "Teto" : "Parede"})`;
                    }
                  } catch {}
                }
                // Para quadros, parsear JSON e mostrar apenas o nome
                if (componente.tipo.startsWith("quadro") && componente.rotulo) {
                  try {
                    const parsed = JSON.parse(componente.rotulo);
                    if (parsed?.nome) return parsed.nome;
                  } catch {}
                  return componente.rotulo;
                }
                // Para outros tipos, mostrar rótulo normal
                return componente.rotulo && componente.rotulo !== componente.tipo 
                  ? componente.rotulo 
                  : (LABELS_TIPO[componente.tipo] || componente.tipo);
              })()}
            </div>
            {/* Interruptor: inputs individuais por comando (simples=1, duplo=2, triplo=3) */}
            {componente.tipo.startsWith("interruptor") ? (() => {
              const getNumComandos = (tipo) => {
                if (!tipo || tipo === "interruptor_simples" || tipo === "interruptor") return 1;
                if (tipo === "interruptor_duplo") return 2;
                if (tipo === "interruptor_triplo") return 3;
                return 1;
              };
              const numComandos = getNumComandos(componente.tipo);
              const rotuloAtual = componente.rotulo || "";
              const comandos = rotuloAtual
                .split(",")
                .map((s) => s.trim())
                .slice(0, numComandos);
              while (comandos.length < numComandos) {
                comandos.push(String.fromCharCode(97 + comandos.length));
              }
              const LABELS = ["1.º Comando", "2.º Comando", "3.º Comando"];
              return (
                <div className="comandos-group">
                  <span className="field-group-title">Comandos ({numComandos})</span>
                  {comandos.map((cmd, idx) => (
                    <label key={idx}>
                      <span className="field-label">{LABELS[idx] || `${idx+1}.º Comando`}</span>
                      <input
                        type="text"
                        maxLength={1}
                        defaultValue={cmd}
                        placeholder={String.fromCharCode(97 + idx).toUpperCase()}
                        onBlur={(e) => {
                          const novos = [...comandos];
                          novos[idx] = e.target.value.slice(0, 1) || String.fromCharCode(97 + idx);
                          handleRotulo(componente.id, novos.join(","));
                        }}
                        disabled={loading["rotulo"]}
                      />
                    </label>
                  ))}
                </div>
              );
            })() : componente.tipo === "lampada_led_fita" ? (() => {
              // Parse do rotulo JSON (pontos, localizacao)
              let fitaDados = { localizacao: "teto", pontos: [] };
              try {
                const parsed = JSON.parse(componente.rotulo || "{}");
                if (parsed && typeof parsed === "object") {
                  fitaDados = { ...fitaDados, ...parsed };
                }
              } catch {}
              // Calcular comprimento total somando segmentos
              const pontos = fitaDados.pontos || [];
              let comprimentoTotal = 0;
              for (let i = 1; i < pontos.length; i++) {
                const dx = pontos[i].x - pontos[i-1].x;
                const dy = pontos[i].y - pontos[i-1].y;
                comprimentoTotal += Math.hypot(dx, dy);
              }
              const localizacao = fitaDados.localizacao || "teto";
              const comando = fitaDados.comando || "a";
              return (
                <>
                  <label>
                    <span className="field-label">Localização</span>
                    <select
                      defaultValue={localizacao}
                      onChange={async (e) => {
                        const val = e.target.value;
                        const novosDados = { ...fitaDados, localizacao: val };
                        handleRotulo(componente.id, JSON.stringify(novosDados));
                      }}
                      disabled={loading["rotulo"]}
                    >
                      <option value="teto">Teto</option>
                      <option value="parede">Parede</option>
                    </select>
                  </label>
                  <label>
                    <span className="field-label">Comprimento</span>
                    <input
                      type="text"
                      value={`${comprimentoTotal.toFixed(2)} m`}
                      disabled
                      readOnly
                      className="field-readonly"
                    />
                  </label>
                  <label>
                    <span className="field-label">Comando</span>
                    <input
                      type="text"
                      maxLength={1}
                      defaultValue={comando}
                      placeholder="A"
                      onBlur={(e) => {
                        const val = e.target.value.slice(0, 1) || "a";
                        const novosDados = { ...fitaDados, comando: val };
                        handleRotulo(componente.id, JSON.stringify(novosDados));
                      }}
                      disabled={loading["rotulo"]}
                    />
                  </label>
                  <label>
                    <span className="field-label">Potência (W)</span>
                    <input
                      type="number"
                      defaultValue={componente.potencia_w}
                      onBlur={(e) => handlePotencia(componente.id, e.target.value)}
                      disabled={loading["potencia"]}
                    />
                  </label>
                  <label>
                    <span className="field-label">Circuito</span>
                    <select
                      defaultValue={componente.circuit_id || ""}
                      onChange={(e) => handleCircuito(componente.id, e.target.value)}
                      disabled={loading["circuito"]}
                    >
                      <option value="">Nenhum</option>
                      {circuitos.map((c) => (
                        <option key={c.id} value={c.id}>{c.nome}</option>
                      ))}
                    </select>
                  </label>
                </>
              );
            })() : componente.tipo.startsWith("lampada") ? (
              <>
                <label>
                  <span className="field-label">Interruptor(es)</span>
                  <input
                    type="text"
                    defaultValue={componente.rotulo || "a"}
                    placeholder="Ex: a, b"
                    onBlur={(e) => {
                      const val = e.target.value.trim() || "a";
                      handleRotulo(componente.id, val);
                    }}
                    disabled={loading["rotulo"]}
                  />
                </label>
                <label>
                  <span className="field-label">Potência (W)</span>
                  <input
                    type="number"
                    defaultValue={componente.potencia_w}
                    onBlur={(e) => handlePotencia(componente.id, e.target.value)}
                    disabled={loading["potencia"]}
                  />
                </label>
                <label>
                  <span className="field-label">Circuito</span>
                  <select
                    defaultValue={componente.circuit_id || ""}
                    onChange={(e) => handleCircuito(componente.id, e.target.value)}
                    disabled={loading["circuito"]}
                  >
                    <option value="">Nenhum</option>
                    {circuitos.map((c) => (
                      <option key={c.id} value={c.id}>{c.nome}</option>
                    ))}
                  </select>
                </label>
              </>
            ) : componente.tipo.startsWith("caixa_passagem") ? (
              <CaixaPassagemFields
                electricalData={electricalData}
                setElectricalData={setElectricalData}
                loading={loading}
                getCaixaDados={getCaixaDados}
                handleSalvarCaixa={handleSalvarCaixa}
              />
            ) : componente.tipo.startsWith("quadro") ? (
              <QuadroFields
                componente={componente}
                componentes={componentes}
                electricalData={electricalData}
                setElectricalData={setElectricalData}
                onComponenteAtualizado={onComponenteAtualizado}
                atualizarNoCanvas={atualizarNoCanvas}
              />
            ) : (
              <>
                <label>
                  <span className="field-label">Rótulo</span>
                  <input
                    type="text"
                    defaultValue={componente.rotulo || ""}
                    placeholder={LABELS_TIPO[componente.tipo] || componente.tipo}
                    onBlur={(e) => handleRotulo(componente.id, e.target.value)}
                    disabled={loading["rotulo"]}
                  />
                </label>
                <label>
                  <span className="field-label">Potência (W)</span>
                  <input
                    type="number"
                    defaultValue={componente.potencia_w}
                    onBlur={(e) => handlePotencia(componente.id, e.target.value)}
                    disabled={loading["potencia"]}
                  />
                </label>
                <label>
                  <span className="field-label">Circuito</span>
                  <select
                    defaultValue={componente.circuit_id || ""}
                    onChange={(e) => handleCircuito(componente.id, e.target.value)}
                    disabled={loading["circuito"]}
                  >
                    <option value="">Nenhum</option>
                    {circuitos.map((c) => (
                      <option key={c.id} value={c.id}>{c.nome}</option>
                    ))}
                  </select>
                </label>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
