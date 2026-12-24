import { describe, it, expect } from "vitest";
import { anelDaRoom, arestasDaRoom, prepararRooms, roomEm, lajeDaRoom } from "../components/Canvas/canvas3dRooms";

const room = (id, coords, tipo = "Polygon") => ({
  id,
  poligono_geojson: JSON.stringify({ type: tipo, coordinates: tipo === "Polygon" ? [coords] : coords }),
});

// Divisão em L: 0..4 × 0..2 mais 0..2 × 2..4 (o canto 2..4 × 2..4 fica de fora)
const L = [[0, 0], [4, 0], [4, 2], [2, 2], [2, 4], [0, 4], [0, 0]];

describe("divisões como polígonos no 3D", () => {
  it("lê o anel sem o ponto repetido e escolhe a maior parte de um MultiPolygon", () => {
    expect(anelDaRoom(room(1, L))).toHaveLength(6);
    const multi = room(2, [[[[0, 0], [1, 0], [1, 1], [0, 0]]], [[[0, 0], [5, 0], [5, 5], [0, 5], [0, 0]]]], "MultiPolygon");
    expect(anelDaRoom(multi)).toEqual([[0, 0], [5, 0], [5, 5], [0, 5]]);
    expect(anelDaRoom({ poligono_geojson: "não é json" })).toBeNull();
  });

  it("encontra a divisão pelo polígono e não pela caixa (o canto vazio do L não conta)", () => {
    const preparadas = prepararRooms([room(1, L), room(2, [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]])]);
    expect(roomEm(preparadas, 1, 3)?.id).toBe(1);
    expect(roomEm(preparadas, 3, 3)?.id).toBe(2);
    expect(roomEm(preparadas, 9, 9)).toBeNull();
  });

  it("dá uma aresta por lado (com z = -y) e uma laje com a área do polígono", () => {
    const arestas = arestasDaRoom(anelDaRoom(room(1, L)));
    expect(arestas).toHaveLength(6);
    expect(arestas[0]).toMatchObject({ x1: 0, z1: -0, x2: 4, z2: -0, len: 4 });
    const laje = lajeDaRoom(anelDaRoom(room(1, L)), 0.05);
    laje.computeBoundingBox();
    const { min, max } = laje.boundingBox;
    expect([min.x, max.x, min.y, max.y, min.z, max.z].map((v) => Math.round(v * 100) / 100)).toEqual([0, 4, 0, 0.05, -4, 0]);
  });
});
