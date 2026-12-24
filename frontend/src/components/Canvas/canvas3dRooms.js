import * as THREE from "three";

/**
 * Divisões na vista 3D como polígonos (as importadas do DXF não são retângulos).
 *
 * Coordenadas da planta (metros, y para cima); na cena 3D z = -y.
 */

/** Anel exterior da divisão como [[x, y], …] sem o ponto final repetido, ou null. */
export function anelDaRoom(room) {
  let geo;
  try {
    geo = typeof room?.poligono_geojson === "string" ? JSON.parse(room.poligono_geojson) : room?.poligono_geojson;
  } catch {
    return null;
  }
  let anel = null;
  if (geo?.type === "Polygon") {
    anel = geo.coordinates?.[0];
  } else if (geo?.type === "MultiPolygon") {
    // a maior parte da divisão
    let maior = 0;
    for (const poligono of geo.coordinates || []) {
      const a = Math.abs(areaDoAnel(poligono?.[0] || []));
      if (a > maior) {
        maior = a;
        anel = poligono[0];
      }
    }
  }
  if (!Array.isArray(anel) || anel.length < 3) return null;
  const pontos = anel.map((p) => [Number(p[0]), Number(p[1])]).filter((p) => Number.isFinite(p[0]) && Number.isFinite(p[1]));
  if (pontos.length > 1) {
    const [a, b] = [pontos[0], pontos[pontos.length - 1]];
    if (a[0] === b[0] && a[1] === b[1]) pontos.pop();
  }
  return pontos.length >= 3 ? pontos : null;
}

export function areaDoAnel(anel) {
  let soma = 0;
  for (let i = 0; i < anel.length; i++) {
    const [x1, y1] = anel[i];
    const [x2, y2] = anel[(i + 1) % anel.length];
    soma += x1 * y2 - x2 * y1;
  }
  return soma / 2;
}

/** Ponto dentro do polígono (regra par-ímpar). */
export function pontoNoPoligono(x, y, anel) {
  let dentro = false;
  for (let i = 0, j = anel.length - 1; i < anel.length; j = i++) {
    const [xi, yi] = anel[i];
    const [xj, yj] = anel[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) dentro = !dentro;
  }
  return dentro;
}

/** Divisões com o anel e a caixa envolvente já calculados: [{ room, anel, caixa, area }]. */
export function prepararRooms(rooms) {
  const lista = [];
  for (const room of rooms || []) {
    const anel = anelDaRoom(room);
    if (!anel) continue;
    const xs = anel.map((p) => p[0]);
    const ys = anel.map((p) => p[1]);
    lista.push({
      room,
      anel,
      area: Math.abs(areaDoAnel(anel)),
      caixa: { minX: Math.min(...xs), maxX: Math.max(...xs), minY: Math.min(...ys), maxY: Math.max(...ys) },
    });
  }
  return lista;
}

/** Divisão que contém o ponto (x, y) da planta; com sobreposição, a mais pequena. */
export function roomEm(preparadas, x, y) {
  let melhor = null;
  for (const p of preparadas) {
    const c = p.caixa;
    if (x < c.minX || x > c.maxX || y < c.minY || y > c.maxY) continue;
    if (!pontoNoPoligono(x, y, p.anel)) continue;
    if (!melhor || p.area < melhor.area) melhor = p;
  }
  return melhor ? melhor.room : null;
}

/**
 * Laje horizontal com a forma da divisão: de `y` a `y + espessura` na cena.
 * A forma é desenhada em (x, y) da planta e rodada para o plano XZ (z = -y).
 */
export function lajeDaRoom(anel, espessura) {
  const forma = new THREE.Shape(anel.map(([x, y]) => new THREE.Vector2(x, y)));
  const geom = new THREE.ExtrudeGeometry(forma, { depth: espessura, bevelEnabled: false });
  geom.rotateX(-Math.PI / 2);
  return geom;
}

/** Segmentos das arestas da divisão na cena: [{ x1, z1, x2, z2, len, angle }]. */
export function arestasDaRoom(anel) {
  const arestas = [];
  for (let i = 0; i < anel.length; i++) {
    const [x1, y1] = anel[i];
    const [x2, y2] = anel[(i + 1) % anel.length];
    const z1 = -y1;
    const z2 = -y2;
    const len = Math.hypot(x2 - x1, z2 - z1);
    if (len < 0.05) continue;
    arestas.push({ x1, z1, x2, z2, len, angle: Math.atan2(z2 - z1, x2 - x1) });
  }
  return arestas;
}
