"""
Advanced electrical sizing calculations based on RTIEBT / IEC 60364 / NBR 5410.
"""
import math
from dataclasses import dataclass
from typing import List, Literal


# ─── Constants ──────────────────────────────────────────────────────────────

# Copper conductivity at 70°C service temperature (PVC insulation) in m/(Ω·mm²)
COPPER_CONDUCTIVITY = 48.0

# Tabelas Iz (Método de Referência B1 — RTIEBT, condutores isolados em tubo embebido)
# Cobre, isolamento PVC (70°C), temperatura ambiente 30°C.
# Formato: (section_mm2, capacity_A)
# Quadro 52-C1 (RTIEBT): 2 condutores carregados (monofásico / bifásico)
TABLE_IZ_B1_2COND = [
    (1.5, 17.5),
    (2.5, 24.0),
    (4.0, 32.0),
    (6.0, 41.0),
    (10.0, 57.0),
    (16.0, 76.0),
    (25.0, 101.0),
    (35.0, 125.0),
    (50.0, 151.0),
    (70.0, 192.0),
    (95.0, 232.0),
]

# Quadro 52-C3 (RTIEBT): 3 condutores carregados (trifásico)
TABLE_IZ_B1_3COND = [
    (1.5, 15.5),
    (2.5, 21.0),
    (4.0, 28.0),
    (6.0, 36.0),
    (10.0, 50.0),
    (16.0, 68.0),
    (25.0, 89.0),
    (35.0, 110.0),
    (50.0, 134.0),
    (70.0, 171.0),
    (95.0, 207.0),
]

# Alias mantido por compatibilidade com importações existentes (caso mais conservador)
TABLE_IZ_IEC = TABLE_IZ_B1_3COND

# IEC 60898 standard breaker ratings (A)
BREAKERS_IEC_60898 = [10, 16, 20, 25, 32, 40, 50, 63]

# Minimum normative sections (IEC 60364-5-52)
MIN_SECTION = {
    "lighting": 1.5,
    "sockets": 2.5,
    "specific": 2.5,  # NBR 5410 requires 2.5 mm² for general power circuits
}

# Disjuntor mínimo recomendado por categoria de circuito, independentemente
# da corrente real calculada — regra prática (tabela de referência do
# utilizador). Não se aplica a "specific" (TUE): cargas dedicadas variam
# demasiado em potência para um piso único fazer sentido.
BREAKER_MIN_BY_TYPE = {
    "lighting": 10.0,
    "sockets": 16.0,
}

# Fator de segurança recomendado pelo RTIEBT, aplicado à corrente de
# projeto (Ib) antes de escolher o disjuntor.
SAFETY_FACTOR_RTIEBT = 1.25


# ─── Supported types ────────────────────────────────────────────────────────

CircuitType = Literal["lighting", "sockets", "specific"]


@dataclass
class CircuitResult:
    """IEC 60364 circuit sizing result."""
    nominalCurrent_A: float
    breaker_A: float
    cableSection_mm2: float
    voltageDrop_percentage: float
    warnings: List[str]


# ─── Helper functions ───────────────────────────────────────────────────────

def get_grouping_factor(grouped_circuits: int) -> float:
    """Return the grouping correction factor (FCA) per RTIEBT Quadro 52-E1 / NBR 5410."""
    if grouped_circuits is None or grouped_circuits <= 0:
        return 1.00
    table = {
        1: 1.00,
        2: 0.80,
        3: 0.70,
        4: 0.65,
        5: 0.60,
        6: 0.57,
        7: 0.54,
        8: 0.52,
        9: 0.50,
    }
    if grouped_circuits in table:
        return table[grouped_circuits]
    return 0.40  # >9 grouped circuits


def get_temperature_factor(temperature_C: float) -> float:
    """Return the temperature correction factor (FCT) for PVC (ref: 30°C)."""
    if temperature_C is None:
        temperature_C = 30.0
    if temperature_C <= 30:
        return 1.00
    elif temperature_C <= 35:
        return 0.94
    elif temperature_C <= 40:
        return 0.87
    elif temperature_C <= 45:
        return 0.79
    elif temperature_C <= 50:
        return 0.71
    return 0.50  # extreme temperature


