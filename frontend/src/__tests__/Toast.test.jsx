import { describe, it, expect, vi, afterEach } from "vitest";
import { render, act } from "@testing-library/react";
import { ToastProvider, useToast } from "../components/Toast/Toast";

describe("ToastProvider", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("mantém a mesma referência de toast ao mostrar e dispensar toasts", () => {
    vi.useFakeTimers();
    const referencias = [];

    function Consumidor() {
      const toast = useToast();
      referencias.push(toast);
      return null;
    }

    render(
      <ToastProvider>
        <Consumidor />
      </ToastProvider>
    );

    act(() => {
      referencias[0].info("Mensagem de teste");
    });
    act(() => {
      vi.advanceTimersByTime(4000);
    });

    // Efeitos com `toast` nas deps não podem re-executar a cada toast.
    expect(new Set(referencias).size).toBe(1);
  });
});
