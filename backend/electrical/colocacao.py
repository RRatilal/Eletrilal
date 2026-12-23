"""
Colocação automática de componentes nas divisões (pré-projeto de uma habitação).

- Interruptores junto às portas: do lado do fecho, dentro da divisão para onde a
  porta abre (as portas vêm de ``dxf_parser.extrair_portas``).
- Pontos de luz, tomadas de uso geral e tomadas dedicadas por tipo de divisão,
  segundo os "pontos de utilização recomendados numa habitação" do guia Voltimum
  *Projecto de uma instalação de utilização* (pp. 7–9) e as alturas de montagem
  da p. 23 (tomadas baixas nas divisões principais, a meia altura na cozinha,
  altas nas casas de banho).

São recomendações de prática corrente, não o texto das RTIEBT: o projetista tem
de rever o resultado — em particular os volumes das casas de banho, onde as
tomadas não podem ficar nos volumes 0 e 1.
"""
import math
import re

from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import nearest_points, polylabel, unary_union

# ─── Interruptores junto às portas ──────────────────────────────────────────
AFASTAMENTO_OMBREIRA_M = 0.20  # do interruptor à ombreira (para lá do aro)
AFASTAMENTO_PAREDE_M = 0.10    # de um componente de parede à face da parede
PROFUNDIDADE_MAX_PAREDE_M = 0.60  # espessura máxima de parede a atravessar
DISTANCIA_DUPLICADO_M = 0.60   # já há um interruptor tão perto: não cria outro
# Divisões onde não se põe o comando de iluminação da porta.
PADRAO_DIVISAO_EXTERIOR = re.compile(
    r"varanda|terra[çc]o|p[aá]tio|alpendre|jardim|exterior|quintal|logradouro|piscina", re.IGNORECASE
)


def _unitario(dx: float, dy: float) -> tuple:
    norma = math.hypot(dx, dy) or 1.0
    return dx / norma, dy / norma


def referencial_folha(folha: dict) -> tuple:
    """(u, n): u vai da dobradiça para o fecho (ao longo da parede), n para o lado para onde a folha abre."""
    hx, hy = folha["dobradica"]
    fx, fy = folha["fecho"]
    ax, ay = folha["aberta"]
    ux, uy = _unitario(fx - hx, fy - hy)
    vx, vy = ax - hx, ay - hy
    projecao = vx * ux + vy * uy
    return (ux, uy), _unitario(vx - projecao * ux, vy - projecao * uy)


def _bases_da_folha(porta: dict, indice: int) -> list:
    """Pontos ao longo da parede, junto ao vão, por preferência: lado do fecho e depois da dobradiça.

    Numa porta de duas folhas o fecho é o meio do vão, por isso o "lado do fecho"
    fica para lá da ombreira da outra folha. Numa pivotante o centro é o pivô (a
    meio do vão), por isso não há lado da dobradiça.
    """
    folhas = porta["folhas"]
    folha = folhas[indice]
    (ux, uy), _ = referencial_folha(folha)
    hx, hy = folha["dobradica"]
    fx, fy = folha["fecho"]
    if porta.get("tipo") == "duas_folhas" and len(folhas) > 1:
        fx, fy = folhas[1 if indice == 0 else 0]["dobradica"]
    bases = [(fx + ux * AFASTAMENTO_OMBREIRA_M, fy + uy * AFASTAMENTO_OMBREIRA_M)]
    if porta.get("tipo") != "pivotante":
        bases.append((hx - ux * AFASTAMENTO_OMBREIRA_M, hy - uy * AFASTAMENTO_OMBREIRA_M))
    return bases


def rotacao_para(nx: float, ny: float) -> float:
    """Rotação (graus) que põe a cabeça do símbolo virada para (nx, ny) e a haste na parede."""
    return round(math.degrees(math.atan2(nx, ny)), 1)


def divisao_em(divisoes: list, x: float, y: float):
    """Nome da divisão que contém (x, y), ou None. ``divisoes`` = [(nome, geometria shapely)]."""
    for nome, poligono in divisoes:
        if poligono.contains(Point(x, y)):
            return nome
    return None


def eh_interior(nome) -> bool:
    return bool(nome) and not PADRAO_DIVISAO_EXTERIOR.search(nome)


