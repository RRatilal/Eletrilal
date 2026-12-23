"""Grafo de condutos, Dijkstra multi-origem e agrupamento de circuitos."""
import heapq
import json
import math

from sqlalchemy.orm import Session

import models


def parse_bloqueados(raw) -> list:
    if isinstance(raw, list):
        return [str(x) for x in raw if x is not None]
    if isinstance(raw, str) and raw.strip():
        try:
            dados = json.loads(raw)
            if isinstance(dados, list):
                return [str(x) for x in dados if x is not None]
        except Exception:
            return []
    return []


def circuito_esta_bloqueado(circuit_id: int, circ_nome: str, bloqueados: list, ids_existentes_str: set) -> bool:
    """Verifica se um circuito está bloqueado no conduto sem colidir nome '1' com id 1."""
    if str(circuit_id) in bloqueados:
        return True
    if circ_nome and circ_nome in bloqueados:
        # Só trata o valor como nome legado se não corresponder a um ID numérico de circuito.
        if circ_nome not in ids_existentes_str and not circ_nome.isdigit():
            return True
    return False


def normalizar_circuitos_bloqueados(project_id: int, lista: list, db: Session) -> list:
    """Converte identificadores de bloqueio para IDs canónicos (string) do projeto."""
    if not lista:
        return []
    circuitos = db.query(models.Circuit).filter(models.Circuit.project_id == project_id).all()
    por_id = {str(c.id): str(c.id) for c in circuitos}
    por_nome = {}
    nomes_ambiguos = set()
    for c in circuitos:
        if c.nome:
            if c.nome in por_nome:
                nomes_ambiguos.add(c.nome)
            else:
                por_nome[c.nome] = str(c.id)

    resultado = []
    for item in lista:
        chave = str(item).strip()
        if not chave:
            continue
        if chave in por_id:
            canonico = por_id[chave]
        elif chave in por_nome and chave not in nomes_ambiguos:
            canonico = por_nome[chave]
        else:
            canonico = chave
        if canonico not in resultado:
            resultado.append(canonico)
    return resultado


def construir_grafo_projeto(
    todos_componentes: list,
    conexoes: list,
    circuit_id: int = None,
    circ_nome: str = "",
    ids_existentes_str: set = None,
) -> dict:
    """Constrói lista de adjacência {comp_id: [(vizinho_id, dist_m, conn_id)]}."""
    comp_map = {c.id: c for c in todos_componentes}
    ids_existentes_str = ids_existentes_str or set()
    adj = {c.id: [] for c in todos_componentes}
    for conn in conexoes:
        if conn.origem_id not in comp_map or conn.destino_id not in comp_map:
            continue
        if circuit_id is not None:
            bloqueados = parse_bloqueados(conn.circuitos_bloqueados)
            if circuito_esta_bloqueado(circuit_id, circ_nome, bloqueados, ids_existentes_str):
                continue
        c1 = comp_map[conn.origem_id]
        c2 = comp_map[conn.destino_id]
        dist = math.sqrt(((c1.x or 0.0) - (c2.x or 0.0)) ** 2 + ((c1.y or 0.0) - (c2.y or 0.0)) ** 2)
        adj[conn.origem_id].append((conn.destino_id, dist, conn.id))
        adj[conn.destino_id].append((conn.origem_id, dist, conn.id))
    return adj


def dijkstra_multi_origem(todos_componentes: list, quadros: list, adj: dict):
    """Executa Dijkstra multi-origem a partir de todos os quadros."""
    distancias = {c.id: float("inf") for c in todos_componentes}
    predecessor_node = {c.id: None for c in todos_componentes}
    predecessor_edge = {c.id: None for c in todos_componentes}
    queue = []
    for q in quadros:
        distancias[q.id] = 0.0
        heapq.heappush(queue, (0.0, q.id))

    while queue:
        dist_atual, u = heapq.heappop(queue)
        if dist_atual > distancias[u]:
            continue
        for v, peso, conn_id in adj.get(u, []):
            nova_dist = dist_atual + peso
            if nova_dist < distancias[v]:
                distancias[v] = nova_dist
                predecessor_node[v] = u
                predecessor_edge[v] = conn_id
                heapq.heappush(queue, (nova_dist, v))

    return distancias, predecessor_node, predecessor_edge


