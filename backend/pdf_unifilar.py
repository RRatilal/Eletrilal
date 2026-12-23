"""Desenho vectorial do diagrama unifilar do projeto elétrico."""
import json
import math

from reportlab.pdfbase.pdfmetrics import stringWidth

from electrical.calculator import TABLE_IZ_B1_2COND, TABLE_IZ_B1_3COND
from pdf_utils import (
    CINZA,
    PRETO,
    cortar_texto as _cortar,
    fases_validas as _fases_validas,
    numeros_de_circuito,
    texto_fase as _texto_fase,
    valor as _valor,
)

DISJUNTORES_GERAIS_PADRAO = (16, 20, 25, 32, 40, 50, 63, 80, 100, 125)
DIFERENCIAIS_PADRAO = (25, 40, 63, 80, 100, 125)
# Configuração por omissão do DPS (polos · Uc · Imax) consoante a alimentação.
DPS_POR_TIPO_FASE = {
    "monofasico": ("1P+N", "275V", "45kA"),
    "bifasico": ("2P", "275V", "45kA"),
    "trifasico": ("3P+N", "275V", "45kA"),
}


def _numero_fases(fase, fases=None):
    return max(1, min(3, len(_fases_validas(fase, fases))))


def _nome_quadro(quadro):
    """Obtém o nome legível do quadro sem imprimir o JSON de configuração."""
    rotulo = _valor(quadro, "rotulo")
    if isinstance(rotulo, str):
        texto = rotulo.strip()
        if texto.startswith("{"):
            try:
                dados = json.loads(texto)
                if isinstance(dados, dict):
                    return str(dados.get("nome") or dados.get("rotulo") or "").strip()
            except (TypeError, ValueError):
                return ""
        return texto
    return str(rotulo or "").strip()


def _texto_numero(valor, padrao="—"):
    if valor is None or valor == "":
        return padrao
    try:
        n = float(valor)
        return str(int(n)) if n.is_integer() else f"{n:g}"
    except (TypeError, ValueError):
        return str(valor)


def _desenhar_disjuntor_vertical(canvas, x, y, amperagem):
    """Disjuntor compacto com arco, como no esquema de referência.

    O símbolo não tem terminais pendurados abaixo do círculo: esses terminais
    estendiam-se ~8 pt para baixo do centro e colidiam com o rótulo de
    amperagem da linha seguinte (o texto "10 A" duplicado/sobreposto).

    Geometria garantida para o espaçamento mínimo (14 pt): a amperagem fica
    apenas acima do próprio círculo (baseline 6.5 pt acima do centro), e o
    círculo não ocupa espaço abaixo que atinja a linha seguinte.
    """
    raio = 5.0
    canvas.circle(x, y, raio, stroke=1, fill=0)
    canvas.line(x - raio, y, x + raio, y)
    canvas.setFont("Helvetica", 6)
    canvas.drawCentredString(x, y + 6.5, f"{_texto_numero(amperagem)} A")


def _desenhar_ramificacao(canvas, x_bus, y, circuito, resultado, escala=1.0, numero=None):
    fase_raw = _valor(circuito, "fase")
    fases_raw = _valor(circuito, "fases")
    fase = _texto_fase(fase_raw, fases_raw)
    n_fases = _numero_fases(fase_raw, fases_raw)
    amperagem = _valor(resultado, "disjuntor_recomendado_a") or _valor(circuito, "disjuntor_amperagem")
    cabo = _valor(resultado, "cabo_recomendado_mm2") or _valor(circuito, "cabo_bitola_mm2")
    if numero is None:
        numero = _valor(circuito, "numero")
    nome = _valor(circuito, "nome", "Circuito")
    nome = _cortar(nome, 90, tamanho=7)

    # Condutor horizontal até ao disjuntor.
    canvas.setLineWidth(0.8)
    canvas.line(x_bus, y, x_bus + 58, y)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(x_bus + 38, y + 4, fase)
    _desenhar_disjuntor_vertical(canvas, x_bus + 66, y + 1, amperagem)

    # Identificação e secção do cabo na MESMA linha (à direita do nome), para
    # que circuitos consecutivos não se sobreponham verticalmente.
    x_texto = x_bus + 84
    canvas.line(x_bus + 73, y, x_texto - 4, y)
    canvas.setFont("Helvetica", 7)
    texto_circuito = _valor(circuito, "rotulo_unifilar") or f"CIRC {_texto_numero(numero)} - {nome}"
    cabo_texto = _texto_numero(cabo)
    texto_cabo = f"{n_fases}#{cabo_texto}({cabo_texto})mm²"
    canvas.drawString(x_texto, y + 3, texto_circuito)
    canvas.drawString(
        x_texto + stringWidth(texto_circuito, "Helvetica", 7) + 8,
        y + 3,
        texto_cabo,
    )