def _primeira_divisao_na_direcao(divisoes: list, x: float, y: float, dx: float, dy: float):
    """(nome, distância) da primeira divisão a partir de (x, y) na direção (dx, dy), até à espessura máxima de parede."""
    passos = int(PROFUNDIDADE_MAX_PAREDE_M / 0.05) + 1
    for passo in range(passos):
        d = 0.02 + passo * 0.05
        nome = divisao_em(divisoes, x + dx * d, y + dy * d)
        if nome:
            return nome, d
    return None, None


def posicao_interruptor(porta: dict, divisoes: list):
    """(x, y, rotação, divisão) do interruptor de uma porta, ou None se não houver sítio.

    Sem divisões no projeto: do lado do fecho, no espaço para onde a porta abre.
    Com divisões: na divisão para onde a folha abre — ou na do outro lado da
    parede, se aquela for exterior (varanda, terraço...) ou não existir —, do lado
    do fecho, senão do lado da dobradiça e, se a porta for tão larga como a
    divisão, na parede lateral junto ao fecho. Nunca noutra divisão.
    """
    folhas = porta["folhas"]
    if not divisoes:
        _, (nx, ny) = referencial_folha(folhas[0])
        bx, by = _bases_da_folha(porta, 0)[0]
        return bx + nx * AFASTAMENTO_PAREDE_M, by + ny * AFASTAMENTO_PAREDE_M, rotacao_para(nx, ny), None

    for indice, folha in enumerate(folhas):
        (ux, uy), (nx, ny) = referencial_folha(folha)
        hx, hy = folha["dobradica"]
        fx, fy = folha["fecho"]
        mx, my = (hx + fx) / 2, (hy + fy) / 2
        alvo, recuo = _primeira_divisao_na_direcao(divisoes, mx, my, nx, ny)
        sx, sy = nx, ny
        if not eh_interior(alvo):
            alvo, recuo = _primeira_divisao_na_direcao(divisoes, mx, my, -nx, -ny)
            sx, sy = -nx, -ny
            if not eh_interior(alvo):
                continue
        profundidade = recuo + AFASTAMENTO_PAREDE_M
        for bx, by in _bases_da_folha(porta, indice):
            x, y = bx + sx * profundidade, by + sy * profundidade
            if divisao_em(divisoes, x, y) == alvo:
                return x, y, rotacao_para(sx, sy), alvo
        x = fx - ux * AFASTAMENTO_PAREDE_M + sx * (recuo + 0.30)
        y = fy - uy * AFASTAMENTO_PAREDE_M + sy * (recuo + 0.30)
        if divisao_em(divisoes, x, y) == alvo:
            return x, y, rotacao_para(-ux, -uy), alvo
    return None


# ─── Regras por tipo de divisão ─────────────────────────────────────────────
POTENCIA_PONTO_LUZ_W = 100.0   # valor convencional por ponto de luz
POTENCIA_TUG_W = 150.0         # valor convencional por tomada de uso geral
# Tomadas dedicadas: (tipo, potência W, rótulo). Máquinas de lavar/secar: 3,3 kVA
# (guia, p. 12); placa, forno e exaustor: valores nominais correntes.
CARGAS_DEDICADAS = {
    "louca": ("tomada_baixa", 3300.0, "Máquina de lavar louça"),
    "roupa": ("tomada_baixa", 3300.0, "Máquina de lavar roupa"),
    "secar": ("tomada_baixa", 3300.0, "Máquina de secar roupa"),
    "placa": ("tomada_media", 7000.0, "Placa vitrocerâmica"),
    "forno": ("tomada_baixa", 3500.0, "Forno"),
    "exaustor": ("tomada_alta", 200.0, "Exaustor"),
}
# Ordem importa: o primeiro padrão que bate no nome decide o tipo.
TIPOS_DE_DIVISAO = [
    ("exterior", PADRAO_DIVISAO_EXTERIOR),
    ("casa_banho", re.compile(r"\bw\.?\s*c\b|\bi\.?\s*s\b|sanit|casa de banho|\bbanho|lavabo|duche", re.IGNORECASE)),
    ("lavandaria", re.compile(r"lavandaria|tratamento de roupa|engomar", re.IGNORECASE)),
    ("cozinha", re.compile(r"cozinha|kitchenette|\bcopa\b", re.IGNORECASE)),
    ("quarto", re.compile(r"quarto|su[ií]te|dormit", re.IGNORECASE)),
    ("sala", re.compile(r"\bsala|estar|jantar|living", re.IGNORECASE)),
    ("corredor", re.compile(r"corredor|\bhall|vest[ií]bulo|entrada|circula|[áa]trio|escada", re.IGNORECASE)),
    ("arrumos", re.compile(r"arrumo|arrecada|despensa|dispensa|vesti[aá]rio|closet|garagem|s[óo]t[ãa]o|\bcave|desv[ãa]o", re.IGNORECASE)),
]
CANTO_LIVRE_M = 0.30        # sem tomadas a menos disto de um canto
ESPACO_ENTRE_TOMADAS_M = 0.80
FOLGA_PORTA_M = 0.35        # sem tomadas a menos disto do vão, do interruptor e de trás da porta


