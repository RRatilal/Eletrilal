import React from "react";

/* Ícones utilitários das barras do editor — traço fino consistente (1.7),
   herdando currentColor. Os símbolos elétricos vivem em ElectricalIcons. */

const BASE = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.7,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  width: 18,
  height: 18,
  "aria-hidden": true,
};

function Svg({ children, size = 18, ...props }) {
  return (
    <svg {...BASE} width={size} height={size} {...props}>
      {children}
    </svg>
  );
}

/* ─── Navegação / Marca ─────────────────────────────────────────── */
export function IconVoltar() {
  return (
    <Svg>
      <line x1="19" y1="12" x2="5" y2="12" />
      <polyline points="12 19 5 12 12 5" />
    </Svg>
  );
}

/* ─── Ficheiros / Importar ──────────────────────────────────────── */
export function IconCarregarDXF() {
  return (
    <Svg>
      <circle cx="12" cy="12" r="9.5" />
      <polyline points="15.5 12 12 8.5 8.5 12" />
      <line x1="12" y1="8.5" x2="12" y2="16" />
    </Svg>
  );
}

export function IconPlantaPDF() {
  return (
    <Svg>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="16" y1="13" x2="8" y2="13" />
      <line x1="16" y1="17" x2="8" y2="17" />
    </Svg>
  );
}

export function IconPdfParaDxf() {
  return (
    <Svg>
      <polyline points="17 2 21 6 17 10" />
      <path d="M3 11V9a4 4 0 0 1 4-4h14" />
      <polyline points="7 22 3 18 7 14" />
      <path d="M21 13v2a4 4 0 0 1-4 4H3" />
    </Svg>
  );
}

/* ─── Exportar ──────────────────────────────────────────────────── */
export function IconExportarPDF() {
  return (
    <Svg>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="12" y1="19" x2="12" y2="12" />
      <polyline points="8.5 15.5 12 19 15.5 15.5" />
    </Svg>
  );
}

export function IconExportarDXF() {
  return (
    <Svg>
      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
      <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
      <line x1="12" y1="12.01" x2="12" y2="21" />
    </Svg>
  );
}

export function IconExportarPNG() {
  return (
    <Svg>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <circle cx="8.5" cy="8.5" r="1.4" />
      <polyline points="21 15 16 10 5 21" />
    </Svg>
  );
}

/* ─── Vista ─────────────────────────────────────────────────────── */
export function IconVista3D() {
  return (
    <Svg>
      <path d="M12 2l8.5 4.5v11L12 22l-8.5-4.5v-11z" />
      <path d="M3.5 6.5L12 11l8.5-4.5" />
      <line x1="12" y1="11" x2="12" y2="21.5" />
    </Svg>
  );
}

export function IconGrelha() {
  return (
    <Svg>
      <rect x="3.5" y="3.5" width="17" height="17" rx="1" />
      <path d="M9.5 3.5v17M14.5 3.5v17M3.5 9.5h17M3.5 14.5h17" />
    </Svg>
  );
}

export function IconFiacao() {
  return (
    <Svg>
      <circle cx="5.5" cy="5.5" r="2.2" />
      <circle cx="18.5" cy="18.5" r="2.2" />
      <path d="M5.5 7.7v1.3a3.5 3.5 0 0 0 3.5 3.5h6a3.5 3.5 0 0 1 3.5 3.5v1.3" />
    </Svg>
  );
}

/* ─── Utilitários ───────────────────────────────────────────────── */
export function IconSol() {
  return (
    <Svg>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5v2M12 19.5v2M4.3 4.3l1.4 1.4M18.3 18.3l1.4 1.4M2.5 12h2M19.5 12h2M4.3 19.7l1.4-1.4M18.3 5.7l1.4-1.4" />
    </Svg>
  );
}

export function IconLua() {
  return (
    <Svg>
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
    </Svg>
  );
}