def _desenhar_dps(canvas, x, y, dps_texto=None, tipo_fase="trifasico"):
    canvas.setLineWidth(0.7)
    canvas.rect(x - 4, y - 10, 8, 20, stroke=1, fill=0)
    canvas.line(x - 3, y + 5, x + 3, y - 4)
    canvas.line(x - 3, y - 4, x + 3, y - 4)
    canvas.line(x, y - 10, x, y - 17)
    canvas.line(x - 5, y - 17, x + 5, y - 17)
    canvas.setFont("Helvetica", 6)
    canvas.drawString(x + 8, y + 4, "DPS")
    partes = [p for p in str(dps_texto or "").split() if p][:3]
    if not partes:
        partes = list(DPS_POR_TIPO_FASE.get(tipo_fase, DPS_POR_TIPO_FASE["trifasico"]))
    for idx, linha in enumerate(partes):
        canvas.drawString(x + 8, y - 4 - idx * 8, _cortar(linha, 45, tamanho=6))


def _altura_quadro(n_circuitos, espacamento):
    """Altura (em pt) da caixa de um quadro para mostrar todos os circuitos.

    A reserva de 90 pt cobre o nome do quadro, as margens do barramento e
    os offsets do primeiro/último circuito; o resto é o espaçamento vertical
    entre circuitos consecutivos.
    """
    if n_circuitos <= 0:
        return 150.0
    return max(150.0, (n_circuitos - 1) * espacamento + 90.0)


def _escolher_espacamento(contagens, altura_disponivel):
    """Maior espaçamento (20→14 pt) que permite desenhar todos os quadros numa página.

    Devolve ``None`` quando nem o espaçamento mínimo cabe — nesse caso o
    diagrama é repartido por várias páginas.
    """
    for espacamento in (20.0, 18.0, 16.0, 14.0):
        if sum(_altura_quadro(n, espacamento) for n in contagens) <= altura_disponivel:
            return espacamento
    return None


def _dados_quadro(quadro):
    """Configuração do quadro guardada em JSON no ``rotulo`` (ou ``{}``)."""
    rotulo = _valor(quadro, "rotulo")
    if isinstance(rotulo, str) and rotulo.strip().startswith("{"):
        try:
            dados = json.loads(rotulo)
            return dados if isinstance(dados, dict) else {}
        except (TypeError, ValueError):
            pass
    return {}


def _tipo_fase_de(quadro):
    tipo = _dados_quadro(quadro).get("tipo_fase")
    return tipo if tipo in ("monofasico", "bifasico", "trifasico") else "trifasico"


def _tipo_fase_quadro_principal(quadros):
    if not quadros:
        return "trifasico"
    return _tipo_fase_de(next((item for item in quadros if _valor(item, "tipo") == "quadro"), quadros[0]))


def _texto_alimentacao_cabecalho(tipo_fase):
    if tipo_fase == "monofasico":
        return "Alimentação: 1P+N+PE ~ 220V 50Hz"
    if tipo_fase == "bifasico":
        return "Alimentação: 2P+PE ~ 380V 50Hz"
    return "Alimentação: 3P+N+PE ~ 380V/220V 50Hz"