def tipo_de_divisao(nome: str) -> str:
    for tipo, padrao in TIPOS_DE_DIVISAO:
        if padrao.search(nome or ""):
            return tipo
    return "compartimento"


def _poligono_principal(geometria):
    if isinstance(geometria, MultiPolygon):
        return max(geometria.geoms, key=lambda g: g.area)
    return geometria if isinstance(geometria, Polygon) else None


def _programa(tipo: str, poligono: Polygon) -> dict:
    """Pontos a colocar: {"luzes": n, "arandelas": n, "parede": [(tipo, potência, rótulo)]}."""
    area = poligono.area
    perimetro = poligono.exterior.length
    tug = lambda n, t="tomada_baixa": [(t, POTENCIA_TUG_W, None)] * n
    dedicadas = lambda *chaves: [CARGAS_DEDICADAS[c] for c in chaves]
    if tipo == "sala":  # 1 TUG por cada 5 m de parede; 1 ou 2 pontos de luz
        return {"luzes": 2 if area > 20 else 1, "parede": tug(max(1, math.ceil(perimetro / 5)))}
    if tipo == "quarto":
        return {"luzes": 1, "parede": tug(3)}
    if tipo == "cozinha":  # 5 TUG (bancada) + lava-louça; placa, forno e exaustor
        return {"luzes": 2 if area > 15 else 1,
                "parede": dedicadas("placa", "exaustor", "forno", "louca") + tug(5, "tomada_media")}
    if tipo == "lavandaria":
        return {"luzes": 1, "parede": dedicadas("roupa", "secar") + tug(1)}
    if tipo == "casa_banho":  # 2 pontos fixos de luz; 2 TUG (junto ao lavatório e no volume 3)
        return {"luzes": 1, "arandelas": 1, "parede": tug(2, "tomada_alta")}
    if tipo == "corredor":  # 1 ou 2 pontos de luz; 1 TUG por cada 6 m
        comprimento = perimetro / 2
        return {"luzes": 2 if comprimento > 5 else 1, "parede": tug(max(1, math.ceil(comprimento / 6)))}
    if tipo == "arrumos":
        return {"luzes": 1, "parede": tug(1)}
    if tipo == "exterior":  # sem regra no guia: 1 ponto de luz por cada 15 m², até 3
        return {"luzes": min(3, max(1, math.ceil(area / 15))), "parede": []}
    return {"luzes": 1, "parede": tug(3)}  # compartimento genérico (escritório, etc.)


def _pontos_de_luz(poligono: Polygon, n: int) -> list:
    """n pontos no teto: o centro do maior círculo inscrito, ou distribuídos ao longo do eixo maior."""
    if n <= 1:
        p = polylabel(poligono, tolerance=0.05)
        return [(p.x, p.y)]
    rect = poligono.minimum_rotated_rectangle
    c0, c1, c2 = list(rect.exterior.coords)[:3]
    if math.dist(c0, c1) >= math.dist(c1, c2):
        (ax, ay), comprimento = _unitario(c1[0] - c0[0], c1[1] - c0[1]), math.dist(c0, c1)
    else:
        (ax, ay), comprimento = _unitario(c2[0] - c1[0], c2[1] - c1[1]), math.dist(c1, c2)
    centro = rect.centroid
    interior = poligono.buffer(-0.30)
    if interior.is_empty:
        interior = poligono
    pontos = []
    for k in range(n):
        t = ((k + 0.5) / n - 0.5) * comprimento
        q = Point(centro.x + ax * t, centro.y + ay * t)
        if not interior.contains(q):
            q = nearest_points(interior, q)[0]
        pontos.append((q.x, q.y))
    return pontos


