"""Desenho vectorial do diagrama unifilar do projeto elétrico."""
import json

from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth

from pdf_utils import valor as _valor, cortar_texto as _cortar

PRETO = colors.black
CINZA = colors.HexColor("#444444")


def _texto_fase(fase, fases=None):
    if isinstance(fases, str):
        try:
            import json
            fases = json.loads(fases)
        except (TypeError, ValueError):
            fases = None
    validas = [f for f in (fases or []) if f in ("L1", "L2", "L3")]
    if validas:
        return "-".join(validas)
    return {"monofasico": "L1", "bifasico": "L1-L2", "trifasico": "L1-L2-L3"}.get((fase or "monofasico").lower(), "—")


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


def _desenhar_ramificacao(canvas, x_bus, y, circuito, resultado, escala=1.0):
    fase = _texto_fase(_valor(circuito, "fase"), _valor(circuito, "fases"))
    amperagem = _valor(resultado, "disjuntor_recomendado_a") or _valor(circuito, "disjuntor_amperagem")
    cabo = _valor(resultado, "cabo_recomendado_mm2") or _valor(circuito, "cabo_bitola_mm2")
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
    texto_circuito = f"CIRC {_texto_numero(numero)} - {nome}"
    cabo_texto = _texto_numero(cabo)
    texto_cabo = f"1#{cabo_texto}({cabo_texto})mm²"
    canvas.drawString(x_texto, y + 3, texto_circuito)
    canvas.drawString(
        x_texto + stringWidth(texto_circuito, "Helvetica", 7) + 8,
        y + 3,
        texto_cabo,
    )


def _desenhar_dps(canvas, x, y):
    canvas.setLineWidth(0.7)
    canvas.rect(x - 4, y - 10, 8, 20, stroke=1, fill=0)
    canvas.line(x - 3, y + 5, x + 3, y - 4)
    canvas.line(x - 3, y - 4, x + 3, y - 4)
    canvas.line(x, y - 10, x, y - 17)
    canvas.line(x - 5, y - 17, x + 5, y - 17)
    canvas.setFont("Helvetica", 6)
    canvas.drawString(x + 8, y + 4, "DPS")
    canvas.drawString(x + 8, y - 4, "4x11")
    canvas.drawString(x + 8, y - 12, "275V")
    canvas.drawString(x + 8, y - 20, "45kA")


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


def _desenhar_cabecalho_unifilar(canvas, largura_desenho, margem, altura_pagina, nome_projeto):
    canvas.setFont("Helvetica-Bold", 12)
    canvas.drawString(margem, altura_pagina - margem, "DIAGRAMA UNIFILAR")
    canvas.setFont("Helvetica", 7)
    canvas.drawRightString(largura_desenho - margem, altura_pagina - margem, _cortar(nome_projeto, 180, tamanho=7))
    canvas.drawString(margem, altura_pagina - margem - 14, "Alimentação: 3P+N+PE ~ 400V/230V 50Hz")


def _desenhar_caixa_quadro(canvas, quadro, grupo, x_caixa, x_bus, caixa_top, caixa_bottom, resultados):
    barramento_top = caixa_top - 24
    barramento_bottom = caixa_bottom + 20
    nome_quadro = _nome_quadro(quadro) or (
        "QGBT" if _valor(quadro, "tipo") == "quadro" else "Quadro parcial"
    )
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
            _desenhar_ramificacao(canvas, x_bus, y, circuito, resultado)
    else:
        canvas.setFont("Helvetica", 7)
        canvas.drawString(x_bus + 12, (barramento_top + barramento_bottom) / 2, "Sem circuitos")


def _desenhar_alimentacao(canvas, x_caixa, x_bus, y_top, disjuntor_geral, diferencial):
    y_alimentacao = y_top - 154
    canvas.setLineWidth(0.8)
    canvas.line(x_caixa - 42, y_alimentacao, x_caixa + 25, y_alimentacao)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(x_caixa - 41, y_alimentacao + 9, "3#6(6)")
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
    _desenhar_dps(canvas, x_caixa + 64, y_alimentacao - 38)


