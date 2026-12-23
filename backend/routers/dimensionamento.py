"""
Endpoints e lógica de dimensionamento elétrico, divisão automática e fiação.
"""
import json
import math
from typing import List, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from shapely.geometry import Point, shape
from sqlalchemy.orm import Session

import models
from database import get_db
from electrical import calculator, validator
from electrical.phases import (
    FASES_REDE,
    balancear_por_fase,
    distribuir_potencia_por_fase,
    fases_por_tipo,
    nome_do_quadro,
    numero_fases_por_tipo,
    tensao_efetiva_por_tipo,
    tipo_fase_do_quadro,
    tipo_por_fases,
)
from electrical.routing import (
    arvore_fisica_canonica as _arvore_fisica_canonica,
    calcular_caminho_circuito,
    calcular_circuitos_agrupados,
    calcular_comprimento_max_circuito,
    quadro_de_origem,
)
from routers.projects import proximo_numero_circuito

# ─── Constantes para Divisão Automática de Circuitos ────────────────────────
LIMIAR_CARGA_EXCLUSIVA_W = 2200    # ~10A — cargas acima viram TUE
LIMIAR_BIFASICO_SUGERIDO_W = 5000  # cargas muito altas sugerem bifásico
# Prática corrente em habitação (projeto-tipo segundo as RTIEBT): cada circuito de
# iluminação ou de tomadas de uso geral não alimenta mais de 8 pontos de utilização.
MAX_PONTOS_POR_CIRCUITO = 8
PALAVRAS_AREA_MOLHADA = [
    "cozinha", "w.c", "wc", "lavab", "lavandaria", "varanda", "banho",
    "sanit", "i.s.", "duche", "terraço", "terraco",
]

router = APIRouter(tags=["dimensionamento"])


def _eh_lampada(tipo: str) -> bool:
    t = (tipo or "").lower()
    return t.startswith("lampada") or any(x in t for x in ("spot", "arandela", "tubular", "led", "pendente"))


def _eh_tomada(tipo: str) -> bool:
    t = (tipo or "").lower()
    return t.startswith("tomada") or "tug" in t


def _area_da_divisao(nome_divisao: str) -> str:
    """Classifica uma divisão como 'molhada' ou 'seca' pelo nome (regra 3)."""
    nome_lower = (nome_divisao or "").lower()
    if any(p in nome_lower for p in PALAVRAS_AREA_MOLHADA):
        return "molhada"
    return "seca"


def _encontrar_room_do_componente(comp, rooms_shapely):
    """Devolve o nome da Room que contém o ponto (x,y) do componente, ou None."""
    ponto = Point(comp.x or 0.0, comp.y or 0.0)
    for nome, poligono in rooms_shapely:
        if poligono.contains(ponto):
            return nome
    return None


def _distribuir_em_circuitos(componentes: list, potencia_max_por_circuito: float, max_pontos: int = None) -> list:
    """
    Agrupa uma lista de componentes em circuitos, respeitando um teto de
    potência (e, opcionalmente, de pontos) por circuito — bin-packing guloso.
    """
    grupos = []
    grupo_atual = []
    potencia_atual = 0.0

    for comp in sorted(componentes, key=lambda c: -(c.potencia_w or 0.0)):
        p = comp.potencia_w or 0.0
        cheio = max_pontos is not None and len(grupo_atual) >= max_pontos
        if grupo_atual and ((potencia_atual + p) > potencia_max_por_circuito or cheio):
            grupos.append(grupo_atual)
            grupo_atual = []
            potencia_atual = 0.0
        grupo_atual.append(comp)
        potencia_atual += p

    if grupo_atual:
        grupos.append(grupo_atual)
    return grupos


def _potencia(componentes) -> float:
    return sum((c.potencia_w or 0.0) for c in componentes)


def _centro(componentes) -> tuple:
    return (
        sum((c.x or 0.0) for c in componentes) / len(componentes),
        sum((c.y or 0.0) for c in componentes) / len(componentes),
    )


