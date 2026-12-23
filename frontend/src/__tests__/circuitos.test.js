import { describe, it, expect } from "vitest";
import { legendaDeCircuitos, numerosDeCircuito, rotulosDeCircuito, corDoCircuito } from "../utils/circuitos";

describe("numeração dos circuitos na planta (igual ao PDF)", () => {
  it("mantém o número gravado e numera os outros a seguir ao maior, pela ordem", () => {
    const circuitos = [{ id: 10, numero: 3 }, { id: 11 }, { id: 12, numero: 1 }, { id: 13, numero: "" }];
    expect(numerosDeCircuito(circuitos)).toEqual({ 10: 3, 11: 4, 12: 1, 13: 5 });
  });

  it("rotula só componentes com circuito conhecido, com a cor do número", () => {
    const circuitos = [{ id: 1, numero: 2, nome: "[Auto] Iluminação" }];
    const componentes = [{ id: 7, circuit_id: 1 }, { id: 8, circuit_id: null }, { id: 9, circuit_id: 99 }];
    expect(rotulosDeCircuito(componentes, circuitos)).toEqual({ 7: { texto: "2", cor: corDoCircuito(2) } });
  });

  it("legenda ordenada por número, sem o prefixo [Auto], com a contagem de pontos", () => {
    const circuitos = [{ id: 1, numero: 2, nome: "[Auto] TUG Área Seca" }, { id: 2, numero: 1, nome: "Iluminação" }];
    const componentes = [{ id: 7, circuit_id: 1 }, { id: 8, circuit_id: 1 }, { id: 9, circuit_id: 2 }];
    expect(legendaDeCircuitos(componentes, circuitos).map((l) => [l.numero, l.nome, l.pontos])).toEqual([
      [1, "Iluminação", 1],
      [2, "TUG Área Seca", 2],
    ]);
  });
});
