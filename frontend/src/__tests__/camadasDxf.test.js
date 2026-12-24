import { describe, it, expect } from "vitest";
import {
  agruparCamadas, classificarCamada, contarEntidadesPorCamada, nomeBaseCamada, tipoDoGrupo,
} from "../utils/camadasDxf";

describe("camadas DXF para o 3D", () => {
  it("tira o sufixo de caneta do ArchiCAD", () => {
    expect(nomeBaseCamada("Paredes estruturais_Pen_No__87")).toBe("Paredes estruturais");
    expect(nomeBaseCamada("Structural - Bearing_Pen_No__8")).toBe("Structural - Bearing");
    expect(nomeBaseCamada("- Hidden_Pen_No__88")).toBe("Hidden");
    expect(nomeBaseCamada("A-WALL")).toBe("A-WALL");
  });

  it("classifica pelo nome, incluindo estrutura e camadas a ignorar", () => {
    expect(classificarCamada("Paredes estruturais_Pen_No__87")).toBe("parede");
    expect(classificarCamada("Structural - Bearing_Pen_No__8")).toBe("parede");
    expect(classificarCamada("A-WINDOW")).toBe("janela");
    expect(classificarCamada("Portas")).toBe("porta");
    expect(classificarCamada("RCP teto")).toBe("teto");
    expect(classificarCamada("Model Unit - Zone_Pen_No__142")).toBe("ignorar");
    expect(classificarCamada("- Hidden_Pen_No__21")).toBe("ignorar");
    expect(classificarCamada("Cotas")).toBe("ignorar");
    expect(classificarCamada("Interior - Furniture")).toBe("mobiliario");
  });

  it("agrupa só camadas com desenho e soma as entidades", () => {
    const geometria = {
      linhas: [{ layer: "Paredes_Pen_No__1" }, { layer: "Paredes_Pen_No__2" }, { layer: "Paredes_Pen_No__2" }],
      polilinhas: [{ layer: "Mobilia" }],
      circulos: [],
    };
    const contagem = contarEntidadesPorCamada(geometria);
    const grupos = agruparCamadas(["Paredes_Pen_No__1", "Paredes_Pen_No__2", "Mobilia", "Vazia"], contagem);
    expect(grupos).toEqual([
      { base: "Paredes", camadas: ["Paredes_Pen_No__1", "Paredes_Pen_No__2"], entidades: 3 },
      { base: "Mobilia", camadas: ["Mobilia"], entidades: 1 },
    ]);
    expect(tipoDoGrupo(grupos[0], { "Paredes_Pen_No__1": "parede", "Paredes_Pen_No__2": "parede" })).toBe("parede");
    expect(tipoDoGrupo(grupos[0], { "Paredes_Pen_No__1": "parede", "Paredes_Pen_No__2": "janela" })).toBeNull();
  });
});