def _vertices_de_canto(poligono: Polygon, anel: LineString) -> list:
    """Posições (ao longo do anel) dos vértices onde a parede muda de direção (> 20°)."""
    coords = list(poligono.exterior.coords)[:-1]
    cantos = []
    for i, (x, y) in enumerate(coords):
        ax, ay = coords[i - 1]
        bx, by = coords[(i + 1) % len(coords)]
        d1 = _unitario(x - ax, y - ay)
        d2 = _unitario(bx - x, by - y)
        if d1[0] * d2[0] + d1[1] * d2[1] < math.cos(math.radians(20)):
            cantos.append(anel.project(Point(x, y)))
    return cantos


def _pontos_na_parede(poligono: Polygon, n: int, proibido) -> list:
    """n posições junto às paredes, espalhadas pelo perímetro: [(x, y, rotação)].

    Evita os cantos e as zonas proibidas (vãos de portas, interruptores) e deixa
    pelo menos 80 cm entre posições; pode devolver menos de n se não couberem.
    """
    if n <= 0:
        return []
    anel = LineString(poligono.exterior.coords)
    total = anel.length
    if total <= 0:
        return []
    cantos = _vertices_de_canto(poligono, anel)

    def distancia(a, b):
        d = abs(a - b) % total
        return min(d, total - d)

    livres, s = [], 0.0
    while s < total:
        if all(distancia(s, c) >= CANTO_LIVRE_M for c in cantos):
            if proibido is None or not proibido.intersects(anel.interpolate(s)):
                livres.append(s)
        s += 0.05
    escolhidos = []
    for k in range(n):
        alvo = (k + 0.5) * total / n
        for s in sorted(livres, key=lambda v: distancia(v, alvo)):
            if all(distancia(s, e) >= ESPACO_ENTRE_TOMADAS_M for e in escolhidos):
                escolhidos.append(s)
                break
    escolhidos.sort()
    posicoes = (_ponto_junto_a_parede(poligono, anel, s) for s in escolhidos)
    return [p for p in posicoes if p is not None]


def _zona_das_portas(portas: list):
    """Vãos das portas, com o lado do interruptor e o espaço atrás da folha aberta."""
    zonas = []
    for porta in portas:
        for folha in porta["folhas"]:
            (ux, uy), _ = referencial_folha(folha)
            hx, hy = folha["dobradica"]
            fx, fy = folha["fecho"]
            meia = 0.5 * folha.get("largura", 0.8)
            inicio = (hx - ux * meia, hy - uy * meia)
            fim = (fx + ux * (AFASTAMENTO_OMBREIRA_M + 0.25), fy + uy * (AFASTAMENTO_OMBREIRA_M + 0.25))
            zonas.append(LineString([inicio, fim]).buffer(FOLGA_PORTA_M))
    return unary_union(zonas) if zonas else None


def _interruptor_sem_porta(nome: str, poligono: Polygon, divisoes: list, proibido):
    """Interruptor de uma divisão sem porta reconhecida (passagem aberta, porta de correr):
    junto ao fim da fronteira mais longa com uma divisão interior vizinha."""
    melhor = None
    for outro_nome, outro in divisoes:
        if outro_nome == nome or not eh_interior(outro_nome):
            continue
        partilhada = poligono.exterior.intersection(outro.buffer(PROFUNDIDADE_MAX_PAREDE_M / 2))
        if partilhada.is_empty or partilhada.length < 0.5:
            continue
        partes = list(getattr(partilhada, "geoms", [partilhada]))
        parte = max((g for g in partes if g.length > 0), key=lambda g: g.length, default=None)
        if parte is not None and (melhor is None or parte.length > melhor.length):
            melhor = parte
    if melhor is None:
        return None
    anel = LineString(poligono.exterior.coords)
    total = anel.length
    extremos = [anel.project(Point(melhor.coords[0])), anel.project(Point(melhor.coords[-1]))]
    for s in (max(extremos) + 0.30, min(extremos) - 0.30):
        posicao = _ponto_junto_a_parede(poligono, anel, s % total)
        if posicao and (proibido is None or not proibido.intersects(Point(posicao[0], posicao[1]))):
            return posicao
    return None