export function IconPainel() {
  return (
    <Svg>
      <line x1="4" y1="21" x2="4" y2="14" />
      <line x1="4" y1="10" x2="4" y2="3" />
      <line x1="12" y1="21" x2="12" y2="12" />
      <line x1="12" y1="8" x2="12" y2="3" />
      <line x1="20" y1="21" x2="20" y2="16" />
      <line x1="20" y1="12" x2="20" y2="3" />
      <line x1="1.5" y1="14" x2="6.5" y2="14" />
      <line x1="9.5" y1="8" x2="14.5" y2="8" />
      <line x1="17.5" y1="16" x2="22.5" y2="16" />
    </Svg>
  );
}

/* ─── Ficheiro / edição ─────────────────────────────────────────── */
export function IconGuardar() {
  return (
    <Svg>
      <path d="M5 4h11l3 3v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4z" />
      <rect x="8" y="4" width="7" height="5" rx="0.5" />
      <rect x="8" y="13.5" width="8" height="6.5" rx="0.5" />
    </Svg>
  );
}

export function IconDesfazer() {
  return (
    <Svg>
      <polyline points="9 14 4.5 9.5 9 5" />
      <path d="M4.5 9.5H15a4.5 4.5 0 0 1 0 9h-3" />
    </Svg>
  );
}

export function IconRefazer() {
  return (
    <Svg>
      <polyline points="15 14 19.5 9.5 15 5" />
      <path d="M19.5 9.5H9a4.5 4.5 0 0 0 0 9h3" />
    </Svg>
  );
}

export function IconApagar() {
  return (
    <Svg>
      <line x1="4" y1="6.5" x2="20" y2="6.5" />
      <path d="M9.5 6.5V4.5h5v2" />
      <path d="M6.5 6.5l.9 13a1 1 0 0 0 1 .9h7.2a1 1 0 0 0 1-.9l.9-13" />
      <line x1="10.2" y1="10.5" x2="10.5" y2="17" />
      <line x1="13.8" y1="10.5" x2="13.5" y2="17" />
    </Svg>
  );
}

export function IconOrcamento() {
  return (
    <Svg>
      <path d="M6 3.5h12v17l-2-1.3-2 1.3-2-1.3-2 1.3-2-1.3-2 1.3z" />
      <path d="M14.5 8.2a3 3 0 1 0 0 4.6" />
      <line x1="8.5" y1="9.6" x2="13" y2="9.6" />
      <line x1="8.5" y1="11.4" x2="13" y2="11.4" />
      <line x1="9" y1="16" x2="15" y2="16" />
    </Svg>
  );
}

/* ─── Planta / automático ───────────────────────────────────────── */
export function IconCota() {
  return (
    <Svg>
      <line x1="3.5" y1="15" x2="20.5" y2="15" />
      <line x1="3.5" y1="11" x2="3.5" y2="19" />
      <line x1="20.5" y1="11" x2="20.5" y2="19" />
      <line x1="2" y1="16.5" x2="5" y2="13.5" />
      <line x1="19" y1="16.5" x2="22" y2="13.5" />
      <line x1="9" y1="8" x2="15" y2="8" />
    </Svg>
  );
}

export function IconTexto() {
  return (
    <Svg>
      <polyline points="5 7 5 4.5 19 4.5 19 7" />
      <line x1="12" y1="4.5" x2="12" y2="19.5" />
      <line x1="9" y1="19.5" x2="15" y2="19.5" />
    </Svg>
  );
}

export function IconDivisoesDxf() {
  return (
    <Svg>
      <rect x="3.5" y="4" width="17" height="16" rx="1" />
      <line x1="11" y1="4" x2="11" y2="13" />
      <line x1="3.5" y1="13" x2="15" y2="13" />
      <line x1="15" y1="13" x2="15" y2="20" />
    </Svg>
  );
}