def _fator_simultaneidade(n_circuitos):
    """Fator de diversidade nominal (RDF) da IEC 61439-1 pelo número de circuitos.

    2–3 circuitos: 0,9 · 4–5: 0,8 · 6–9: 0,7 · 10 ou mais: 0,6 (1 circuito: 1,0).
    Aproximação genérica — o valor final do disjuntor geral deve ser validado
    face à potência contratada.
    """
    if n_circuitos >= 10:
        return 0.6
    if n_circuitos >= 6:
        return 0.7
    if n_circuitos >= 4:
        return 0.8
    if n_circuitos >= 2:
        return 0.9
    return 1.0


def _escolher_disjuntor_geral(circuitos, resultados, disjuntor_geral=None):
    if disjuntor_geral is not None and float(disjuntor_geral) > 0:
        return float(disjuntor_geral)
    if not circuitos:
        return 32.0

    maior_circuito = 0.0
    circuitos_com_carga = 0
    potencia_por_fase = {"L1": 0.0, "L2": 0.0, "L3": 0.0}
    for c in circuitos:
        res = resultados.get(_valor(c, "id"), {})
        if not isinstance(res, dict):
            res = {}
        dj = float(_valor(res, "disjuntor_recomendado_a", 0) or _valor(c, "disjuntor_amperagem", 0) or 0)
        if dj > maior_circuito:
            maior_circuito = dj
        potencia = float(_valor(res, "potencia_total_w", 0) or 0)
        if potencia > 0:
            circuitos_com_carga += 1
            fases = _fases_validas(_valor(c, "fase"), _valor(c, "fases"))
            quota = potencia / len(fases)
            for f in fases:
                potencia_por_fase[f] += quota

    corrente_carga = max(potencia_por_fase.values()) / (220.0 * 0.95)
    corrente_carga *= _fator_simultaneidade(circuitos_com_carga)
    requisito = max(corrente_carga, maior_circuito)
    if requisito <= 0:
        return 32.0
    for rating in DISJUNTORES_GERAIS_PADRAO:
        if rating >= requisito:
            return float(rating)
    return float(DISJUNTORES_GERAIS_PADRAO[-1])


def _escolher_diferencial(disjuntor_geral, diferencial=None):
    if diferencial is not None and float(diferencial) > 0:
        return float(diferencial)
    minimo = max(40.0, float(disjuntor_geral or 32.0))
    for rating in DIFERENCIAIS_PADRAO:
        if rating >= minimo:
            return float(rating)
    return float(DIFERENCIAIS_PADRAO[-1])


def _escolher_cabo_alimentacao(disjuntor_geral, tipo_fase="trifasico", cabo_alimentacao=None):
    if cabo_alimentacao:
        return str(cabo_alimentacao).strip()
    n_cond = 1 if tipo_fase == "monofasico" else 2 if tipo_fase == "bifasico" else 3
    sec_txt = _texto_numero(_secao_alimentacao(disjuntor_geral, n_cond))
    return f"{n_cond}#{sec_txt}({sec_txt})"


def _secao_alimentacao(disjuntor, n_cond):
    """Menor secção (≥ 6 mm²) cuja Iz (método B1) excede o calibre do disjuntor."""
    tabela = TABLE_IZ_B1_3COND if n_cond == 3 else TABLE_IZ_B1_2COND
    for secao, iz in tabela:
        if secao >= 6.0 and iz > float(disjuntor or 32.0):
            return secao
    return tabela[-1][0]