def _ordenar_por_proximidade(blocos: list, origem=None) -> list:
    """Percurso pelos blocos que passa sempre ao vizinho mais próximo, a partir do
    bloco mais perto de ``origem`` (o quadro), melhorado com 2-opt.

    Troços seguidos deste percurso formam zonas compactas da casa, mesmo com o
    quadro encostado a uma parede (uma ordem angular falha nesse caso).
    """
    n = len(blocos)
    if n < 3:
        return list(blocos)
    centros = [_centro(b) for b in blocos]
    inicio = min(range(n), key=lambda i: math.dist(centros[i], origem)) if origem is not None else 0
    caminho, livres = [inicio], set(range(n)) - {inicio}
    while livres:
        ultimo = centros[caminho[-1]]
        seguinte = min(livres, key=lambda i: math.dist(ultimo, centros[i]))
        caminho.append(seguinte)
        livres.remove(seguinte)

    d = lambda a, b: math.dist(centros[a], centros[b])
    melhorou = True
    while melhorou:  # 2-opt num percurso aberto (o 1.º bloco fica junto ao quadro)
        melhorou = False
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                antes = d(caminho[i - 1], caminho[i]) + (d(caminho[j], caminho[j + 1]) if j + 1 < n else 0.0)
                depois = d(caminho[i - 1], caminho[j]) + (d(caminho[i], caminho[j + 1]) if j + 1 < n else 0.0)
                if depois < antes - 1e-9:
                    caminho[i:j + 1] = reversed(caminho[i:j + 1])
                    melhorou = True
    return [blocos[i] for i in caminho]


def _particao_por_zonas(blocos: list, potencia_max: float, max_pontos: int) -> list:
    """Reparte uma sequência de blocos (percurso por proximidade) em troços contíguos (zonas).

    Usa o menor número de circuitos que respeita os tetos; entre as partições
    possíveis, prefere a que deixa o circuito mais leve o mais carregado possível
    (sem circuitos residuais) e, a seguir, a que corta nas maiores distâncias.
    """
    n = len(blocos)
    if n <= 1:
        return [list(b) for b in blocos]
    pot = [_potencia(b) for b in blocos]
    pts = [len(b) for b in blocos]
    peso = [max(p / potencia_max, q / max_pontos) for p, q in zip(pot, pts)]
    centros = [_centro(b) for b in blocos]

    def chave(estado):  # estado = (peso mínimo, peso máximo, soma das distâncias nos cortes, início)
        return (round(estado[0], 2), round(estado[2], 1), -round(estado[1], 2))

    melhor = None
    for r in range(n):
        seq = [(r + k) % n for k in range(n)]
        acum_p, acum_q, acum_w = [0.0], [0], [0.0]
        for i in seq:
            acum_p.append(acum_p[-1] + pot[i])
            acum_q.append(acum_q[-1] + pts[i])
            acum_w.append(acum_w[-1] + peso[i])
        estados = {(0, 0): (math.inf, 0.0, 0.0, None)}
        for m in range(1, n + 1):
            for j in range(1, n + 1):
                for a in range(j):
                    anterior = estados.get((a, m - 1))
                    if anterior is None:
                        continue
                    excede = acum_p[j] - acum_p[a] > potencia_max + 1e-9 or acum_q[j] - acum_q[a] > max_pontos
                    if excede and j - a > 1:  # um bloco sozinho fica sempre (não há alternativa)
                        continue
                    w = acum_w[j] - acum_w[a]
                    corte = math.dist(centros[seq[a - 1]], centros[seq[a]]) if a > 0 else 0.0
                    candidato = (min(anterior[0], w), max(anterior[1], w), anterior[2] + corte, a)
                    atual = estados.get((j, m))
                    if atual is None or chave(candidato) > chave(atual):
                        estados[(j, m)] = candidato
            if (n, m) in estados:
                break
        fim = estados[(n, m)]
        cortes = fim[2] + (math.dist(centros[seq[-1]], centros[seq[0]]) if m > 1 else 0.0)
        pontuacao = (-m, round(fim[0], 2), round(cortes, 1), -round(fim[1], 2))
        if melhor is None or pontuacao > melhor[0]:
            grupos, j, k = [], n, m
            while k > 0:
                a = estados[(j, k)][3]
                grupos.append([c for i in seq[a:j] for c in blocos[i]])
                j, k = a, k - 1
            melhor = (pontuacao, list(reversed(grupos)))
    return melhor[1]


