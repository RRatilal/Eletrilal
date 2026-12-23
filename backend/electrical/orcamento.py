"""
Orçamento / lista de materiais do projeto.

Quantidades a partir do que está desenhado:
- aparelhagem e luminárias: um por componente (fita LED em metros);
- quadros, contador, disjuntores por calibre e número de polos, diferencial e
  DPS com os mesmos critérios do diagrama unifilar;
- condutores por secção: comprimento dos eletrodutos por onde passa cada
  circuito (caminho até ao quadro) × número de condutores, mais folga e um
  troço por ponto para descidas e ligações; sem eletrodutos, usa uma árvore em
  linha reta entre os pontos e o quadro e marca a quantidade como estimada;
- tubos: comprimento dos eletrodutos desenhados, por localização.

Os preços unitários não vêm daqui: o utilizador escreve-os no orçamento.
"""
import json
import math

FOLGA_CABOS = 0.10          # 10 % para curvas, emendas e desperdício
DESCIDA_POR_PONTO_M = 1.0   # por condutor: descida do teto/parede até ao ponto e ligação
FOLGA_TUBOS = 0.10
SECAO_PADRAO_MM2 = {"lighting": 1.5, "sockets": 2.5, "specific": 2.5}
DISJUNTOR_PADRAO_A = {"lighting": 10.0, "sockets": 16.0, "specific": 16.0}
POLOS = {"monofasico": "1P+N", "bifasico": "2P", "trifasico": "3P+N"}
CONDUTORES = {"monofasico": 3, "bifasico": 4, "trifasico": 5}  # fases + neutro + terra
ORDEM_CATEGORIAS = ["Aparelhagem", "Iluminação", "Comunicações", "Quadros e proteções", "Condutores", "Tubos e caixas"]