def _adicionar_alimentacoes_parciais(quadros, grupos, resultados):
    """Acrescenta ao quadro pai um ramal de alimentação para cada quadro parcial.

    O disjuntor do ramal é escolhido pela carga do quadro parcial (com o mesmo
    fator de simultaneidade do disjuntor geral) e o cabo pela mesma regra do
    cabo de alimentação geral.
    """
    for quadro in quadros:
        quadro_id = _valor(quadro, "id")
        pai = _dados_quadro(quadro).get("quadro_pai_id")
        if pai is None or pai == quadro_id or pai not in grupos:
            continue
        tipo_fase = _tipo_fase_de(quadro)
        n_fases = 1 if tipo_fase == "monofasico" else 2 if tipo_fase == "bifasico" else 3
        disjuntor = _escolher_disjuntor_geral(grupos.get(quadro_id, []), resultados)
        nome = _nome_quadro(quadro) or "Quadro parcial"
        chave = f"alimentacao-{quadro_id}"
        grupos[pai].append({
            "id": chave,
            "nome": f"Alimentação {nome}",
            "rotulo_unifilar": f"ALIM. {nome}",
            "fase": tipo_fase,
            "fases": ["L1", "L2", "L3"][:n_fases],
        })
        resultados[chave] = {
            "disjuntor_recomendado_a": disjuntor,
            "cabo_recomendado_mm2": _secao_alimentacao(disjuntor, n_fases),
        }


def _desenhar_cabecalho_unifilar(canvas, largura_desenho, margem, altura_pagina, nome_projeto, tipo_fase="trifasico"):
    canvas.setFont("Helvetica-Bold", 12)
    canvas.drawString(margem, altura_pagina - margem, "DIAGRAMA UNIFILAR")
    canvas.setFont("Helvetica", 7)
    canvas.drawRightString(largura_desenho - margem, altura_pagina - margem, _cortar(nome_projeto, 180, tamanho=7))
    canvas.drawString(margem, altura_pagina - margem - 14, _texto_alimentacao_cabecalho(tipo_fase))


def _desenhar_caixa_quadro(canvas, quadro, grupo, x_caixa, x_bus, caixa_top, caixa_bottom, resultados, sufixo_nome=None, numeros=None):
    barramento_top = caixa_top - 24
    barramento_bottom = caixa_bottom + 20
    nome_quadro = _nome_quadro(quadro) or (
        "QGBT" if _valor(quadro, "tipo") == "quadro" else "Quadro parcial"
    )
    if sufixo_nome:
        nome_quadro = f"{nome_quadro}{sufixo_nome}"
    canvas.setFont("Helvetica", 8)
    canvas.drawString(x_caixa, caixa_top + 8, _cortar(nome_quadro, 130, tamanho=8))
    canvas.rect(x_caixa, caixa_bottom, x_bus - x_caixa + 42, caixa_top - caixa_bottom, stroke=1, fill=0)
    canvas.setLineWidth(1.1)
    canvas.line(x_bus, barramento_top, x_bus, barramento_bottom)
    canvas.setLineWidth(0.8)

    grupo = list(grupo or [])
    if grupo:
        n = len(grupo)
        # A caixa recebida já é dimensionada pelo número de circuitos, por isso
        # o espaçamento cabe sempre (>= 14 pt); o clamp é só por segurança.
        espacamento = min(38.0, max(14.0, (caixa_top - caixa_bottom - 66.0) / max(n - 1, 1)))
        for indice, circuito in enumerate(grupo):
            y = barramento_top - 14 - indice * espacamento
            if y < barramento_bottom + 8:
                break
            resultado = resultados.get(_valor(circuito, "id"), {})
            if not isinstance(resultado, dict):
                resultado = {}
            _desenhar_ramificacao(
                canvas, x_bus, y, circuito, resultado,
                numero=(numeros or {}).get(_valor(circuito, "id")),
            )
    else:
        canvas.setFont("Helvetica", 7)
        canvas.drawString(x_bus + 12, (barramento_top + barramento_bottom) / 2, "Sem circuitos")