def _distribuir_por_divisao(componentes: list, potencia_max_por_circuito: float, divisao_de,
                            max_pontos: int = MAX_PONTOS_POR_CIRCUITO, origem=None) -> list:
    """
    Agrupa componentes em circuitos por zonas, mantendo cada divisão junta.

    Cada divisão é um bloco (só é repartida se sozinha exceder os tetos de
    potência ou de pontos); os blocos seguem um percurso por proximidade a
    partir do quadro e são repartidos em troços contíguos e equilibrados.
    """
    por_divisao = {}
    for comp in componentes:
        por_divisao.setdefault(divisao_de(comp), []).append(comp)

    blocos = []
    for lista in por_divisao.values():
        if _potencia(lista) > potencia_max_por_circuito or len(lista) > max_pontos:
            blocos.extend(_distribuir_em_circuitos(lista, potencia_max_por_circuito, max_pontos))
        else:
            blocos.append(lista)
    return _particao_por_zonas(_ordenar_por_proximidade(blocos, origem), potencia_max_por_circuito, max_pontos)


def _quadro_principal(quadros: list):
    """Quadro a que a divisão automática associa os circuitos: o QGBT sem quadro pai."""
    def sem_pai(q):
        try:
            dados = json.loads(q.rotulo or "{}")
        except (TypeError, ValueError):
            return True
        return not (isinstance(dados, dict) and dados.get("quadro_pai_id"))

    for criterio in (
        lambda q: q.tipo == "quadro" and sem_pai(q),
        lambda q: q.tipo == "quadro",
        lambda q: True,
    ):
        candidato = next((q for q in quadros if criterio(q)), None)
        if candidato is not None:
            return candidato
    return None


def _escolher_fases(fase_sugerida: str, fases_quadro: list, carga_por_fase: dict):
    """Fases menos carregadas do quadro para um novo circuito (equilíbrio guloso)."""
    n = 2 if fase_sugerida == "bifasico" and len(fases_quadro) >= 2 else 1
    escolhidas = sorted(fases_quadro, key=lambda f: (carga_por_fase[f], f))[:n]
    return ("bifasico" if n == 2 else "monofasico"), sorted(escolhidas)


def _detect_circuit_type(componentes):
    """Deteta o tipo de circuito de forma conservadora mesmo em circuitos mistos.

    Se houver qualquer tomada, aplica os mínimos de tomadas (2,5 mm² / 16 A);
    senão, se houver iluminação (mesmo com interruptores no mesmo circuito),
    devolve ``lighting``; caso contrário ``specific``.
    """
    tem_tomada = any(_eh_tomada(comp.tipo) for comp in componentes)
    if tem_tomada:
        return "sockets"
    tem_lampada = any(_eh_lampada(comp.tipo) for comp in componentes)
    if tem_lampada:
        return "lighting"
    return "specific"


def _eh_circuito_dedicado(componentes):
    """Circuito com uma única tomada (TUE): não lhe cabe o limite de uso geral."""
    return sum(1 for comp in componentes if _eh_tomada(comp.tipo)) == 1


