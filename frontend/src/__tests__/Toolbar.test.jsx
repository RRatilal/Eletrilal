import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

vi.mock("../api/client", () => ({
  api: {
    uploadDxf: vi.fn(),
    exportarDxfUrl: vi.fn(() => "/api/export/dxf"),
  },
}));

import Toolbar from "../components/Toolbar/Toolbar";
import ComponentToolbar from "../components/Toolbar/ComponentToolbar";
import { ThemeProvider } from "../hooks/ThemeContext";
import { ToastProvider } from "../components/Toast/Toast";

function renderToolbar(props = {}) {
  return render(
    <ThemeProvider>
      <ToastProvider>
        <Toolbar
          projeto={{ id: 2, nome: "Projeto Teste" }}
          onVoltar={vi.fn()}
          onUploadDxf={vi.fn()}
          onImportarPlantaPDF={vi.fn()}
          onPdfToDxf={vi.fn()}
          painelDireitoAberto={false}
          onTogglePainelDireito={vi.fn()}
          autosaveEstado="guardado"
          modo3D={false}
          onToggleModo3D={vi.fn()}
          gridVisivel
          onToggleGrid={vi.fn()}
          fiacaoVisivel={false}
          onToggleFiacao={vi.fn()}
          onExportarPNG={vi.fn()}
          onExportarPDF={vi.fn()}
          {...props}
        />
      </ToastProvider>
    </ThemeProvider>
  );
}

describe("Toolbar (fila superior — só ícones)", () => {
  it("mostra apenas a marca como texto e o nome do projeto num campo editável", () => {
    renderToolbar();
    const barra = document.querySelector(".toolbar-minimal");
    const visivel = barra.textContent.replace(/\s+/g, " ").trim();
    // Sem rótulos de texto nos botões: só wordmark e separador; o nome está no campo.
    expect(visivel).toBe("Electrilal/");
    expect(screen.getByLabelText("Nome do projeto").value).toBe("Projeto Teste");
  });

  it("muda o nome do projeto com Enter e cancela com Esc", async () => {
    const onRenomearProjeto = vi.fn(async () => true);
    renderToolbar({ onRenomearProjeto });
    const campo = screen.getByLabelText("Nome do projeto");

    fireEvent.change(campo, { target: { value: "  Moradia T4  " } });
    fireEvent.keyDown(campo, { key: "Enter" });
    fireEvent.blur(campo);
    await vi.waitFor(() => expect(onRenomearProjeto).toHaveBeenCalledWith("Moradia T4"));

    onRenomearProjeto.mockClear();
    fireEvent.change(campo, { target: { value: "Outro nome" } });
    fireEvent.keyDown(campo, { key: "Escape" });
    fireEvent.blur(campo);
    expect(onRenomearProjeto).not.toHaveBeenCalled();
    expect(campo.value).toBe("Projeto Teste");
  });

  it("propaga guardar, desfazer, refazer e apagar", () => {
    const acoes = {
      onGuardar: vi.fn(), onDesfazer: vi.fn(), onRefazer: vi.fn(), onApagarSelecao: vi.fn(),
    };
    renderToolbar(acoes);
    fireEvent.click(screen.getByLabelText("Guardar (Ctrl+S)"));
    fireEvent.click(screen.getByLabelText("Desfazer (Ctrl+Z)"));
    fireEvent.click(screen.getByLabelText("Refazer (Ctrl+Shift+Z)"));
    fireEvent.click(screen.getByLabelText("Apagar seleção (Delete)"));
    for (const fn of Object.values(acoes)) expect(fn).toHaveBeenCalledTimes(1);
  });

  it("todos os botões são apenas ícones com data-tip e aria-label", () => {
    renderToolbar();
    const botoes = Array.from(document.querySelectorAll(".toolbar-minimal .tbtn"));
    expect(botoes.length).toBeGreaterThanOrEqual(10);
    for (const btn of botoes) {
      expect(btn.getAttribute("data-tip"), "data-tip em falta").toBeTruthy();
      expect(btn.getAttribute("aria-label"), "aria-label em falta").toBeTruthy();
      // O rótulo de texto nunca é visível dentro do botão
      expect(btn.textContent.trim()).toBe("");
    }
  });

  it("alterna o indicador de autosave conforme o estado", () => {
    renderToolbar({ autosaveEstado: "a-guardar" });
    expect(document.querySelector(".autosave-dot.a-guardar")).toBeTruthy();
  });

  it("propaga cliques das ações principais", () => {
    const onToggleModo3D = vi.fn();
    const onExportarPDF = vi.fn();
    const onToggleGrid = vi.fn();
    renderToolbar({ onToggleModo3D, onExportarPDF, onToggleGrid });

    fireEvent.click(screen.getByLabelText("Ver em 3D"));
    expect(onToggleModo3D).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByLabelText("Exportar PDF"));
    expect(onExportarPDF).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByLabelText("Ocultar grelha"));
    expect(onToggleGrid).toHaveBeenCalledTimes(1);
  });
});