def _desenhar_alimentacao(canvas, x_caixa, x_bus, y_top, disjuntor_geral, diferencial, cabo_alimentacao="3#6(6)", dps_texto=None, tipo_fase="trifasico"):
    y_alimentacao = y_top - 154
    canvas.setLineWidth(0.8)
    canvas.line(x_caixa - 42, y_alimentacao, x_caixa + 25, y_alimentacao)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(x_caixa - 41, y_alimentacao + 9, _cortar(cabo_alimentacao, 58, tamanho=8))
    canvas.drawString(x_caixa + 25, y_alimentacao + 12, f"{_texto_numero(disjuntor_geral)} A")
    canvas.circle(x_caixa + 38, y_alimentacao, 10, stroke=1, fill=0)
    canvas.line(x_caixa + 30, y_alimentacao, x_caixa + 46, y_alimentacao)
    canvas.circle(x_caixa + 31, y_alimentacao - 10, 1.5, stroke=1, fill=0)
    canvas.circle(x_caixa + 45, y_alimentacao - 10, 1.5, stroke=1, fill=0)
    canvas.line(x_caixa + 48, y_alimentacao, x_caixa + 70, y_alimentacao)
    canvas.rect(x_caixa + 70, y_alimentacao - 10, 21, 20, stroke=1, fill=0)
    canvas.setFont("Helvetica", 6)
    canvas.drawCentredString(x_caixa + 80.5, y_alimentacao + 3, f"{_texto_numero(diferencial)} A")
    canvas.drawCentredString(x_caixa + 80.5, y_alimentacao - 5, "DR")
    canvas.line(x_caixa + 91, y_alimentacao, x_bus, y_alimentacao)
    _desenhar_dps(canvas, x_caixa + 64, y_alimentacao - 38, dps_texto=dps_texto, tipo_fase=tipo_fase)