def _compute_dimensioning(
    circuito,
    db,
    persistir=True,
    commit=True,
    componentes=None,
    todos_componentes=None,
    conexoes=None,
):
    """
    Lógica central de dimensionamento — usa calculateCircuit (RTIEBT / IEC 60364).
    """
    if componentes is None:
        componentes = db.query(models.Component).filter(
            models.Component.circuit_id == circuito.id
        ).all()
    potencia_total = sum((c.potencia_w or 0.0) for c in componentes)

    comprimento_m = calcular_comprimento_max_circuito(
        circuito.project_id,
        circuito.id,
        db,
        todos_componentes=todos_componentes,
        conexoes=conexoes,
        circ=circuito,
    )
    agrupados = calcular_circuitos_agrupados(
        circuito.project_id,
        circuito.id,
        db,
        todos_componentes=todos_componentes,
        conexoes=conexoes,
    )

    temp = getattr(circuito, "temperatura_c", None)
    temperatura = temp if temp is not None else 30.0

    fase = tipo_por_fases(circuito)
    voltage_V = tensao_efetiva_por_tipo(fase)
    num_fases = numero_fases_por_tipo(fase)

    circuitType = _detect_circuit_type(componentes)
    dedicado = circuitType == "sockets" and _eh_circuito_dedicado(componentes)

    # Usar queda de tensão máxima personalizada do circuito, se definida
    queda_max = getattr(circuito, "queda_tensao_max_pct", None)

    resultado = calculator.calculateCircuit(
        power_W=potencia_total,
        voltage_V=voltage_V,
        circuitType=circuitType,
        length_m=comprimento_m,
        temperature_C=temperatura,
        grouping_factor=agrupados,
        queda_tensao_max_pct=queda_max if queda_max and queda_max > 0 else None,
        phases=num_fases,
        dedicated=dedicado,
    )

    if persistir:
        circuito.disjuntor_amperagem = resultado.breaker_A
        circuito.cabo_bitola_mm2 = resultado.cableSection_mm2
        if commit:
            db.commit()

    tipo_validacao = "tomadas" if circuitType == "sockets" and not dedicado else circuitType
    validacao = validator.validar_potencia_circuito(potencia_total, tipo_validacao)

    fca_val = calculator.get_grouping_factor(agrupados)
    fct_val = calculator.get_temperature_factor(temperatura)

    dimensionamento = {
        "potencia_total_w": round(potencia_total, 2),
        "corrente_a": resultado.nominalCurrent_A,
        "corrente_corrigida_a": resultado.nominalCurrent_A,
        "disjuntor_recomendado_a": resultado.breaker_A,
        "cabo_recomendado_mm2": resultado.cableSection_mm2,
        "queda_tensao_pct": resultado.voltageDrop_percentage,
        "fase": fase,
        "fases": fases_por_tipo(circuito),
        "circuitType": circuitType,
        "dedicado": dedicado,
        "fca": fca_val,
        "fct": fct_val,
        "comprimento_m": round(comprimento_m, 2),
        "avisos": resultado.warnings,
    }

    todos_avisos = list(dict.fromkeys(validacao.avisos + resultado.warnings))

    return {
        "circuito_id": circuito.id,
        "dimensionamento": dimensionamento,
        "avisos_validacao": todos_avisos,
    }


def _compute_dimensioning_readonly(circuito, db):
    """Calcula um circuito para relatórios sem alterar nem confirmar a BD."""
    return _compute_dimensioning(circuito, db, persistir=False, commit=False)