export function IconInterruptoresPortas() {
  return (
    <Svg>
      <line x1="3.5" y1="20" x2="20.5" y2="20" />
      <line x1="5" y1="20" x2="5" y2="8.5" />
      <path d="M5 8.5a11.5 11.5 0 0 1 11.5 11.5" />
      <circle cx="18" cy="9" r="2.2" />
      <line x1="18" y1="11.2" x2="18" y2="14.5" />
    </Svg>
  );
}

export function IconCircuitosPlanta() {
  return (
    <Svg>
      <circle cx="7" cy="16" r="2.5" />
      <path d="M11 9.5h6.5a2 2 0 0 1 2 2v0a2 2 0 0 1-2 2H11a2 2 0 0 1-2-2v0a2 2 0 0 1 2-2z" />
      <line x1="8.8" y1="14.2" x2="10.5" y2="12.8" />
      <line x1="4" y1="5" x2="11" y2="5" />
    </Svg>
  );
}

/* ─── Projeto elétrico automático ───────────────────────────────── */
export function IconQuadroCentro() {
  return (
    <Svg>
      <rect x="6.5" y="7" width="11" height="10" rx="1" />
      <polyline points="12.6 9 10.8 12 13.2 12 11.4 15" />
      <line x1="12" y1="2.5" x2="12" y2="5" />
      <line x1="12" y1="19" x2="12" y2="21.5" />
      <line x1="2.5" y1="12" x2="4.5" y2="12" />
      <line x1="19.5" y1="12" x2="21.5" y2="12" />
    </Svg>
  );
}

export function IconEletrodutos() {
  return (
    <Svg>
      <rect x="2.5" y="15.5" width="5" height="5" rx="0.8" />
      <circle cx="18.5" cy="5.5" r="2" />
      <circle cx="18.5" cy="18" r="2" />
      <path d="M7.5 18h9" />
      <path d="M5 15.5V8a2.5 2.5 0 0 1 2.5-2.5h9" />
    </Svg>
  );
}

export function IconColocarComponentes() {
  return (
    <Svg>
      <path d="M3.5 11 12 4l8.5 7" />
      <path d="M5.5 9.5V20h13V9.5" />
      <polyline points="12.8 10.5 10.3 14.8 13.7 14.8 11.2 19" />
    </Svg>
  );
}

export function IconDividirCircuitos() {
  return (
    <Svg>
      <line x1="12" y1="3" x2="12" y2="21" />
      <path d="M12 9H8a3 3 0 0 0-3 3v9" />
      <path d="M12 9h4a3 3 0 0 1 3 3v9" />
    </Svg>
  );
}

export function IconDimensionar() {
  return (
    <Svg>
      <path d="M3.5 17a8.5 8.5 0 1 1 17 0" />
      <line x1="12" y1="17" x2="16" y2="10.5" />
      <circle cx="12" cy="17" r="1.2" />
    </Svg>
  );
}

/* ─── Desenho (fila 2) ──────────────────────────────────────────── */
export function IconDivisao() {
  return (
    <Svg>
      <rect x="4" y="4" width="16" height="16" rx="1" />
    </Svg>
  );
}

export function IconModoCabo() {
  return (
    <Svg>
      <path d="M9.5 14.5a4.5 4.5 0 0 0 6.4.1l2.6-2.6a4.5 4.5 0 0 0-6.4-6.4L10.6 7" />
      <path d="M14.5 9.5a4.5 4.5 0 0 0-6.4-.1L5.5 12a4.5 4.5 0 0 0 6.4 6.4l1.6-1.6" />
    </Svg>
  );
}

export function IconFitaLed() {
  return (
    <Svg>
      <polyline points="13 2.5 3.5 14 10.5 14 8.5 21.5 18.5 9.5 11.5 9.5 13 2.5" />
    </Svg>
  );
}

export function IconSetaBaixo({ size = 12 }) {
  return (
    <Svg size={size}>
      <polyline points="6 9 12 15 18 9" />
    </Svg>
  );
}