def desenhar_diagrama_unifilar(
    canvas,
    largura_pagina,
    altura_pagina,
    circuitos,
    resultados=None,
    nome_projeto="Projeto",
    quadros=None,
    disjuntor_geral=None,
    diferencial=None,
    cabo_alimentacao=None,
    dps_texto=None,
):
    """Desenha todos os quadros, cada um com o seu barramento e circuitos.

    Cada caixa é dimensionada pelo número de circuitos do quadro, para que
    nenhum circuito fique omitido. Se nem com espaçamento mínimo todos os
    quadros couberem numa página, são repartidos por várias páginas — e
    quadros extensos são divididos em continuações entre páginas.
    Devolve o número de páginas usadas.
    """
    circuitos = list(circuitos or [])
    resultados = dict(resultados or {})
    quadros = list(quadros or [])
    if not quadros:
        quadros = [{"id": None, "tipo": "quadro", "rotulo": "QGBT"}]
    grupos = {_valor(q, "id"): [] for q in quadros}
    sem_quadro = []
    for circuito in circuitos:
        qid = _valor(circuito, "quadro_id")
        if qid in grupos:
            grupos[qid].append(circuito)
        else:
            sem_quadro.append(circuito)
    if sem_quadro:
        grupos.setdefault(None, []).extend(sem_quadro)
        if not any(_valor(q, "id") is None for q in quadros):
            quadros.append({"id": None, "tipo": "quadro", "rotulo": "Sem quadro atribuído"})

    margem = 40
    # Permite ao exportador reservar uma coluna lateral para a tabela.
    largura_desenho = float(largura_pagina)
    if largura_desenho > 700:
        largura_desenho = min(largura_desenho, 650.0)

    x_caixa = margem + 38
    x_bus = x_caixa + 176
    y_top_pagina = altura_pagina - 78
    y_bottom = margem + 38
    altura_disponivel = y_top_pagina - y_bottom

    tipo_fase_principal = _tipo_fase_quadro_principal(quadros)
    numeros = numeros_de_circuito(circuitos)
    disjuntor_geral = _escolher_disjuntor_geral(circuitos, resultados, disjuntor_geral)
    diferencial = _escolher_diferencial(disjuntor_geral, diferencial)
    cabo_alim_texto = _escolher_cabo_alimentacao(disjuntor_geral, tipo_fase_principal, cabo_alimentacao)

    _adicionar_alimentacoes_parciais(quadros, grupos, resultados)
    contagens = [len(grupos.get(_valor(q, "id"), [])) for q in quadros]

    # ─── Espaçamento global e repartição por páginas ──────────────────────
    espacamento = _escolher_espacamento(contagens, altura_disponivel)
    paginas = []
    if espacamento is not None:
        paginas.append([
            (i, grupos.get(_valor(quadros[i], "id"), []), None)
            for i in range(len(quadros))
        ])
    else:
        espacamento = 14.0
        max_por_pagina = max(1, int((altura_disponivel - 90.0) // espacamento) + 1)
        blocos = []
        for i in range(len(quadros)):
            grupo = grupos.get(_valor(quadros[i], "id"), [])
            if len(grupo) <= max_por_pagina:
                blocos.append((i, grupo, None))
            else:
                total_partes = math.ceil(len(grupo) / max_por_pagina)
                for parte in range(total_partes):
                    inicio = parte * max_por_pagina
                    fim = inicio + max_por_pagina
                    blocos.append((i, grupo[inicio:fim], f" ({parte + 1}/{total_partes})"))

        pagina_atual = []
        resto = altura_disponivel
        for bloco in blocos:
            necessidade = _altura_quadro(len(bloco[1]), espacamento)
            if pagina_atual and necessidade > resto:
                paginas.append(pagina_atual)
                pagina_atual = []
                resto = altura_disponivel
            pagina_atual.append(bloco)
            resto -= necessidade
        if pagina_atual:
            paginas.append(pagina_atual)

    for indice_pagina, blocos_pagina in enumerate(paginas):
        if indice_pagina > 0:
            canvas.showPage()
        canvas.saveState()
        canvas.setStrokeColor(PRETO)
        canvas.setFillColor(PRETO)
        canvas.setLineWidth(0.8)

        y_top = altura_pagina - 78
        _desenhar_cabecalho_unifilar(
            canvas, largura_desenho, margem, altura_pagina, nome_projeto, tipo_fase=tipo_fase_principal
        )

        # Altura de cada caixa: necessidade mínima + folga proporcional ao
        # número de circuitos, para aproveitar o espaço da página.
        soma_n = sum(len(b[1]) for b in blocos_pagina)
        soma_min = sum(_altura_quadro(len(b[1]), espacamento) for b in blocos_pagina)
        folga = max(0.0, altura_disponivel - soma_min)

        y_caixa_top = y_top
        for i, grupo_bloco, sufixo_nome in blocos_pagina:
            n = len(grupo_bloco)
            altura_caixa = _altura_quadro(n, espacamento)
            if soma_n > 0:
                altura_caixa += folga * (n / soma_n)
            caixa_bottom = max(y_bottom, y_caixa_top - altura_caixa + 24)
            _desenhar_caixa_quadro(
                canvas, quadros[i], grupo_bloco,
                x_caixa, x_bus, y_caixa_top, caixa_bottom, resultados,
                sufixo_nome=sufixo_nome, numeros=numeros,
            )
            y_caixa_top = y_caixa_top - altura_caixa

        # A alimentação principal fica associada ao primeiro quadro, normalmente o QGBT.
        if indice_pagina == 0:
            _desenhar_alimentacao(
                canvas, x_caixa, x_bus, y_top, disjuntor_geral, diferencial,
                cabo_alimentacao=cabo_alim_texto, dps_texto=dps_texto,
                tipo_fase=tipo_fase_principal,
            )

        canvas.setFont("Helvetica", 6)
        canvas.setFillColor(CINZA)
        canvas.drawString(margem, margem + 10, "Esquema simplificado — valores aproximados; validar pelo técnico responsável.")
        canvas.drawRightString(largura_desenho - margem, margem + 10, "Electrilal")
        canvas.setFillColor(PRETO)
        canvas.restoreState()

    return len(paginas)
