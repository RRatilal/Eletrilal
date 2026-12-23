import { useEffect, useState } from "react";
import { api } from "../api/client";

/**
 * Ações automáticas do projeto elétrico (selo "A" na barra de ferramentas),
 * pela ordem do fluxo: importar divisões do DXF, colocar componentes nas
 * divisões, interruptores junto às portas, quadro no centro de cargas,
 * dividir circuitos, dimensionar e eletrodutos até ao quadro.
 *
 * O resultado do dimensionamento global fica aqui, para o painel de circuitos
 * o mostrar. Callbacks: ``onRefreshData`` recarrega componentes + circuitos,
 * ``onDivisoesCriadas(rooms)``, ``onComponentesCriados(componentes)`` e
 * ``onConexoesCriadas(conexoes)`` juntam ao estado o que o servidor criou,
 * ``aoMostrarCircuitos`` abre o painel.
 */
export function useAcoesAutomaticas({
  projectId, toast, onRefreshData, onDivisoesCriadas, onComponentesCriados, onConexoesCriadas,
  aoMostrarCircuitos,
}) {
  // null | "divisoes" | "componentes" | "portas" | "quadro" | "circuitos" | "dimensionar" | "eletrodutos"
  const [emCurso, setEmCurso] = useState(null);
  const [resultadoGlobal, setResultadoGlobal] = useState(null);

  useEffect(() => {
    setEmCurso(null);
    setResultadoGlobal(null);
  }, [projectId]);

  async function executar(acao, funcao) {
    if (!projectId || emCurso) return;
    setEmCurso(acao);
    try {
      await funcao();
    } finally {
      setEmCurso(null);
    }
  }

  const importarDivisoes = () => executar("divisoes", async () => {
    try {
      const { criadas, detetadas, ignoradas } = await api.importarDivisoesDxf(projectId);
      if (criadas.length) onDivisoesCriadas?.(criadas);
      if (detetadas === 0) {
        toast.info("O DXF não tem contornos de divisões com nome.");
        return;
      }
      const extra = ignoradas ? ` (${ignoradas} já existiam)` : "";
      toast.success(`${criadas.length} divisões importadas do DXF${extra}`);
    } catch (err) {
      toast.error(`Erro ao importar divisões: ${err.message}`);
    }
  });

  const interruptoresNasPortas = () => executar("portas", async () => {
    try {
      const { criados, portas, ja_existiam, sem_divisao } = await api.criarInterruptoresPortas(projectId);
      if (criados.length) onComponentesCriados?.(criados);
      if (portas === 0) {
        toast.info("O DXF não tem portas de batente reconhecíveis.");
        return;
      }
      const notas = [];
      if (ja_existiam) notas.push(`${ja_existiam} já tinham interruptor`);
      if (sem_divisao) notas.push(`${sem_divisao} sem divisão interior`);
      const extra = notas.length ? ` (${notas.join(", ")})` : "";
      const mensagem = `${criados.length} interruptores colocados junto às portas${extra}`;
      if (criados.length) toast.success(mensagem);
      else toast.info(mensagem);
    } catch (err) {
      toast.error(`Erro ao colocar interruptores: ${err.message}`);
    }
  });

  const colocarComponentes = () => executar("componentes", async () => {
    try {
      const { criados, resumo, ignoradas } = await api.gerarComponentesPorDivisao(projectId);
      const extra = ignoradas.length ? ` (${ignoradas.length} divisões já tinham componentes)` : "";
      if (criados.length === 0) {
        toast.info(`Nenhum componente colocado${extra}.`);
        return;
      }
      toast.success(`${criados.length} componentes colocados em ${resumo.length} divisões${extra}`);
      toast.warning("Reveja as tomadas das casas de banho: não podem ficar nos volumes 0 e 1.");
      await onRefreshData?.();
    } catch (err) {
      toast.error(`Erro ao colocar componentes: ${err.message}`);
    }
  });

  const quadroAutomatico = () => executar("quadro", async () => {
    try {
      const r = await api.colocarQuadroAutomatico(projectId);
      if (!r.criado) {
        toast.info(r.mensagem || "O projeto já tem quadro geral.");
        return;
      }
      const fase = r.tipo_fase === "trifasico" ? "trifásico" : "monofásico";
      const extra = r.circuitos_associados ? ` e ${r.circuitos_associados} circuitos associados` : "";
      toast.success(`Quadro geral colocado em ${r.divisao} (${fase})${extra}. Mova-o para um sítio acessível se for preciso.`);
      await onRefreshData?.();
    } catch (err) {
      toast.error(`Erro ao colocar o quadro: ${err.message}`);
    }
  });

  const eletrodutosAutomaticos = () => executar("eletrodutos", async () => {
    try {
      const { criadas, comprimento_m } = await api.tracarEletrodutosAutomaticos(projectId);
      if (criadas.length === 0) {
        toast.info("Todos os pontos já estão ligados ao quadro por eletrodutos.");
        return;
      }
      onConexoesCriadas?.(criadas);
      toast.success(`${criadas.length} eletrodutos traçados (${comprimento_m} m). Dimensione de novo para usar os comprimentos reais.`);
    } catch (err) {
      toast.error(`Erro ao traçar eletrodutos: ${err.message}`);
    }
  });

  const dividirCircuitos = () => executar("circuitos", async () => {
    try {
      const resultado = await api.dividirCircuitosAutomatico(projectId);
      if (resultado.total_circuitos_criados === 0) {
        toast.info(resultado.mensagem || "Nenhum componente por atribuir.");
        return;
      }
      toast.success(`${resultado.total_circuitos_criados} circuitos criados automaticamente`);
      if (resultado.aviso_potencia) toast.warning(resultado.aviso_potencia);
      if (resultado.aviso_quadro) toast.warning(resultado.aviso_quadro);
      // Os circuit_id dos componentes mudaram: recarregar componentes + circuitos
      await onRefreshData?.();
      aoMostrarCircuitos?.();
    } catch (err) {
      toast.error(`Erro na divisão automática: ${err.message}`);
    }
  });

  const dimensionarTodos = () => executar("dimensionar", async () => {
    setResultadoGlobal(null);
    try {
      const resultado = await api.dimensionarTodosCircuitos(projectId);
      setResultadoGlobal(resultado);
      toast.success("Dimensionamento global concluído");
      aoMostrarCircuitos?.();
    } catch (err) {
      toast.error(`Erro no dimensionamento global: ${err.message}`);
    }
  });

  return {
    emCurso, resultadoGlobal,
    importarDivisoes, colocarComponentes, interruptoresNasPortas, quadroAutomatico,
    dividirCircuitos, dimensionarTodos, eletrodutosAutomaticos,
  };
}