def desenhar_diagrama_unifilar(canvas, largura_pagina, altura_pagina, circuitos, resultados=None, nome_projeto="Projeto", quadros=None, disjuntor_geral=32, diferencial=40):
    """Desenha todos os quadros, cada um com o seu barramento e circuitos.

    Cada caixa é dimensionada pelo número de circuitos do quadro, para que
    nenhum circuito fique omitido. Se nem com espaçamento mínimo todos os
    quadros couberem numa página, são repartidos por várias páginas.
    Devolve o número de páginas usadas.
    """
    circuitos = list(circuitos or [])
    resultados = resultados or {}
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

    # O disjuntor geral deve proteger a soma das cargas a jusante.
    # Se o cálculo não fornecer um valor, mantém-se 32 A como valor nominal.
    maior_circuito = max(
        (_valor(resultados.get(_valor(c, "id"), {}), "disjuntor_recomendado_a", 0) or 0)
        for c in circuitos
    ) if circuitos else 0
    disjuntor_geral = max(float(disjuntor_geral or 0), float(maior_circuito or 0)) or 32

    contagens = [len(grupos.get(_valor(q, "id"), [])) for q in quadros]

    # ─── Espaçamento global e repartição por páginas ──────────────────────
    espacamento = _escolher_espacamento(contagens, altura_disponivel)
    paginas = []
    if espacamento is not None:
        paginas.append(list(range(len(quadros))))
    else:
        espacamento = 14.0
        pagina_atual = []
        resto = altura_disponivel
        for i, n in enumerate(contagens):
            necessidade = _altura_quadro(n, espacamento)
            if pagina_atual and necessidade > resto:
                paginas.append(pagina_atual)
                pagina_atual = []
                resto = altura_disponivel
            pagina_atual.append(i)
            resto -= necessidade
        if pagina_atual:
            paginas.append(pagina_atual)

    canvas.saveState()
    canvas.setStrokeColor(PRETO)
    canvas.setFillColor(PRETO)
    canvas.setLineWidth(0.8)

    for indice_pagina, indices_quadros in enumerate(paginas):
        if indice_pagina > 0:
            canvas.showPage()
        y_top = altura_pagina - 78
        _desenhar_cabecalho_unifilar(canvas, largura_desenho, margem, altura_pagina, nome_projeto)

        # Altura de cada caixa: necessidade mínima + folga proporcional ao
        # número de circuitos, para aproveitar o espaço da página.
        soma_n = sum(contagens[i] for i in indices_quadros)
        soma_min = sum(_altura_quadro(contagens[i], espacamento) for i in indices_quadros)
        folga = max(0.0, altura_disponivel - soma_min)

        y_caixa_top = y_top
        for i in indices_quadros:
            n = contagens[i]
            altura_caixa = _altura_quadro(n, espacamento)
            if soma_n > 0:
                altura_caixa += folga * (n / soma_n)
            caixa_bottom = max(y_bottom, y_caixa_top - altura_caixa + 24)
            _desenhar_caixa_quadro(
                canvas, quadros[i], grupos.get(_valor(quadros[i], "id"), []),
                x_caixa, x_bus, y_caixa_top, caixa_bottom, resultados,
            )
            y_caixa_top = y_caixa_top - altura_caixa

        # A alimentação principal fica associada ao primeiro quadro, normalmente o QGBT.
        if indice_pagina == 0:
            _desenhar_alimentacao(canvas, x_caixa, x_bus, y_top, disjuntor_geral, diferencial)

        canvas.setFont("Helvetica", 6)
        canvas.setFillColor(CINZA)
        canvas.drawString(margem, margem + 10, "Esquema simplificado — valores aproximados; validar pelo técnico responsável.")
        canvas.drawRightString(largura_desenho - margem, margem + 10, "Electrilal")
        canvas.setFillColor(PRETO)

    canvas.restoreState()
    return len(paginas)