def _numero(valor):
    texto = f"{valor:.1f}".rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def _comprimento_conexao(conexao, pos):
    a, b = pos.get(conexao.origem_id), pos.get(conexao.destino_id)
    if a is None or b is None:
        return 0.0
    c1x, c1y = getattr(conexao, "c1_x", None), getattr(conexao, "c1_y", None)
    if c1x is None or c1y is None:
        return math.dist(a, b)
    # Curva quadrática (o mesmo ponto de controlo nos dois lados), por amostragem
    total, anterior = 0.0, a
    for i in range(1, 21):
        t = i / 20
        x = (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c1x + t ** 2 * b[0]
        y = (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c1y + t ** 2 * b[1]
        total += math.dist(anterior, (x, y))
        anterior = (x, y)
    return total


def _arvore_em_linha_reta(pontos):
    """Comprimento da árvore de custo mínimo (Prim) entre os pontos dados."""
    if len(pontos) < 2:
        return 0.0
    na_arvore = [pontos[0]]
    resto = list(pontos[1:])
    total = 0.0
    while resto:
        d, i = min((min(math.dist(p, q) for q in na_arvore), i) for i, p in enumerate(resto))
        total += d
        na_arvore.append(resto.pop(i))
    return total


def _comprimento_fita(componente):
    try:
        pontos = json.loads(componente.rotulo or "{}").get("pontos") or []
        return sum(math.dist((a["x"], a["y"]), (b["x"], b["y"])) for a, b in zip(pontos, pontos[1:]))
    except (TypeError, ValueError, KeyError, AttributeError):
        return 0.0


def calcular_orcamento(componentes, circuitos, conexoes, caminhos, tipo_de_circuito, nomes_tipo,
                       escolher_disjuntor_geral, escolher_diferencial, tipo_fase_do_quadro):
    """Lista de materiais: ``{"itens": [...], "notas": [...]}``.

    ``caminhos`` = {circuit_id: set(connection_id)} (caminho de cada circuito até
    ao quadro); ``tipo_de_circuito(componentes)`` devolve lighting/sockets/specific;
    as restantes funções vêm do unifilar para o orçamento coincidir com ele.
    """
    itens = {}
    estimados = set()

    def somar(chave, categoria, descricao, unidade, quantidade, estimado=False):
        item = itens.setdefault(chave, {
            "chave": chave, "categoria": categoria, "descricao": descricao,
            "unidade": unidade, "quantidade": 0.0, "estimado": False,
        })
        item["quantidade"] += quantidade
        if estimado:
            item["estimado"] = True
            estimados.add(chave)

    pos = {c.id: (c.x or 0.0, c.y or 0.0) for c in componentes}
    quadros = [c for c in componentes if c.tipo in ("quadro", "quadro_parcial")]

    # ─── Aparelhagem, luminárias, comunicações ────────────────────────────
    for c in componentes:
        tipo = str(c.tipo or "")
        nome = nomes_tipo.get(tipo, tipo.replace("_", " ").capitalize())
        if tipo in ("quadro", "quadro_parcial"):
            continue
        if tipo == "contador":
            somar("contador", "Quadros e proteções", "Contador de energia", "un", 1)
        elif tipo == "lampada_led_fita":
            somar("fita_led", "Iluminação", "Fita LED", "m", _comprimento_fita(c))
        elif tipo.startswith("lampada") or tipo == "luminaria":
            somar(f"luz:{tipo}", "Iluminação", f"Ponto de luz — {nome}", "un", 1)
        elif tipo.startswith(("tomada", "interruptor")):
            somar(f"ap:{tipo}", "Aparelhagem", nome, "un", 1)
            somar("caixa_aparelhagem", "Tubos e caixas", "Caixa de aparelhagem (embutir)", "un", 1)
        elif tipo in ("telefonia", "dados", "tv", "campainha", "camera"):
            somar(f"com:{tipo}", "Comunicações", nome, "un", 1)
        elif tipo.startswith(("caixa_passagem", "passagem")):
            somar("caixa_passagem", "Tubos e caixas", "Caixa de passagem / derivação", "un", 1)
        else:
            somar(f"outro:{tipo}", "Aparelhagem", nome, "un", 1)

    # ─── Quadros e proteções ──────────────────────────────────────────────
    por_circuito = {}
    for c in componentes:
        if c.circuit_id is not None:
            por_circuito.setdefault(c.circuit_id, []).append(c)
    resultados = {}
    for circ in circuitos:
        comps = por_circuito.get(circ.id, [])
        resultados[circ.id] = {"potencia_total_w": sum((c.potencia_w or 0.0) for c in comps)}
        tipo = tipo_de_circuito(comps)
        fase = circ.fase if circ.fase in POLOS else "monofasico"
        calibre = circ.disjuntor_amperagem or DISJUNTOR_PADRAO_A.get(tipo, 16.0)
        somar(f"dj:{POLOS[fase]}:{calibre:g}", "Quadros e proteções",
              f"Disjuntor {POLOS[fase]} {_numero(calibre)} A", "un", 1, estimado=not circ.disjuntor_amperagem)

    for quadro in quadros:
        try:
            config = json.loads(quadro.rotulo or "{}")
        except (TypeError, ValueError):
            config = {}
        nome = str(config.get("nome") or config.get("rotulo") or ("QP" if quadro.tipo == "quadro_parcial" else "QE"))
        n = sum(1 for c in circuitos if c.quadro_id == quadro.id)
        somar(f"quadro:{quadro.id}", "Quadros e proteções", f"Quadro de distribuição {nome} ({n} circuitos)", "un", 1)
        if config.get("incluir_dps", True):
            somar(f"dps:{tipo_fase_do_quadro(quadro)}", "Quadros e proteções",
                  f"Descarregador de sobretensões (DPS) {POLOS.get(tipo_fase_do_quadro(quadro), '3P+N')}", "un", 1)

    if circuitos:
        principal = next((q for q in quadros if q.tipo == "quadro"), quadros[0] if quadros else None)
        tipo_fase = tipo_fase_do_quadro(principal) if principal else "monofasico"
        geral = escolher_disjuntor_geral(circuitos, resultados)
        diferencial = escolher_diferencial(geral)
        somar("dg", "Quadros e proteções", f"Disjuntor geral {POLOS.get(tipo_fase, '1P+N')} {_numero(geral)} A", "un", 1)
        somar("dr", "Quadros e proteções",
              f"Interruptor diferencial {POLOS.get(tipo_fase, '1P+N')} {_numero(diferencial)} A 30 mA", "un", 1)

    # ─── Condutores ───────────────────────────────────────────────────────
    comprimento_por_conexao = {con.id: _comprimento_conexao(con, pos) for con in conexoes}
    for circ in circuitos:
        comps = por_circuito.get(circ.id, [])
        if not comps:
            continue
        tipo = tipo_de_circuito(comps)
        secao = circ.cabo_bitola_mm2 or SECAO_PADRAO_MM2.get(tipo, 2.5)
        n_condutores = CONDUTORES.get(circ.fase, 3)
        caminho = caminhos.get(circ.id) or set()
        horizontal = sum(comprimento_por_conexao.get(cid, 0.0) for cid in caminho)
        estimado = not circ.cabo_bitola_mm2
        if horizontal <= 0:
            quadro = next((q for q in quadros if q.id == circ.quadro_id), None)
            pontos = ([pos[quadro.id]] if quadro else []) + [pos[c.id] for c in comps]
            horizontal = _arvore_em_linha_reta(pontos)
            estimado = True
        metros = (horizontal * (1 + FOLGA_CABOS) + DESCIDA_POR_PONTO_M * len(comps)) * n_condutores
        somar(f"cabo:{secao:g}", "Condutores", f"Condutor H07V-U {_numero(secao)} mm²", "m", metros, estimado)

    # ─── Tubos ────────────────────────────────────────────────────────────
    for con in conexoes:
        local = getattr(con, "localizacao", None) or "teto_parede"
        if local == "subterraneo":
            somar("tubo:enterrado", "Tubos e caixas", "Tubo PEAD/ERFE enterrado", "m", comprimento_por_conexao[con.id] * (1 + FOLGA_TUBOS))
        else:
            somar("tubo:embutido", "Tubos e caixas", "Tubo VD/ERFE embutido (teto e paredes)", "m", comprimento_por_conexao[con.id] * (1 + FOLGA_TUBOS))

    lista = sorted(
        itens.values(),
        key=lambda i: (ORDEM_CATEGORIAS.index(i["categoria"]) if i["categoria"] in ORDEM_CATEGORIAS else 99, i["descricao"]),
    )
    for item in lista:
        item["quantidade"] = round(item["quantidade"], 1) if item["unidade"] == "m" else int(round(item["quantidade"]))
    notas = [
        "Condutores: comprimento dos eletrodutos até ao quadro × nº de condutores (fases, neutro e terra), "
        f"mais {int(FOLGA_CABOS * 100)} % de folga e {_numero(DESCIDA_POR_PONTO_M)} m por ponto para descidas e ligações.",
        "Proteções com os mesmos critérios do diagrama unifilar (disjuntor geral, diferencial de 30 mA e DPS por quadro).",
    ]
    if estimados:
        notas.append("As linhas marcadas como estimadas usam valores por omissão (circuitos por dimensionar ou sem eletrodutos): "
                     "dimensione os circuitos e trace os eletrodutos para quantidades mais exatas.")
    if not conexoes:
        notas.append("Ainda não há eletrodutos: os tubos não entram e os condutores são estimados em linha reta.")
    return {"itens": lista, "notas": notas}
