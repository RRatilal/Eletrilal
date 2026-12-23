import { describe, it, expect } from "vitest";
import { linhasCsv } from "../components/Orcamento/OrcamentoModal";

describe("CSV do orçamento", () => {
  it("usa ponto e vírgula, vírgula decimal, marca estimados e soma o total", () => {
    const itens = [
      { chave: "ap:tomada_baixa", categoria: "Aparelhagem", descricao: "Tomada baixa", unidade: "un", quantidade: 4, estimado: false },
      { chave: "cabo:2.5", categoria: "Condutores", descricao: "Condutor H07V-U 2,5 mm²", unidade: "m", quantidade: 37.5, estimado: true },
    ];
    const linhas = linhasCsv(itens, { "ap:tomada_baixa": 3.2, "cabo:2.5": 0.45 });
    expect(linhas[0]).toBe('"Categoria";"Descrição";"Unidade";"Quantidade";"Preço unitário (€)";"Total (€)"');
    expect(linhas[1]).toBe('"Aparelhagem";"Tomada baixa";"un";4;3,2;12,8');
    expect(linhas[2]).toBe('"Condutores";"Condutor H07V-U 2,5 mm² (estimado)";"m";37,5;0,45;16,88');
    expect(linhas[3]).toBe(';"Total";;;;29,68');
  });
});