def choose_breaker_iec(current_A: float) -> float:
    """Choose the nearest IEC 60898 breaker >= Ib."""
    for rating in BREAKERS_IEC_60898:
        if rating >= current_A:
            return float(rating)
    return float(BREAKERS_IEC_60898[-1])


def calculate_voltage_drop_pct(
    current_A: float,
    length_m: float,
    section_mm2: float,
    voltage_V: float,
    cos_phi: float = 0.95,
    phases: int = 1,
) -> float:
    """
    Calculate voltage drop percentage:
        1P / 2P: deltaV% = (2 * L * I * cosPhi) / (gamma * S * V) * 100
        3P:      deltaV% = (sqrt(3) * L * I * cosPhi) / (gamma * S * V_L) * 100
    """
    if phases not in (1, 2, 3):
        raise ValueError("phases must be 1, 2, or 3.")
    if length_m <= 0 or section_mm2 <= 0 or voltage_V <= 0:
        return 0.0
    factor = math.sqrt(3.0) if phases == 3 else 2.0
    drop_V = (factor * length_m * current_A * cos_phi) / (COPPER_CONDUCTIVITY * section_mm2)
    return (drop_V / voltage_V) * 100.0


# ─── Main circuit sizing function (RTIEBT / IEC 60364) ──────────────────────