describe("ComponentToolbar (fila de desenho — só ícones)", () => {
  function renderComponentBar(props = {}) {
    return render(
      <ComponentToolbar
        onCriarRoom={vi.fn()}
        modoCabo={false}
        onToggleModoCabo={vi.fn()}
        modoFitaLed={false}
        onToggleModoFitaLed={vi.fn()}
        {...props}
      />
    );
  }

  it("barra sem texto visível, apenas ícones com data-tip", () => {
    renderComponentBar();
    const barra = document.querySelector(".component-toolbar");
    // O único texto são os selos "A" das ações automáticas (decorativos, aria-hidden).
    const selos = Array.from(barra.querySelectorAll(".selo-auto"));
    expect(selos.every((selo) => selo.getAttribute("aria-hidden") === "true")).toBe(true);
    selos.forEach((selo) => selo.remove());
    expect(barra.textContent.trim()).toBe("");
    const botoes = Array.from(document.querySelectorAll(".component-toolbar .tbtn"));
    expect(botoes.length).toBeGreaterThanOrEqual(9);
    for (const btn of botoes) {
      expect(btn.getAttribute("data-tip")).toBeTruthy();
    }
  });

  it("abre o dropdown de Lâmpadas com itens arrastáveis", () => {
    renderComponentBar();
    fireEvent.click(screen.getByLabelText("Lâmpadas"));
    expect(screen.getByText("Arraste os símbolos para a planta:")).toBeTruthy();
    expect(screen.getByText("Ponto de Luz (Teto)")).toBeTruthy();
    const itens = document.querySelectorAll(".dropdown-component-item");
    expect(itens.length).toBe(7);
  });

  it("propaga os toggles de cabo e fita LED", () => {
    const onToggleModoCabo = vi.fn();
    const onToggleModoFitaLed = vi.fn();
    renderComponentBar({ onToggleModoCabo, onToggleModoFitaLed });

    fireEvent.click(screen.getByLabelText("Desenhar cabo entre componentes"));
    expect(onToggleModoCabo).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByLabelText("Desenhar fita de LED (polyline)"));
    expect(onToggleModoFitaLed).toHaveBeenCalledTimes(1);
  });

  it("ações automáticas pela ordem do fluxo, com selo A", () => {
    const acoesAutomaticas = {
      emCurso: null,
      importarDivisoes: vi.fn(), colocarComponentes: vi.fn(), interruptoresNasPortas: vi.fn(),
      quadroAutomatico: vi.fn(), dividirCircuitos: vi.fn(), dimensionarTodos: vi.fn(),
      eletrodutosAutomaticos: vi.fn(),
    };
    renderComponentBar({ acoesAutomaticas });
    const autos = Array.from(document.querySelectorAll(".component-toolbar .ctb-auto"));
    expect(autos.map((b) => b.getAttribute("aria-label"))).toEqual([
      "Importar divisões do DXF",
      "Colocar componentes nas divisões",
      "Interruptores junto às portas (DXF)",
      "Quadro geral no centro de cargas",
      "Dividir circuitos automaticamente",
      "Dimensionar todos os circuitos",
      "Eletrodutos até ao quadro",
    ]);
    autos.forEach((b) => fireEvent.click(b));
    for (const chave of ["importarDivisoes", "colocarComponentes", "interruptoresNasPortas", "quadroAutomatico", "dividirCircuitos", "dimensionarTodos", "eletrodutosAutomaticos"]) {
      expect(acoesAutomaticas[chave]).toHaveBeenCalledTimes(1);
    }
  });

  it("enquanto uma ação automática corre, as outras ficam bloqueadas", () => {
    renderComponentBar({
      acoesAutomaticas: {
        emCurso: "circuitos",
        importarDivisoes: vi.fn(), colocarComponentes: vi.fn(), interruptoresNasPortas: vi.fn(),
        dividirCircuitos: vi.fn(), dimensionarTodos: vi.fn(),
      },
    });
    const autos = Array.from(document.querySelectorAll(".component-toolbar .ctb-auto"));
    const aCorrer = autos.find((b) => b.getAttribute("aria-busy") === "true");
    expect(aCorrer.getAttribute("aria-label")).toBe("Dividir circuitos automaticamente");
    expect(aCorrer.disabled).toBe(false);
    expect(aCorrer.getAttribute("data-tip")).toBe("A dividir circuitos...");
    expect(autos.filter((b) => b !== aCorrer).every((b) => b.disabled)).toBe(true);
  });
});
