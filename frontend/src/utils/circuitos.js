/**
 * Numeração e cores dos circuitos para a planta (rótulos e legenda).
 *
 * ``numerosDeCircuito`` segue a mesma regra do backend (``pdf_utils.numeros_de_circuito``):
 * mantém o ``numero`` gravado e numera os restantes a seguir ao maior, pela
 * ordem da lista — assim a planta, a tabela e o unifilar do PDF coincidem.
 */

// 16 cores distintas (uma habitação raramente passa dos 16 circuitos por quadro)
export const CORES_CIRCUITO = [
  "#f59e0b", "#3b82f6", "#10b981", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6", "#f97316",
  "#84cc16", "#06b6d4", "#eab308", "#a855f7", "#22c55e", "#f43f5e", "#0ea5e9", "#d946ef",
];

export function numerosDeCircuito(circuitos = []) {
  const usados = circuitos
    .map((c) => parseInt(c?.numero, 10))
    .filter((n) => Number.isFinite(n));
  let proximo = (usados.length ? Math.max(...usados) : 0) + 1;
  const numeros = {};
  for (const c of circuitos) {
    const n = parseInt(c?.numero, 10);
    numeros[c.id] = Number.isFinite(n) ? n : proximo++;
  }
  return numeros;
}

export function corDoCircuito(numero) {
  const i = (Math.max(1, Number(numero) || 1) - 1) % CORES_CIRCUITO.length;
  return CORES_CIRCUITO[i];
}

/**
 * Rótulo de cada componente com circuito: { [componentId]: { texto, cor } }.
 * Só entram componentes cujo circuito existe na lista.
 */
export function rotulosDeCircuito(componentes = [], circuitos = []) {
  const numeros = numerosDeCircuito(circuitos);
  const rotulos = {};
  for (const comp of componentes) {
    const numero = numeros[comp.circuit_id];
    if (numero === undefined) continue;
    rotulos[comp.id] = { texto: String(numero), cor: corDoCircuito(numero) };
  }
  return rotulos;
}

/** Linhas da legenda, por número: [{ id, numero, nome, cor, pontos }]. */
export function legendaDeCircuitos(componentes = [], circuitos = []) {
  const numeros = numerosDeCircuito(circuitos);
  const pontos = {};
  for (const comp of componentes) {
    if (comp.circuit_id != null) pontos[comp.circuit_id] = (pontos[comp.circuit_id] || 0) + 1;
  }
  return circuitos
    .map((c) => ({
      id: c.id,
      numero: numeros[c.id],
      nome: String(c.nome || "").replace(/^\[Auto\]\s*/, ""),
      cor: corDoCircuito(numeros[c.id]),
      pontos: pontos[c.id] || 0,
    }))
    .sort((a, b) => a.numero - b.numero);
}