def calculateCircuit(
    power_W: float,
    voltage_V: float,
    circuitType: CircuitType,
    length_m: float = 10.0,
    temperature_C: float = 30.0,
    grouping_factor: int = 1,
    cos_phi: float = 0.95,
    queda_tensao_max_pct: float = None,
    phases: int = 1,
    dedicated: bool = False,
) -> CircuitResult:
    """
    Size an electrical circuit per RTIEBT / IEC 60364 / NBR 5410.

    Steps:
        A. Ib = P / (V·cosφ) for 1/2 phases, or P / (√3·V·cosφ) for 3 phases
        B. Minimum normative section by circuit type
        C. Choose commercial breaker >= Ib * SAFETY_FACTOR_RTIEBT (In)
        D. Cable capacity Iz (Method B1 RTIEBT: 2 or 3 loaded conductors)
        E. Effective Iz = Iz × FCA × FCT > In
        F. Voltage drop ≤ max_queda_pct or 3% (lighting) / 5% (other)

    ``dedicated`` marca um circuito de tomada dedicada (TUE): mantém os
    mínimos de tomadas, mas não recebe o aviso do limite de uso geral.
    Os avisos devolvidos estão em português (texto apresentado na UI).
    """
    if phases not in (1, 2, 3):
        raise ValueError("phases must be 1, 2, or 3.")

    warnings: List[str] = []

    # ─── Step A: Design current (Ib) ───────────────────────────────────────
    # voltage_V is the nominal system voltage (e.g. 220 V for 1P, 380 V for 2P/3P).
    if power_W <= 0 or voltage_V <= 0:
        return CircuitResult(
            nominalCurrent_A=0.0,
            breaker_A=10.0,
            cableSection_mm2=MIN_SECTION.get(circuitType, 1.5),
            voltageDrop_percentage=0.0,
            warnings=["Potência ou tensão inválida. Verifique os parâmetros do circuito."],
        )

    if cos_phi <= 0:
        raise ValueError("cos_phi must be greater than zero.")

    divisor_fases = math.sqrt(3.0) if phases == 3 else 1.0
    Ib = power_W / (divisor_fases * voltage_V * cos_phi)

    # ─── Step B: Minimum normative section ─────────────────────────────────
    min_section = MIN_SECTION.get(circuitType, 1.5)

    # ─── Step C: Breaker (In) ──────────────────────────────────────────────
    In = choose_breaker_iec(Ib * SAFETY_FACTOR_RTIEBT)

    # Piso mínimo por categoria (Iluminação 10A / TUG 16A) — regra prática,
    # não normativa, mas exigida pelo utilizador como referência de projeto.
    piso_minimo = BREAKER_MIN_BY_TYPE.get(circuitType)
    if piso_minimo is not None and In < piso_minimo:
        In = piso_minimo

    # Warn if the design current exceeds the largest available breaker (63 A)
    max_breaker = float(BREAKERS_IEC_60898[-1])
    if Ib > max_breaker:
        warnings.append(
            f"A corrente de serviço ({Ib:.1f} A) excede o maior disjuntor IEC 60898 "
            f"({max_breaker:.0f} A). O disjuntor de {In:.0f} A fica subdimensionado. "
            "Considere dividir o circuito ou usar um aparelho de calibre superior."
        )

    # ─── Correction factors ────────────────────────────────────────────────
    FCA = get_grouping_factor(grouping_factor)
    FCT = get_temperature_factor(temperature_C)

    # ─── Steps D + E: Cable section selection ──────────────────────────────
    # Start at the minimum section and increase until:
    #   Iz * FCA * FCT > In
    iz_table = TABLE_IZ_B1_3COND if phases == 3 else TABLE_IZ_B1_2COND
    chosen_section = min_section
    start_idx = 0

    for i, (section, _) in enumerate(iz_table):
        if abs(section - min_section) < 0.01:
            start_idx = i
            break

    section_found = False
    for i in range(start_idx, len(iz_table)):
        section, Iz = iz_table[i]
        Iz_effective = Iz * FCA * FCT
        if Iz_effective > In:
            chosen_section = section
            section_found = True
            break

    if not section_found:
        chosen_section = iz_table[-1][0]
        warnings.append(
            f"Nenhuma secção disponível satisfaz Iz·FCA·FCT > {In} A. "
            f"Usada a secção máxima ({chosen_section} mm²). "
            "Considere reduzir o agrupamento ou dividir o circuito."
        )

    # ─── Step F: Voltage drop ──────────────────────────────────────────────
    voltage_drop = calculate_voltage_drop_pct(
        current_A=Ib,
        length_m=length_m,
        section_mm2=chosen_section,
        voltage_V=voltage_V,
        cos_phi=cos_phi,
        phases=phases,
    )

    # RTIEBT: queda de tensão máxima admissível — usa o valor do circuito
    # (queda_tensao_max_pct) se fornecido, senão 3% iluminação / 5% outros.
    if queda_tensao_max_pct is not None and queda_tensao_max_pct > 0:
        max_voltage_drop_pct = queda_tensao_max_pct
    else:
        max_voltage_drop_pct = 3.0 if circuitType == "lighting" else 5.0

    while voltage_drop > max_voltage_drop_pct:
        current_idx = None
        for j, (section, _) in enumerate(iz_table):
            if abs(section - chosen_section) < 0.01:
                current_idx = j
                break
        if current_idx is not None and current_idx < len(iz_table) - 1:
            chosen_section = iz_table[current_idx + 1][0]
            voltage_drop = calculate_voltage_drop_pct(
                current_A=Ib,
                length_m=length_m,
                section_mm2=chosen_section,
                voltage_V=voltage_V,
                cos_phi=cos_phi,
                phases=phases,
            )
        else:
            warnings.append(
                f"Mesmo com a maior secção ({chosen_section} mm²), a queda de tensão "
                f"({voltage_drop:.2f} %) excede {max_voltage_drop_pct} %. "
                "Considere aproximar o quadro ou dividir o circuito."
            )
            break

    # ─── Additional warnings ───────────────────────────────────────────────
    if grouping_factor > 2:
        warnings.append(
            f"{grouping_factor} circuitos agrupados reduzem a capacidade "
            f"dos condutores (FCA = {FCA:.2f})."
        )

    if circuitType == "sockets" and not dedicated and power_W > 2200:
        warnings.append(
            f"A potência ({power_W:.0f} W) excede o limite habitual para circuitos "
            "de tomadas de uso geral (2200 W). Considere dividir o circuito."
        )

    return CircuitResult(
        nominalCurrent_A=round(Ib, 2),
        breaker_A=In,
        cableSection_mm2=chosen_section,
        voltageDrop_percentage=round(voltage_drop, 2),
        warnings=warnings,
    )
