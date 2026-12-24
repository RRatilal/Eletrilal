/**
 * Camadas do DXF para a vista 3D: tipo de cada camada, agrupamento e contagens.
 *
 * Os programas de arquitetura (ex.: ArchiCAD) exportam a mesma camada partida
 * por caneta ("Paredes estruturais_Pen_No__87", "…_Pen_No__161"). Para não
 * mostrar dezenas de linhas iguais, as camadas são agrupadas pelo nome base.
 */

export const TIPOS_CAMADA = [
  { valor: "parede", icone: "🧱", nome: "Parede" },
  { valor: "janela", icone: "🪟", nome: "Janela" },
  { valor: "porta", icone: "🚪", nome: "Porta / vão" },
  { valor: "teto", icone: "🏗️", nome: "Teto" },
  { valor: "mobiliario", icone: "🛋️", nome: "Mobiliário / outro (linhas no chão)" },
  { valor: "ignorar", icone: "🚫", nome: "Ignorar (não desenhar)" },
];

const SUFIXO_CANETA = /[\s_-]*pen[\s_]*no[\s_]*\d+\s*$/i;

/** Nome da camada sem o sufixo de caneta e sem separadores nas pontas. */
export function nomeBaseCamada(nome) {
  const base = String(nome ?? "").replace(SUFIXO_CANETA, "").replace(/^[\s_-]+|[\s_-]+$/g, "");
  return base || String(nome ?? "");
}

/** Tipo automático a partir do nome da camada. */
export function classificarCamada(nome) {
  // "_" e "-" contam como separadores (senão "Zone_Pen_No__142" não fecha a palavra)
  const n = String(nome ?? "").toLowerCase().replace(/[_-]+/g, " ").trim();
  if (/defpoints|\bzone\b|\bzonas?\b|\bcotas?\b|dimens|hidden|ocult/.test(n)) return "ignorar";
  if (/wall|parede|alvenaria|\balv\b|masonry|divis[oó]ria|structur|bearing|estrutur|pilar|coluna|\bmuro/.test(n)) return "parede";
  if (/wind|janel/.test(n) || n === "4" || n === "5") return /door|porta/.test(n) ? "porta" : "janela";
  if (/door|\bporta|v[aã]o\b|soleira/.test(n)) return "porta";
  if (/teto|tecto|forro|ceiling|\brcp\b|plafond/.test(n)) return "teto";
  return "mobiliario";
}

/** Nº de entidades (linhas, polilinhas, círculos) de cada camada na geometria. */
export function contarEntidadesPorCamada(geometria) {
  const contagem = {};
  for (const lista of [geometria?.linhas, geometria?.polilinhas, geometria?.circulos]) {
    for (const e of lista || []) {
      if (e?.layer == null) continue;
      contagem[e.layer] = (contagem[e.layer] || 0) + 1;
    }
  }
  return contagem;
}

/**
 * Grupos de camadas com desenho: [{ base, camadas: [nome], entidades }],
 * pelo número de entidades (os grupos que mais pesam na planta primeiro).
 */
export function agruparCamadas(nomes, contagem) {
  const grupos = new Map();
  for (const nome of nomes || []) {
    const entidades = contagem?.[nome] || 0;
    if (entidades === 0) continue;
    const base = nomeBaseCamada(nome);
    if (!grupos.has(base)) grupos.set(base, { base, camadas: [], entidades: 0 });
    const grupo = grupos.get(base);
    grupo.camadas.push(nome);
    grupo.entidades += entidades;
  }
  return [...grupos.values()].sort((a, b) => b.entidades - a.entidades || a.base.localeCompare(b.base));
}

/** Tipo comum das camadas do grupo, ou null se forem diferentes. */
export function tipoDoGrupo(grupo, configs) {
  const tipos = new Set(grupo.camadas.map((c) => configs[c] || "mobiliario"));
  return tipos.size === 1 ? [...tipos][0] : null;
}