@router.get("/projects/{project_id}/eletrodutos/fiacao")
def obter_fiacao_eletrodutos(project_id: int, db: Session = Depends(get_db)):
    """
    Para cada conduto (Connection) do projeto, devolve a lista de circuitos
    cujo caminho mais curto até ao quadro passa por esse troço — pronto para
    desenhar a notação de chicote de condutores (um traço por circuito, numerado,
    com secção em baixo, e um traço extra 'T' de terra).
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")

    circuitos = db.query(models.Circuit).filter(models.Circuit.project_id == project_id).all()
    todos_componentes = db.query(models.Component).filter(models.Component.project_id == project_id).all()
    conexoes = db.query(models.Connection).filter(models.Connection.project_id == project_id).all()
    ids_existentes_str = {str(c.id) for c in circuitos}

    # connection_id -> lista de circuitos que passam por ali
    fiacao_por_conexao = {conn.id: [] for conn in conexoes}

    for circuito in circuitos:
        connection_ids = calcular_caminho_circuito(
            project_id,
            circuito.id,
            db,
            todos_componentes=todos_componentes,
            conexoes=conexoes,
            circ=circuito,
            ids_existentes_str=ids_existentes_str,
        )
        for conn_id in connection_ids:
            if conn_id in fiacao_por_conexao:
                fiacao_por_conexao[conn_id].append({
                    "circuit_id": circuito.id,
                    "numero": circuito.numero,
                    "nome": circuito.nome,
                    "fase": circuito.fase,
                    "bitola_mm2": circuito.cabo_bitola_mm2,
                })

    resultado = []
    for conn in conexoes:
        circuitos_no_troco = fiacao_por_conexao.get(conn.id, [])
        resultado.append({
            "connection_id": conn.id,
            "origem_id": conn.origem_id,
            "destino_id": conn.destino_id,
            "circuitos": circuitos_no_troco,
            "tem_terra": len(circuitos_no_troco) > 0,
        })

    # Decide onde rotular: só onde a composição do chicote muda face ao troço
    # "pai" na árvore física canónica (ignorando bloqueios).
    pai_edge = _arvore_fisica_canonica(project_id, db, todos_componentes=todos_componentes, conexoes=conexoes)

    # connection_id -> assinatura (tupla ordenada de circuit_id)
    assinatura = {
        conn.id: tuple(sorted(c["circuit_id"] for c in fiacao_por_conexao.get(conn.id, [])))
        for conn in conexoes
    }

    comp_map = {c.id: c for c in todos_componentes}

    for item in resultado:
        conn_id = item["connection_id"]
        origem_comp = comp_map.get(item["origem_id"])
        destino_comp = comp_map.get(item["destino_id"])

        # Determina qual extremo é o "filho" nesta ligação (o nó alcançado
        # através dela na árvore canónica) e qual é o "pai".
        no_pai = None
        if destino_comp and pai_edge.get(destino_comp.id) == conn_id:
            no_pai = origem_comp
        elif origem_comp and pai_edge.get(origem_comp.id) == conn_id:
            no_pai = destino_comp

        # A ligação "pai" é a que liga o nó pai ao seu próprio pai (a montante).
        conn_pai_id = pai_edge.get(no_pai.id) if no_pai else None
        assinatura_pai = assinatura.get(conn_pai_id, ()) if conn_pai_id is not None else None

        # Mostra rótulo se: é o primeiro troço (sem pai válido), ou a composição mudou face ao pai
        item["mostrar_rotulo"] = (
            assinatura_pai is None or assinatura.get(conn_id, ()) != assinatura_pai
        )

    return {"project_id": project_id, "eletrodutos": resultado}


@router.post("/circuits/{circuit_id}/dimensionamento")
def dimensionar_circuito_endpoint(
    circuit_id: int,
    db: Session = Depends(get_db),
):
    """
    Calcula corrente, disjuntor e bitola de cabo com base nos componentes
    do circuito, agrupamento e queda de tensão.
    """
    circuito = db.query(models.Circuit).filter(models.Circuit.id == circuit_id).first()
    if not circuito:
        raise HTTPException(status_code=404, detail="Circuito não encontrado.")

    return _compute_dimensioning(circuito, db)


def _planear_circuitos(componentes: list, divisao_de, sufixo: str = "", origem=None) -> list:
    """Planeia os circuitos de um quadro: (nome, componentes, fase sugerida), pela ordem de criação.

    Iluminação separada de tomadas; tomadas secas separadas das molhadas; cargas
    acima de ~10 A em circuito exclusivo; cada divisão num só circuito sempre que cabe.
    """
    lampadas = [c for c in componentes if _eh_lampada(c.tipo)]
    tomadas = [c for c in componentes if _eh_tomada(c.tipo)]
    exclusivas = [c for c in tomadas if (c.potencia_w or 0.0) > LIMIAR_CARGA_EXCLUSIVA_W]
    por_area = {"seca": [], "molhada": []}
    for comp in tomadas:
        if comp in exclusivas:
            continue
        por_area[_area_da_divisao(divisao_de(comp))].append(comp)

    planos = []
    grupos_luz = _distribuir_por_divisao(lampadas, LIMIAR_CARGA_EXCLUSIVA_W, divisao_de, origem=origem)
    for i, grupo in enumerate(grupos_luz, start=1):
        nome = f"[Auto] Iluminação {i}" if len(grupos_luz) > 1 else "[Auto] Iluminação"
        planos.append((nome + sufixo, grupo, "monofasico"))

    for area, lista in por_area.items():
        if not lista:
            continue
        rotulo_area = "Área Seca" if area == "seca" else "Área Molhada"
        grupos = _distribuir_por_divisao(lista, LIMIAR_CARGA_EXCLUSIVA_W, divisao_de, origem=origem)
        for i, grupo in enumerate(grupos, start=1):
            nome = f"[Auto] TUG {rotulo_area} {i}" if len(grupos) > 1 else f"[Auto] TUG {rotulo_area}"
            planos.append((nome + sufixo, grupo, "monofasico"))

    for comp in exclusivas:
        fase_sugerida = "bifasico" if (comp.potencia_w or 0.0) > LIMIAR_BIFASICO_SUGERIDO_W else "monofasico"
        rotulo_comp = comp.rotulo or f"Componente {comp.id}"
        planos.append((f"[Auto] TUE — {rotulo_comp}{sufixo}", [comp], fase_sugerida))
    return planos


def _fases_dos_planos(planos: list, quadro, db: Session, project_id: int) -> dict:
    """Fases de cada plano no quadro: os mais carregados primeiro na fase mais livre,
    contando com a carga dos circuitos que o quadro já tem."""
    fases_quadro = list(FASES_REDE[:numero_fases_por_tipo(tipo_fase_do_quadro(quadro))])
    carga = {fase: 0.0 for fase in fases_quadro}
    existentes = db.query(models.Circuit).filter(
        models.Circuit.project_id == project_id,
        models.Circuit.quadro_id == quadro.id,
    ).all()
    if existentes:
        potencia_por_circuito = {}
        for comp in db.query(models.Component).filter(
            models.Component.circuit_id.in_([c.id for c in existentes])
        ).all():
            potencia_por_circuito[comp.circuit_id] = potencia_por_circuito.get(comp.circuit_id, 0.0) + (comp.potencia_w or 0.0)
        for circ in existentes:
            for fase, valor in distribuir_potencia_por_fase(potencia_por_circuito.get(circ.id, 0.0), circ).items():
                if fase in carga:
                    carga[fase] += valor
    resultado = {}
    for indice in sorted(range(len(planos)), key=lambda i: -_potencia(planos[i][1])):
        fase, fases = _escolher_fases(planos[indice][2], fases_quadro, carga)
        potencia = _potencia(planos[indice][1])
        for f in fases:
            carga[f] += potencia / len(fases)
        resultado[indice] = (fase, fases)
    return resultado


@router.post("/projects/{project_id}/dividir-circuitos-automatico")
def dividir_circuitos_automatico(project_id: int, db: Session = Depends(get_db)):
    """
    Divisão inicial automática de circuitos (TUG / Iluminação / TUE), seguindo:
    1. Cargas mono/bi/trifásicas não ficam no mesmo circuito.
    2. Iluminação fica separada de tomadas.
    3. Tomadas de área seca ficam separadas das de área molhada.
    4. Cargas acima de 10A (~2200W) ficam em circuito exclusivo.

    Só atua sobre componentes SEM circuito atribuído (circuit_id is None) —
    não mexe em nada já organizado manualmente ou por uma corrida anterior.
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")

    componentes = db.query(models.Component).filter(
        models.Component.project_id == project_id,
        models.Component.circuit_id.is_(None),
    ).all()

    if not componentes:
        return {
            "project_id": project_id,
            "total_circuitos_criados": 0,
            "circuitos": [],
            "resumo": {"iluminacao": 0, "tug_seca": 0, "tug_molhada": 0, "tue_exclusivas": 0},
            "mensagem": "Nenhum componente por atribuir — todos já têm circuito definido.",
            "aviso_potencia": None,
        }

    # Aviso preventivo: componentes sem potência definida distorcem a divisão
    # (regra 4 e a sugestão de fase dependem disto para funcionar corretamente)
    sem_potencia = [
        c for c in componentes
        if (_eh_lampada(c.tipo) or _eh_tomada(c.tipo))
        and not (c.potencia_w and c.potencia_w > 0)
    ]

    aviso_potencia = None
    if sem_potencia:
        rotulos = [c.rotulo or f"#{c.id}" for c in sem_potencia[:5]]
        extra = f" (+{len(sem_potencia) - 5} outros)" if len(sem_potencia) > 5 else ""
        aviso_potencia = (
            f"{len(sem_potencia)} componente(s) sem potência definida (ex: {', '.join(rotulos)}{extra}). "
            "A divisão automática pode não isolar corretamente cargas de alta potência "
            "nem sugerir a fase certa para elas. Recomenda-se preencher a potência antes "
            "de correr esta função, especialmente em tomadas dedicadas (fogão, chuveiro, "
            "termoacumulador, bomba de água)."
        )

    rooms = db.query(models.Room).filter(models.Room.project_id == project_id).all()

    rooms_shapely = []
    for room in rooms:
        try:
            geo = json.loads(room.poligono_geojson)
            rooms_shapely.append((room.nome or "Divisão", shape(geo)))
        except Exception:
            continue

    def divisao_de(comp):
        return _encontrar_room_do_componente(comp, rooms_shapely)

    lampadas = [c for c in componentes if _eh_lampada(c.tipo)]
    tomadas = [c for c in componentes if _eh_tomada(c.tipo)]
    tomadas_exclusivas = [c for c in tomadas if (c.potencia_w or 0.0) > LIMIAR_CARGA_EXCLUSIVA_W]
    areas = [_area_da_divisao(divisao_de(c)) for c in tomadas if c not in tomadas_exclusivas]

    # 1. Quadro que alimenta cada componente: a origem do caminho mais curto pela
    #    rede de condutos (ex.: o anexo pelo QP). Sem ligação → quadro principal.
    quadros = db.query(models.Component).filter(
        models.Component.project_id == project_id,
        models.Component.tipo.in_(("quadro", "quadro_parcial")),
    ).all()
    principal = _quadro_principal(quadros)
    aviso_quadro = None
    if principal is None:
        aviso_quadro = (
            "O projeto ainda não tem quadro: os circuitos ficaram sem quadro atribuído. "
            "Coloque um quadro na planta e associe-os no painel de circuitos."
        )
    origem = {}
    if len(quadros) > 1:
        todos = db.query(models.Component).filter(models.Component.project_id == project_id).all()
        conexoes = db.query(models.Connection).filter(models.Connection.project_id == project_id).all()
        origem = quadro_de_origem(todos, quadros, conexoes)
    quadro_por_id = {q.id: q for q in quadros}
    por_quadro = {}
    for comp in componentes:
        quadro = quadro_por_id.get(origem.get(comp.id)) or principal
        por_quadro.setdefault(quadro.id if quadro is not None else None, []).append(comp)
    varios_quadros = len([k for k in por_quadro if k is not None]) > 1

    # 2. Planear e distribuir pelas fases quadro a quadro (o principal primeiro).
    ordem = [principal] + [q for q in quadros if q is not principal] if principal is not None else [None]
    planos = []  # (nome, componentes, fase, fases, quadro)
    for quadro in ordem:
        comps_quadro = por_quadro.get(quadro.id if quadro is not None else None, [])
        if not comps_quadro:
            continue
        sufixo = f" — {nome_do_quadro(quadro)}" if varios_quadros else ""
        origem_quadro = (quadro.x or 0.0, quadro.y or 0.0) if quadro is not None else None
        planos_quadro = _planear_circuitos(comps_quadro, divisao_de, sufixo, origem_quadro)
        fases = _fases_dos_planos(planos_quadro, quadro, db, project_id) if quadro is not None else {}
        for indice, (nome, grupo, fase_sugerida) in enumerate(planos_quadro):
            fase, lista_fases = fases.get(indice, (fase_sugerida, None))
            planos.append((nome, grupo, fase, lista_fases, quadro))

    # 3. Criar os circuitos, numerados a seguir aos já existentes.
    circuitos_criados = []
    numero = proximo_numero_circuito(db, project_id)
    for nome, grupo, fase, lista_fases, quadro in planos:
        circuito = models.Circuit(
            project_id=project_id,
            nome=nome,
            numero=numero,
            fase=fase,
            fases=lista_fases,
            quadro_id=quadro.id if quadro is not None else None,
        )
        db.add(circuito)
        db.flush()
        for comp in grupo:
            comp.circuit_id = circuito.id
        circuitos_criados.append(circuito)
        numero += 1

    db.commit()

    return {
        "project_id": project_id,
        "total_circuitos_criados": len(circuitos_criados),
        "circuitos": [
            {"id": c.id, "nome": c.nome, "numero": c.numero, "fase": c.fase, "fases": c.fases, "quadro_id": c.quadro_id}
            for c in circuitos_criados
        ],
        "quadro_id": principal.id if principal is not None else None,
        "resumo": {
            "iluminacao": len(lampadas),
            "tug_seca": areas.count("seca"),
            "tug_molhada": areas.count("molhada"),
            "tue_exclusivas": len(tomadas_exclusivas),
        },
        "aviso_potencia": aviso_potencia,
        "aviso_quadro": aviso_quadro,
    }


