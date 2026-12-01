import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, within } from "@testing-library/react";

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
  it("mostra apenas marca + nome do projeto como texto visível", () => {
    renderToolbar();
    const barra = document.querySelector(".toolbar-minimal");
    const visivel = barra.textContent.replace(/\s+/g, " ").trim();
    // Sem rótulos de texto nos botões: só wordmark, separador e nome do projeto.
    expect(visivel).toBe("Electrilal/Projeto Teste");
    expect(visivel).not.toMatch(/Exportar|Carregar|Grelha|3D|Modo/i);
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
});