def quadro_de_origem(todos_componentes: list, quadros: list, conexoes: list) -> dict:
    """Quadro que alimenta cada componente: a origem do caminho mais curto pela rede de condutos.

    Devolve ``{comp_id: quadro_id}``; componentes sem ligação a nenhum quadro ficam com ``None``.
    """
    adj = construir_grafo_projeto(todos_componentes, conexoes)
    _, predecessor_node, _ = dijkstra_multi_origem(todos_componentes, quadros, adj)
    ids_quadros = {q.id for q in quadros}
    origem = {q.id: q.id for q in quadros}
    for comp in todos_componentes:
        caminho = []
        atual = comp.id
        while atual is not None and atual not in origem:
            caminho.append(atual)
            atual = predecessor_node.get(atual)
        raiz = origem.get(atual) if atual is not None else None
        for no in caminho:
            origem[no] = raiz if raiz in ids_quadros else None
    return origem


def _origens_do_circuito(quadros: list, circ) -> list:
    """Quadros a partir dos quais se mede o circuito: o seu quadro, se definido; senão todos."""
    quadro_id = getattr(circ, "quadro_id", None)
    proprio = [q for q in quadros if q.id == quadro_id]
    return proprio or quadros


def _carregar_ids_circuitos_str(project_id: int, db: Session) -> set:
    rows = db.query(models.Circuit.id).filter(models.Circuit.project_id == project_id).all()
    return {str(r[0]) for r in rows}


def calcular_comprimento_max_circuito(
    project_id: int,
    circuit_id: int,
    db: Session,
    todos_componentes: list = None,
    conexoes: list = None,
    circ=None,
    ids_existentes_str: set = None,
) -> float:
    """Calcula o comprimento máximo de fiação do QDF até qualquer componente do circuito usando o grafo de conexões."""
    if todos_componentes is None:
        todos_componentes = db.query(models.Component).filter(models.Component.project_id == project_id).all()

    quadros = [c for c in todos_componentes if c.tipo in ("quadro", "quadro_parcial")]
    if not quadros:
        return 15.0  # Sem quadro: usa comprimento padrão de 15m

    if conexoes is None:
        conexoes = db.query(models.Connection).filter(models.Connection.project_id == project_id).all()

    if circ is None:
        circ = db.query(models.Circuit).filter(models.Circuit.id == circuit_id).first()
    circ_nome = circ.nome if circ else ""
    if ids_existentes_str is None:
        ids_existentes_str = _carregar_ids_circuitos_str(project_id, db)

    # Mede-se a partir do quadro do próprio circuito: com vários quadros, o mais
    # próximo pode não ser o que alimenta o circuito (ex.: QE vs. QP do anexo).
    origens = _origens_do_circuito(quadros, circ)
    adj = construir_grafo_projeto(todos_componentes, conexoes, circuit_id, circ_nome, ids_existentes_str)
    distancias, _, _ = dijkstra_multi_origem(todos_componentes, origens, adj)

    comps_do_circuito = [c for c in todos_componentes if c.circuit_id == circuit_id]
    if not comps_do_circuito:
        return 10.0

    max_dist = 0.0
    for comp in comps_do_circuito:
        d = distancias[comp.id]
        if d == float("inf"):
            min_eucl = min(
                (math.sqrt(((comp.x or 0.0) - (q.x or 0.0)) ** 2 + ((comp.y or 0.0) - (q.y or 0.0)) ** 2) for q in origens),
                default=15.0,
            )
            d = min_eucl
        if d > max_dist:
            max_dist = d

    return max(max_dist, 2.0)