def _ponto_junto_a_parede(poligono: Polygon, anel: LineString, s: float):
    """(x, y, rotação) junto à parede na posição s do anel, ou None se cair fora da divisão."""
    total = anel.length
    p = anel.interpolate(s)
    q = anel.interpolate(min(s + 0.02, total))
    if q.distance(p) < 1e-6:
        q = anel.interpolate(max(s - 0.02, 0.0))
        tx, ty = _unitario(p.x - q.x, p.y - q.y)
    else:
        tx, ty = _unitario(q.x - p.x, q.y - p.y)
    nx, ny = -ty, tx
    if not poligono.contains(Point(p.x + nx * 0.05, p.y + ny * 0.05)):
        nx, ny = ty, -tx
    x, y = p.x + nx * AFASTAMENTO_PAREDE_M, p.y + ny * AFASTAMENTO_PAREDE_M
    if not poligono.contains(Point(x, y)):
        return None
    return x, y, rotacao_para(nx, ny)


def _eh_lampada(tipo: str) -> bool:
    return str(tipo or "").startswith("lampada") or tipo == "luminaria"


def _eh_tomada(tipo: str) -> bool:
    return str(tipo or "").startswith("tomada")


def gerar_componentes(divisoes: list, portas: list, existentes: list) -> dict:
    """Componentes a criar em cada divisão que ainda não tem luzes nem tomadas.

    ``divisoes`` = [(nome, geometria shapely)]; ``portas`` = ``extrair_portas()["portas"]``
    (pode ser vazio); ``existentes`` = componentes do projeto (objetos com tipo, x, y).

    Devolve ``{"componentes": [{tipo, x, y, rotacao, potencia_w, rotulo, divisao}],
    "resumo": [{divisao, tipo_divisao, luzes, tomadas, interruptores}],
    "ignoradas": [{divisao, motivo}]}``.
    """
    validas = []
    for nome, geometria in divisoes:
        poligono = _poligono_principal(geometria)
        if poligono is not None and poligono.is_valid and poligono.area > 0.5:
            validas.append((nome, poligono))

    ja_preenchidas, interruptores = set(), {}
    for comp in existentes:
        nome = divisao_em(validas, comp.x or 0.0, comp.y or 0.0)
        if nome is None:
            continue
        if _eh_lampada(comp.tipo) or _eh_tomada(comp.tipo):
            ja_preenchidas.add(nome)
        elif str(comp.tipo or "").startswith("interruptor"):
            interruptores.setdefault(nome, []).append({"x": comp.x, "y": comp.y, "existente": True})

    a_preencher = [(n, p) for n, p in validas if n not in ja_preenchidas]
    nomes_a_preencher = {n for n, _ in a_preencher}

    # 1. Interruptores junto às portas (só para as divisões a preencher)
    for porta in portas:
        posicao = posicao_interruptor(porta, validas)
        if posicao is None or posicao[3] not in nomes_a_preencher:
            continue
        x, y, rotacao, nome = posicao
        lista = interruptores.setdefault(nome, [])
        if any(math.dist((x, y), (i["x"], i["y"])) < DISTANCIA_DUPLICADO_M for i in lista):
            continue
        lista.append({"x": x, "y": y, "rotacao": rotacao, "existente": False})

    zona_portas = _zona_das_portas(portas)
    novos, resumo = [], []
    for nome, poligono in a_preencher:
        tipo = tipo_de_divisao(nome)
        programa = _programa(tipo, poligono)

        # 2. Divisão interior sem interruptor (passagem aberta, porta de correr)
        lista = interruptores.setdefault(nome, [])
        if tipo != "exterior" and not lista:
            posicao = _interruptor_sem_porta(nome, poligono, validas, zona_portas)
            if posicao:
                lista.append({"x": posicao[0], "y": posicao[1], "rotacao": posicao[2], "existente": False})

        criados_aqui = [i for i in lista if not i["existente"]]
        if len(criados_aqui) >= 2 and len(criados_aqui) == len(lista):
            tipos = ["interruptor_paralelo"] + ["interruptor_intermediario"] * (len(lista) - 2) + ["interruptor_paralelo"]
        else:
            tipos = ["interruptor_simples"] * len(criados_aqui)
        for interruptor, tipo_int in zip(criados_aqui, tipos):
            novos.append({"tipo": tipo_int, "x": interruptor["x"], "y": interruptor["y"],
                          "rotacao": interruptor["rotacao"], "potencia_w": 0.0, "rotulo": None, "divisao": nome})

        comando = "a" if lista else None
        luzes = _pontos_de_luz(poligono, programa["luzes"])
        for x, y in luzes:
            novos.append({"tipo": "lampada_simples", "x": x, "y": y, "rotacao": 0.0,
                          "potencia_w": POTENCIA_PONTO_LUZ_W, "rotulo": comando, "divisao": nome})

        proibido = zona_portas
        if lista:
            zona_interruptores = unary_union([Point(i["x"], i["y"]).buffer(FOLGA_PORTA_M) for i in lista])
            proibido = zona_interruptores if proibido is None else proibido.union(zona_interruptores)
        arandelas = programa.get("arandelas", 0)
        itens = [("lampada_arandela", POTENCIA_PONTO_LUZ_W, comando)] * arandelas + programa["parede"]
        posicoes = _pontos_na_parede(poligono, len(itens), proibido)
        for (tipo_comp, potencia, rotulo), (x, y, rotacao) in zip(itens, posicoes):
            novos.append({"tipo": tipo_comp, "x": x, "y": y, "rotacao": rotacao,
                          "potencia_w": potencia, "rotulo": rotulo, "divisao": nome})

        colocados = list(zip(itens, posicoes))
        resumo.append({
            "divisao": nome,
            "tipo_divisao": tipo,
            "luzes": len(luzes) + sum(1 for (t, _, _), _ in colocados if _eh_lampada(t)),
            "tomadas": sum(1 for (t, _, _), _ in colocados if _eh_tomada(t)),
            "tomadas_previstas": len(programa["parede"]),
            "interruptores": len(criados_aqui),
        })

    ignoradas = [{"divisao": n, "motivo": "já tem luzes ou tomadas"} for n, _ in validas if n in ja_preenchidas]
    return {"componentes": novos, "resumo": resumo, "ignoradas": ignoradas}


