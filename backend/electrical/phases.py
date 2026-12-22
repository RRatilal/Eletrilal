"""Helpers de fases, tensões nominais, validação e balanço de fases."""
import json
import math

from fastapi import HTTPException

SQRT_3 = math.sqrt(3.0)
FASES_REDE = ("L1", "L2", "L3")
COS_PHI_PADRAO = 0.95
TENSAO_MONOFASICA_V = 220.0
TENSAO_TRIFASICA_V = 380.0


def fases_por_tipo(circuito):
    """Resolve fases físicas; aceita também combinações legadas como ``L1-L2``."""
    fases = getattr(circuito, "fases", None)
    tipo = (getattr(circuito, "fase", None) or "monofasico").lower()
    if isinstance(fases, str):
        try:
            fases = json.loads(fases)
        except (TypeError, ValueError):
            fases = None
    validas = []
    for fase in (fases or []):
        if fase in FASES_REDE:
            validas.append(fase)
        elif isinstance(fase, str) and "-" in fase:
            validas.extend(parte for parte in fase.split("-") if parte in FASES_REDE)
    if validas:
        return list(dict.fromkeys(validas))
    if tipo == "trifasico":
        return ["L1", "L2", "L3"]
    if tipo == "bifasico":
        return ["L1", "L2"]
    return ["L1"]


def tensao_efetiva_por_tipo(tipo):
    """Tensão nominal de cálculo (220 V monofásico, 380 V bi/trifásico)."""
    tipo = (tipo or "monofasico").lower()
    if tipo in ("trifasico", "bifasico"):
        return TENSAO_TRIFASICA_V
    return TENSAO_MONOFASICA_V


def numero_fases_por_tipo(tipo):
    """Número de fases do sistema de cálculo (1, 2 ou 3)."""
    tipo = (tipo or "monofasico").lower()
    if tipo == "trifasico":
        return 3
    if tipo == "bifasico":
        return 2
    return 1


def tipo_por_fases(circuito):
    """Deriva o sistema de cálculo da seleção física de fases."""
    quantidade = len(fases_por_tipo(circuito))
    return "trifasico" if quantidade == 3 else "bifasico" if quantidade == 2 else "monofasico"


def distribuir_potencia_por_fase(potencia_w, circuito):
    fases = fases_por_tipo(circuito)
    quota = potencia_w / len(fases) if fases else 0.0
    return {fase: quota for fase in fases}


def tipo_fase_do_quadro(quadro):
    """Lê o tipo de alimentação guardado no rótulo JSON do quadro."""
    if not quadro or not quadro.rotulo:
        return "trifasico"
    try:
        dados = json.loads(quadro.rotulo)
        tipo = dados.get("tipo_fase") if isinstance(dados, dict) else None
        return tipo if tipo in ("monofasico", "bifasico", "trifasico") else "trifasico"
    except (TypeError, ValueError):
        return "trifasico"


def validar_fase_do_circuito(circuito, quadro):
    tipo_quadro = tipo_fase_do_quadro(quadro)
    fases = fases_por_tipo(circuito)
    limites = {"monofasico": 1, "bifasico": 2, "trifasico": 3}
    if len(fases) > limites[tipo_quadro]:
        raise HTTPException(
            status_code=422,
            detail=f"O quadro {tipo_quadro} não suporta {len(fases)} fases neste circuito.",
        )
    tipo_circuito = tipo_por_fases(circuito)
    permitido = {
        "monofasico": {"monofasico"},
        "bifasico": {"monofasico", "bifasico"},
        "trifasico": {"monofasico", "bifasico", "trifasico"},
    }
    if tipo_circuito not in permitido[tipo_quadro]:
        raise HTTPException(
            status_code=422,
            detail=f"O quadro {tipo_quadro} não permite circuitos {tipo_circuito}.",
        )


def nome_do_quadro(quadro):
    """Nome legível do quadro: o ``rotulo`` guarda JSON de configuração."""
    rotulo = getattr(quadro, "rotulo", None)
    if isinstance(rotulo, str) and rotulo.strip().startswith("{"):
        try:
            dados = json.loads(rotulo)
            if isinstance(dados, dict) and (dados.get("nome") or dados.get("rotulo")):
                return str(dados.get("nome") or dados.get("rotulo")).strip()
        except (TypeError, ValueError):
            pass
    elif isinstance(rotulo, str) and rotulo.strip():
        return rotulo.strip()
    return "QP" if getattr(quadro, "tipo", None) == "quadro_parcial" else "QGBT"


def balancear_por_fase(circuitos, resultados, quadros=None):
    """Agrega potência e corrente por fase, agrupada por quadro.

    O desequilíbrio só é calculado entre as fases que o quadro tem (um quadro
    monofásico não tem fases a equilibrar). O grupo "Sem quadro atribuído"
    só aparece quando há circuitos nessa situação.
    """
    quadros = list(quadros or [])
    grupos = {getattr(q, "id", None): [] for q in quadros}
    for circuito in circuitos or []:
        grupos.setdefault(getattr(circuito, "quadro_id", None), []).append(circuito)
    saida = []
    for quadro_id, grupo in grupos.items():
        quadro = next((q for q in quadros if getattr(q, "id", None) == quadro_id), None)
        if quadro is None and not grupo:
            continue
        tipo_fase = tipo_fase_do_quadro(quadro) if quadro else "trifasico"
        fases_quadro = list(FASES_REDE[:numero_fases_por_tipo(tipo_fase)])
        potencia = {fase: 0.0 for fase in FASES_REDE}
        for circuito in grupo:
            resultado = resultados.get(circuito.id, {}) or {}
            p = float(resultado.get("potencia_total_w", 0) or 0)
            for fase, valor in distribuir_potencia_por_fase(p, circuito).items():
                potencia[fase] += valor
        correntes = {fase: potencia[fase] / (TENSAO_MONOFASICA_V * COS_PHI_PADRAO) for fase in FASES_REDE}
        correntes_quadro = [correntes[fase] for fase in fases_quadro]
        media = sum(correntes_quadro) / len(fases_quadro)
        maxima = max(correntes_quadro)
        desequilibrio = (
            (maxima - media) / media * 100.0
            if len(fases_quadro) > 1 and media > 0 else 0.0
        )
        nivel = "danger" if desequilibrio > 30 else "warning" if desequilibrio > 15 else "ok"
        saida.append({
            "quadro_id": quadro_id,
            "quadro_nome": nome_do_quadro(quadro) if quadro else "Sem quadro atribuído",
            "tipo_fase": tipo_fase,
            "fases_quadro": fases_quadro,
            "potencias_w": {k: round(v, 2) for k, v in potencia.items()},
            "correntes_a": {k: round(v, 2) for k, v in correntes.items()},
            "corrente_media_a": round(media, 2),
            "corrente_maxima_a": round(maxima, 2),
            "desequilibrio_pct": round(desequilibrio, 2),
            "nivel": nivel,
        })
    return saida