def calcular_caminho_circuito(
    project_id: int,
    circuit_id: int,
    db: Session,
    todos_componentes: list = None,
    conexoes: list = None,
    circ=None,
    ids_existentes_str: set = None,
) -> set:
    """Devolve o conjunto de connection_id no caminho mais curto do(s) quadro(s) até ao circuito."""
    if todos_componentes is None:
        todos_componentes = db.query(models.Component).filter(models.Component.project_id == project_id).all()

    quadros = [c for c in todos_componentes if c.tipo in ("quadro", "quadro_parcial")]
    if not quadros:
        return set()

    if conexoes is None:
        conexoes = db.query(models.Connection).filter(models.Connection.project_id == project_id).all()

    if circ is None:
        circ = db.query(models.Circuit).filter(models.Circuit.id == circuit_id).first()
    circ_nome = circ.nome if circ else ""
    if ids_existentes_str is None:
        ids_existentes_str = _carregar_ids_circuitos_str(project_id, db)

    adj = construir_grafo_projeto(todos_componentes, conexoes, circuit_id, circ_nome, ids_existentes_str)
    _, predecessor_node, predecessor_edge = dijkstra_multi_origem(
        todos_componentes, _origens_do_circuito(quadros, circ), adj
    )

    comps_do_circuito = [c for c in todos_componentes if c.circuit_id == circuit_id]
    connection_ids_usados = set()
    for comp in comps_do_circuito:
        atual = comp.id
        visitados_seguranca = 0
        while predecessor_edge.get(atual) is not None and visitados_seguranca < len(todos_componentes):
            connection_ids_usados.add(predecessor_edge[atual])
            atual = predecessor_node[atual]
            visitados_seguranca += 1

    return connection_ids_usados


def arvore_fisica_canonica(
    project_id: int,
    db: Session,
    todos_componentes: list = None,
    conexoes: list = None,
) -> dict:
    """Árvore de caminho mais curto a partir do(s) quadro(s), ignorando bloqueios."""
    if todos_componentes is None:
        todos_componentes = db.query(models.Component).filter(models.Component.project_id == project_id).all()
    quadros = [c for c in todos_componentes if c.tipo in ("quadro", "quadro_parcial")]
    if not quadros:
        return {}

    if conexoes is None:
        conexoes = db.query(models.Connection).filter(models.Connection.project_id == project_id).all()

    adj = construir_grafo_projeto(todos_componentes, conexoes)
    _, _, predecessor_edge = dijkstra_multi_origem(todos_componentes, quadros, adj)
    return {comp_id: edge_id for comp_id, edge_id in predecessor_edge.items() if edge_id is not None}


def calcular_circuitos_agrupados(
    project_id: int,
    circuit_id: int,
    db: Session,
    todos_componentes: list = None,
    conexoes: list = None,
) -> int:
    """Retorna o número máximo de circuitos diferentes que partilham conexões com este circuito."""
    if todos_componentes is None:
        todos_componentes = db.query(models.Component).filter(models.Component.project_id == project_id).all()
    comp_to_circuit = {c.id: c.circuit_id for c in todos_componentes if c.circuit_id is not None}

    comp_ids_circuito = {c.id for c in todos_componentes if c.circuit_id == circuit_id}
    if not comp_ids_circuito:
        return 1

    if conexoes is None:
        conexoes = db.query(models.Connection).filter(models.Connection.project_id == project_id).all()

    circuitos_por_conexao = []
    for conn in conexoes:
        circs = set()
        if conn.origem_id in comp_to_circuit:
            circs.add(comp_to_circuit[conn.origem_id])
        if conn.destino_id in comp_to_circuit:
            circs.add(comp_to_circuit[conn.destino_id])

        if circuit_id in circs:
            circuitos_por_conexao.append(len(circs))

    if circuitos_por_conexao:
        return max(max(circuitos_por_conexao), 1)
    return 1
