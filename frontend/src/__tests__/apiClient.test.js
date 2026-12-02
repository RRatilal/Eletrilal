import { describe, it, expect, vi, afterEach } from "vitest";
import { api, formatarErroApi } from "../api/client";

describe("formatarErroApi", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("formata lista de erros 422 do FastAPI sem devolver [object Object]", () => {
    const detalhe = {
      detail: [
        {
          type: "greater_than",
          loc: ["body", "dados", "scale_x"],
          msg: "Input should be greater than 0",
        },
      ],
    };
    const msg = formatarErroApi(detalhe, "Fallback");
    expect(msg).not.toContain("[object Object]");
    expect(msg).toContain("dados.scale_x");
    expect(msg).toContain("Input should be greater than 0");
  });

  it("propaga mensagem legível quando api.criarProjeto recebe 422", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 422,
        json: async () => ({
          detail: [{ loc: ["body", "nome"], msg: "Field required" }],
        }),
      })
    );

    await expect(api.criarProjeto("")).rejects.toThrow("nome: Field required");
  });
});