# ─── Quadro automático ──────────────────────────────────────────────────────
# Preferência de divisões para o quadro geral: um sítio de passagem e acessível
# (nunca em casas de banho), o mais perto possível do centro de cargas.
PREFERENCIA_DIVISAO_QUADRO = ["corredor", "arrumos", "sala", "compartimento", "quarto", "cozinha", "lavandaria"]
POTENCIA_MAX_MONOFASICA_W = 13800.0  # habitações: monofásicas até 13,8 kVA (guia Voltimum, p. 11)


def centro_de_cargas(cargas: list, divisoes: list):
    """(x, y) médio das cargas pesado pela potência (mínimo 1 W cada); sem cargas,
    o centro das divisões interiores pesado pela área. ``cargas`` = [(x, y, potência)]."""
    if cargas:
        pesos = [max(p or 0.0, 1.0) for _, _, p in cargas]
        total = sum(pesos)
        return (sum(x * w for (x, _, _), w in zip(cargas, pesos)) / total,
                sum(y * w for (_, y, _), w in zip(cargas, pesos)) / total)
    interiores = [(n, _poligono_principal(g)) for n, g in divisoes if eh_interior(n)]
    interiores = [(n, p) for n, p in interiores if p is not None and p.area > 0]
    if not interiores:
        return None
    total = sum(p.area for _, p in interiores)
    return (sum(p.centroid.x * p.area for _, p in interiores) / total,
            sum(p.centroid.y * p.area for _, p in interiores) / total)


def _ponto_de_parede_mais_proximo(poligono: Polygon, alvo: tuple, proibido):
    """(x, y, rotação, distância) junto à parede da divisão, livre de cantos e vãos, mais perto do alvo."""
    anel = LineString(poligono.exterior.coords)
    total = anel.length
    if total <= 0:
        return None
    cantos = _vertices_de_canto(poligono, anel)
    ponto_alvo = Point(alvo)

    def distancia(a, b):
        d = abs(a - b) % total
        return min(d, total - d)

    melhor, s = None, 0.0
    while s < total:
        if all(distancia(s, c) >= CANTO_LIVRE_M for c in cantos):
            p = anel.interpolate(s)
            if proibido is None or not proibido.intersects(p):
                d = p.distance(ponto_alvo)
                if melhor is None or d < melhor[0]:
                    melhor = (d, s)
        s += 0.05
    if melhor is None:
        return None
    posicao = _ponto_junto_a_parede(poligono, anel, melhor[1])
    return None if posicao is None else (*posicao, melhor[0])