class _DimItem(BaseModel):
    circuito_id: int
    circuito_nome: str
    circuitType: str
    potencia_total_w: float
    nominalCurrent_A: float
    breaker_A: float
    cableSection_mm2: float
    voltageDrop_percentage: float
    warnings: List[str] = []
    fases: List[str] = []
    dedicado: bool = False


class _DimError(BaseModel):
    circuito_id: int
    circuito_nome: str
    error: str


class _DimGlobalResponse(BaseModel):
    project_id: int
    total_circuits: int
    results: List[Union[_DimItem, _DimError]]
    balanceamento: list = []


@router.post("/projects/{project_id}/dimensionamento-global", response_model=_DimGlobalResponse)
def dimensionar_todos_circuitos(
    project_id: int,
    db: Session = Depends(get_db),
):
    """
    Calcula o dimensionamento de todos os circuitos de um projeto em lote.
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")

    circuitos = db.query(models.Circuit).filter(
        models.Circuit.project_id == project_id
    ).all()
    todos_componentes = db.query(models.Component).filter(
        models.Component.project_id == project_id
    ).all()
    todas_conexoes = db.query(models.Connection).filter(
        models.Connection.project_id == project_id
    ).all()

    resultados = []
    resultados_para_balanco = {}

    # Pré-construir dicionário circuito -> componentes (O(N) em vez de O(C×N))
    comp_by_circuit = {}
    for c in todos_componentes:
        if c.circuit_id is not None:
            comp_by_circuit.setdefault(c.circuit_id, []).append(c)

    for circuito in circuitos:
        componentes = comp_by_circuit.get(circuito.id, [])
        try:
            calculo = _compute_dimensioning(
                circuito,
                db,
                persistir=True,
                commit=False,
                componentes=componentes,
                todos_componentes=todos_componentes,
                conexoes=todas_conexoes,
            )
            dim = calculo["dimensionamento"]
            resultados_para_balanco[circuito.id] = {"potencia_total_w": dim["potencia_total_w"]}
            resultados.append(_DimItem(
                circuito_id=circuito.id,
                circuito_nome=circuito.nome,
                circuitType=dim["circuitType"],
                potencia_total_w=dim["potencia_total_w"],
                nominalCurrent_A=dim["corrente_a"],
                breaker_A=dim["disjuntor_recomendado_a"],
                cableSection_mm2=dim["cabo_recomendado_mm2"],
                voltageDrop_percentage=dim["queda_tensao_pct"],
                warnings=dim["avisos"],
                fases=dim["fases"],
                dedicado=dim["dedicado"],
            ))
        except Exception as e:
            resultados.append(_DimError(
                circuito_id=circuito.id,
                circuito_nome=circuito.nome,
                error=str(e),
            ))

    db.commit()

    quadros = [c for c in todos_componentes if c.tipo in ("quadro", "quadro_parcial")]
    return _DimGlobalResponse(
        project_id=project_id,
        total_circuits=len(resultados),
        results=resultados,
        balanceamento=balancear_por_fase(circuitos, resultados_para_balanco, quadros),
    )
