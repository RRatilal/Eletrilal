/**
 * Cliente simples para a API do backend (FastAPI local).
 * A URL base é configurável via VITE_API_URL ou assume localhost:8000.
 */
const BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api";

export function formatarErroApi(detalhe, fallback) {
  const detail = detalhe?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const mensagens = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const campo = Array.isArray(item.loc)
            ? item.loc.filter((p) => p !== "body").join(".")
            : "";
          const msg = item.msg || JSON.stringify(item);
          return campo ? `${campo}: ${msg}` : msg;
        }
        return String(item);
      })
      .filter(Boolean);
    if (mensagens.length > 0) return mensagens.join("; ");
  }
  if (detail && typeof detail === "object") {
    return detail.message || JSON.stringify(detail);
  }
  return fallback;
}

async function request(path, options = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const detalhe = await res.json().catch(() => ({}));
    const erro = new Error(formatarErroApi(detalhe, `Erro ${res.status} em ${path}`));
    erro.status = res.status;
    erro.path = path;
    throw erro;
  }
  // Respostas de ficheiro (export) não são JSON
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return res.json();
  }
  return res;
}

export const api = {
  // Projects
  listarProjetos: () => request("/projects"),
  criarProjeto: (nome) =>
    request("/projects", { method: "POST", body: JSON.stringify({ nome }) }),
  obterProjeto: (id) => request(`/projects/${id}`),
  atualizarProjeto: (id, dados) =>
    request(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(dados) }),
  apagarProjeto: (id) => request(`/projects/${id}`, { method: "DELETE" }),

  // Geometry
  obterGeometria: (projectId) => request(`/projects/${projectId}/geometry`),

  // Upload DXF
  uploadDxf: async (projectId, file) => {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`${BASE_URL}/projects/${projectId}/upload-dxf`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const detalhe = await res.json().catch(() => ({}));
      throw new Error(formatarErroApi(detalhe, "Erro no upload do DXF."));
    }
    return res.json();
  },

  // Components
  listarComponentes: (projectId) => request(`/projects/${projectId}/components`),
  criarComponente: (projectId, componente) =>
    request(`/projects/${projectId}/components`, {
      method: "POST",
      body: JSON.stringify(componente),
    }),
  atualizarComponente: (componentId, dados) =>
    request(`/components/${componentId}`, {
      method: "PATCH",
      body: JSON.stringify(dados),
    }),
  atualizarComponentesLote: (ids, dados) =>
    request(`/components/batch-update`, {
      method: "POST",
      body: JSON.stringify({ ids, dados }),
    }),
  apagarComponente: (componentId) =>
    request(`/components/${componentId}`, { method: "DELETE" }),
  criarInterruptoresPortas: (projectId) =>
    request(`/projects/${projectId}/components/interruptores-portas`, { method: "POST" }),
  colocarQuadroAutomatico: (projectId) =>
    request(`/projects/${projectId}/components/quadro-automatico`, { method: "POST" }),
  tracarEletrodutosAutomaticos: (projectId) =>
    request(`/projects/${projectId}/connections/automaticas`, { method: "POST" }),
  gerarComponentesPorDivisao: (projectId) =>
    request(`/projects/${projectId}/components/gerar-por-divisao`, { method: "POST" }),

  // Circuits
  listarCircuitos: (projectId) => request(`/projects/${projectId}/circuits`),
  criarCircuito: (projectId, circuito) =>
    request(`/projects/${projectId}/circuits`, {
      method: "POST",
      body: JSON.stringify(circuito),
    }),
  dimensionarCircuito: (circuitId) =>
    request(`/circuits/${circuitId}/dimensionamento`, { method: "POST" }),
  dimensionarTodosCircuitos: (projectId) =>
    request(`/projects/${projectId}/dimensionamento-global`, { method: "POST" }),
  dividirCircuitosAutomatico: (projectId) =>
    request(`/projects/${projectId}/dividir-circuitos-automatico`, { method: "POST" }),
  atualizarCircuito: (circuitId, dados) =>
    request(`/circuits/${circuitId}`, {
      method: "PATCH",
      body: JSON.stringify(dados),
    }),
  apagarCircuito: (circuitId) =>
    request(`/circuits/${circuitId}`, { method: "DELETE" }),

  // Connections (cabos)
  listarConexoes: (projectId) => request(`/projects/${projectId}/connections`),
  criarConexao: (projectId, conexao) =>
    request(`/projects/${projectId}/connections`, {
      method: "POST",
      body: JSON.stringify(conexao),
    }),
  atualizarConexao: (connectionId, dados) =>
    request(`/connections/${connectionId}`, {
      method: "PATCH",
      body: JSON.stringify(dados),
    }),
  apagarConexao: (connectionId) =>
    request(`/connections/${connectionId}`, { method: "DELETE" }),

  // Rooms (divisões)
  listarRooms: (projectId) => request(`/projects/${projectId}/rooms`),
  criarRoom: (projectId, room) =>
    request(`/projects/${projectId}/rooms`, {
      method: "POST",
      body: JSON.stringify(room),
    }),
  importarDivisoesDxf: (projectId) =>
    request(`/projects/${projectId}/rooms/importar-dxf`, { method: "POST" }),
  atualizarRoom: (roomId, dados) =>
    request(`/rooms/${roomId}`, {
      method: "PATCH",
      body: JSON.stringify(dados),
    }),
  apagarRoom: (roomId) =>
    request(`/rooms/${roomId}`, { method: "DELETE" }),

  // Anotações (cotas e textos na planta)
  listarAnotacoes: (projectId) => request(`/projects/${projectId}/anotacoes`),
  criarAnotacao: (projectId, anotacao) =>
    request(`/projects/${projectId}/anotacoes`, { method: "POST", body: JSON.stringify(anotacao) }),
  atualizarAnotacao: (anotacaoId, dados) =>
    request(`/anotacoes/${anotacaoId}`, { method: "PATCH", body: JSON.stringify({ dados }) }),
  apagarAnotacao: (anotacaoId) => request(`/anotacoes/${anotacaoId}`, { method: "DELETE" }),

  // Batch deletes (single API call instead of N)
  apagarComponentesBatch: (ids) =>
    request("/components/batch-delete", {
      method: "POST",
      body: JSON.stringify({ ids }),
    }),
  apagarConexoesBatch: (ids) =>
    request("/connections/batch-delete", {
      method: "POST",
      body: JSON.stringify({ ids }),
    }),
  apagarRoomsBatch: (ids) =>
    request("/rooms/batch-delete", {
      method: "POST",
      body: JSON.stringify({ ids }),
    }),
  obterFiacaoEletrodutos: (projectId) =>
    request(`/projects/${projectId}/eletrodutos/fiacao`),

  // Orçamento (lista de materiais)
  obterOrcamento: (projectId) => request(`/projects/${projectId}/orcamento`),

  // Export
  exportarDxfUrl: (projectId) => `${BASE_URL}/projects/${projectId}/export/dxf`,
  exportarPdf: async (projectId, config) => {
    const res = await fetch(`${BASE_URL}/projects/${projectId}/export/pdf`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    });
    if (!res.ok) {
      const detalhe = await res.json().catch(() => ({}));
      throw new Error(formatarErroApi(detalhe, "Erro ao gerar o PDF."));
    }
    return res.blob();
  },

  // Importar Planta PDF
  importarPlantaPDF: async (projectId, file) => {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`${BASE_URL}/projects/${projectId}/import-pdf-plant`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const detalhe = await res.json().catch(() => ({}));
      throw new Error(formatarErroApi(detalhe, "Erro ao analisar o PDF."));
    }
    return res.json();
  },

  // PDF → DXF
  previewPdfParaDxf: async (projectId, file) => {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`${BASE_URL}/projects/${projectId}/pdf-to-dxf/preview`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const detalhe = await res.json().catch(() => ({}));
      throw new Error(formatarErroApi(detalhe, "Erro ao analisar o PDF."));
    }
    return res.json();
  },

  converterPdfParaDxf: async (projectId, file, paginas, escala) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("paginas", paginas.join(","));
    if (escala) formData.append("escala", escala);
    const res = await fetch(`${BASE_URL}/projects/${projectId}/pdf-to-dxf/convert`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const detalhe = await res.json().catch(() => ({}));
      throw new Error(formatarErroApi(detalhe, "Erro ao converter PDF para DXF."));
    }
    return res;
  },
};