def posicao_quadro(divisoes: list, cargas: list, portas: list):
    """(x, y, rotação, divisão) para o quadro geral, ou None.

    Junto à parede de uma divisão de passagem (hall, corredor, entrada) e, se não
    houver, da primeira divisão interior pela ordem de ``PREFERENCIA_DIVISAO_QUADRO``,
    no ponto mais perto do centro de cargas, fora dos cantos e dos vãos das portas.
    """
    centro = centro_de_cargas(cargas, divisoes)
    if centro is None:
        return None
    proibido = _zona_das_portas(portas)
    for tipo in PREFERENCIA_DIVISAO_QUADRO:
        opcoes = []
        for nome, geometria in divisoes:
            poligono = _poligono_principal(geometria)
            if poligono is None or not eh_interior(nome) or tipo_de_divisao(nome) != tipo:
                continue
            posicao = _ponto_de_parede_mais_proximo(poligono, centro, proibido)
            if posicao is not None:
                opcoes.append((posicao[3], posicao[:3], nome))
        if opcoes:
            _, (x, y, rotacao), nome = min(opcoes, key=lambda o: o[0])
            return x, y, rotacao, nome
    return None


# ─── Eletrodutos automáticos ────────────────────────────────────────────────
PENALIDADE_ENTRE_DIVISOES = 1.4  # prefere ligar primeiro dentro da mesma divisão


def tracar_eletrodutos(quadros: list, componentes: list, conexoes: list, quadro_de: dict, divisoes: list) -> list:
    """Pares (origem_id, destino_id) de eletrodutos novos que ligam cada componente ao seu quadro.

    Árvore de custo mínimo (Prim) a partir de cada quadro, sobre os componentes
    desse quadro. O custo é a distância em linha reta, agravada quando o troço
    passa de uma divisão para outra, para os pontos de cada divisão ficarem
    ligados entre si e a divisão ligada ao resto por um só troço. Os eletrodutos
    que já existem contam: o que já está ligado ao quadro não volta a ser ligado.

    ``quadros`` e ``componentes`` = objetos com id, x, y; ``conexoes`` = objetos com
    origem_id e destino_id; ``quadro_de`` = {id do componente: id do quadro}.
    """
    pos = {c.id: (c.x or 0.0, c.y or 0.0) for c in list(quadros) + list(componentes)}
    divisao = {cid: divisao_em(divisoes, x, y) for cid, (x, y) in pos.items()}
    vizinhos = {cid: set() for cid in pos}
    for con in conexoes:
        if con.origem_id in vizinhos and con.destino_id in vizinhos:
            vizinhos[con.origem_id].add(con.destino_id)
            vizinhos[con.destino_id].add(con.origem_id)

    def custo(a, b):
        d = math.dist(pos[a], pos[b])
        mesma = divisao[a] is not None and divisao[a] == divisao[b]
        return d if mesma else d * PENALIDADE_ENTRE_DIVISOES

    ids_quadros = {q.id for q in quadros}
    novos = []
    for quadro in quadros:
        # O que já chega a este quadro pelos eletrodutos existentes (sem passar por outro quadro)
        arvore, pilha = {quadro.id}, [quadro.id]
        while pilha:
            for v in vizinhos[pilha.pop()]:
                if v not in arvore and v not in ids_quadros:
                    arvore.add(v)
                    pilha.append(v)
        pendentes = {c.id for c in componentes if quadro_de.get(c.id) == quadro.id and c.id not in arvore}
        # Prim: melhor ligação de cada pendente à árvore
        melhor = {p: min(((custo(p, t), t) for t in arvore), default=(math.inf, None)) for p in pendentes}
        while pendentes:
            p = min(pendentes, key=lambda k: melhor[k][0])
            _, t = melhor[p]
            novos.append((t, p))
            pendentes.discard(p)
            arvore.add(p)
            for q in pendentes:
                c = custo(q, p)
                if c < melhor[q][0]:
                    melhor[q] = (c, p)
    return novos
