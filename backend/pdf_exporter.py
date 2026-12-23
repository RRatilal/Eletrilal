"""Gerador vectorial de folhas PDF para projetos elétricos Electrilal.

A planta é desenhada diretamente no canvas do ReportLab: não há captura do
canvas web nem imagens raster. As tabelas são usadas apenas para informação
estruturada e todos os elementos gráficos permanecem vectoriais.
"""
import json
import math

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, A3, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas as PdfCanvas

from pdf_symbols import (
    _desenhar_legenda,
    _desenhar_simbolo,
    _numero_curto,
    _posicao_limpa_rotulo,
    _tipo_nome,
)
from pdf_tables import _desenhar_carimbo, _desenhar_tabela_circuitos_completa
from pdf_unifilar import desenhar_diagrama_unifilar
from pdf_utils import CINZA, PRETO, valor as _valor, cortar_texto as _cortar_texto

ESCALAS_NORMALIZADAS = (25, 50, 75, 100, 150, 200)
# 1 metro = 1000 mm; convertido para pontos a 72 pt/polegada (≈ 2834,65 pt).
PONTOS_POR_METRO_1_1 = 1000.0 * 72.0 / 25.4


def _parse_scale(valor):
    if valor is None or str(valor).strip() == "":
        return None
    texto = str(valor).lower().replace(" ", "")
    if texto.startswith("1:"):
        texto = texto[2:]
    try:
        denominador = float(texto.replace(",", "."))
    except ValueError as erro:
        raise ValueError("A escala deve estar no formato 1:50.") from erro
    if not math.isfinite(denominador) or denominador <= 0:
        raise ValueError("O denominador da escala deve ser maior que zero.")
    return denominador


def _geometrias_room(rooms):
    resultado = []
    for room in rooms or []:
        try:
            geo = json.loads(_valor(room, "poligono_geojson", "{}"))
            coords = geo.get("coordinates", [[]])[0]
            pontos = [(float(p[0]), float(p[1])) for p in coords if len(p) >= 2]
            if len(pontos) >= 2:
                resultado.append((room, pontos))
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return resultado


# Folga à volta da zona do projeto quando a planta é enquadrada nela (m).
MARGEM_ZONA_PROJETO_M = 1.5


def _bounds_zona_projeto(componentes, rooms):
    """Limites dos componentes e divisões (a zona com projeto elétrico), com folga."""
    xs = [float(_valor(c, "x", 0) or 0) for c in componentes or []]
    ys = [float(_valor(c, "y", 0) or 0) for c in componentes or []]
    for _, pontos in _geometrias_room(rooms):
        xs.extend(x for x, _ in pontos)
        ys.extend(y for _, y in pontos)
    if not xs:
        return None
    m = MARGEM_ZONA_PROJETO_M
    return min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m


def _bounds(geometria, componentes, rooms, enquadrar=False):
    if enquadrar:
        zona = _bounds_zona_projeto(componentes, rooms)
        if zona is not None:
            return zona
    xs, ys = [], []
    geometria = geometria or {}
    for linha in geometria.get("linhas", []):
        xs.extend([linha.get("x1", 0), linha.get("x2", 0)])
        ys.extend([linha.get("y1", 0), linha.get("y2", 0)])
    for poli in geometria.get("polilinhas", []):
        for ponto in poli.get("pontos", []):
            xs.append(ponto.get("x", 0))
            ys.append(ponto.get("y", 0))
    for circulo in geometria.get("circulos", []):
        raio = abs(circulo.get("raio", 0))
        xs.extend([circulo.get("cx", 0) - raio, circulo.get("cx", 0) + raio])
        ys.extend([circulo.get("cy", 0) - raio, circulo.get("cy", 0) + raio])
    for componente in componentes or []:
        xs.append(float(_valor(componente, "x", 0) or 0))
        ys.append(float(_valor(componente, "y", 0) or 0))
    for _, pontos in _geometrias_room(rooms):
        for x, y in pontos:
            xs.append(x)
            ys.append(y)
    if not xs:
        return -1.0, -1.0, 1.0, 1.0
    return min(xs), min(ys), max(xs), max(ys)


def _transformacao(geometria, componentes, rooms, area_x, area_y, area_w, area_h, denominador=None, enquadrar=False):
    xmin, ymin, xmax, ymax = _bounds(geometria, componentes, rooms, enquadrar)
    largura = max(xmax - xmin, 0.01)
    altura = max(ymax - ymin, 0.01)
    margem = 8
    limite = min((area_w - 2 * margem) / largura, (area_h - 2 * margem) / altura)
    if denominador:
        escala = PONTOS_POR_METRO_1_1 / denominador
        escala = min(escala, limite) if limite > 0 else escala
    else:
        escala = limite
    desenho_w = largura * escala
    desenho_h = altura * escala
    origem_x = area_x + (area_w - desenho_w) / 2 - xmin * escala
    origem_y = area_y + (area_h - desenho_h) / 2 - ymin * escala

    def ponto(x, y):
        return origem_x + float(x) * escala, origem_y + float(y) * escala

    return ponto, escala, (xmin, ymin, xmax, ymax), limite


def _escala_auto(limite):
    if limite <= 0:
        return None, "ajuste"
    # A maior escala normalizada que cabe na área usa melhor o espaço disponível.
    possiveis = [d for d in ESCALAS_NORMALIZADAS if PONTOS_POR_METRO_1_1 / d <= limite]
    if possiveis:
        denominador = min(possiveis)
        return denominador, f"1:{denominador}"
    return None, f"ajuste (1:{PONTOS_POR_METRO_1_1 / limite:.0f})"


def _desenhar_planta(canvas, geometria, componentes, conexoes, rooms, area_x, area_y, area_w, area_h, denominador, enquadrar=False, anotacoes=None):
    ponto, escala, limites, limite = _transformacao(
        geometria, componentes, rooms, area_x, area_y, area_w, area_h, denominador, enquadrar
    )
    # A planta pode exceder a moldura quando é enquadrada na zona do projeto:
    # tudo o que fica fora da área da planta é recortado.
    canvas.saveState()
    recorte = canvas.beginPath()
    recorte.rect(area_x, area_y, area_w, area_h)
    canvas.clipPath(recorte, stroke=0, fill=0)
    canvas.setStrokeColor(PRETO)
    canvas.setLineWidth(0.35)
    geometria = geometria or {}

    for linha in geometria.get("linhas", []):
        canvas.line(*ponto(linha.get("x1", 0), linha.get("y1", 0)), *ponto(linha.get("x2", 0), linha.get("y2", 0)))
    for poli in geometria.get("polilinhas", []):
        pontos = poli.get("pontos", [])
        if len(pontos) < 2:
            continue
        canvas.saveState()
        canvas.setLineWidth(0.45)
        canvas.setDash(1.5, 1.5) if not poli.get("fechada") else canvas.setDash()
        for a, b in zip(pontos, pontos[1:]):
            canvas.line(*ponto(a.get("x", 0), a.get("y", 0)), *ponto(b.get("x", 0), b.get("y", 0)))
        if poli.get("fechada"):
            canvas.line(*ponto(pontos[-1].get("x", 0), pontos[-1].get("y", 0)), *ponto(pontos[0].get("x", 0), pontos[0].get("y", 0)))
        canvas.restoreState()
    for circulo in geometria.get("circulos", []):
        cx, cy = ponto(circulo.get("cx", 0), circulo.get("cy", 0))
        canvas.circle(cx, cy, max(0.25, abs(circulo.get("raio", 0)) * escala), stroke=1, fill=0)

    # Divisões ficam em linha tracejada para não competir com as paredes DXF.
    for room, poligono in _geometrias_room(rooms):
        canvas.saveState()
        canvas.setDash(2, 2)
        canvas.setLineWidth(0.3)
        for a, b in zip(poligono, poligono[1:]):
            canvas.line(*ponto(*a), *ponto(*b))
        if len(poligono) > 2:
            canvas.line(*ponto(*poligono[-1]), *ponto(*poligono[0]))
        canvas.restoreState()
        nome = _valor(room, "nome")
        if nome:
            cx = sum(p[0] for p in poligono) / len(poligono)
            cy = sum(p[1] for p in poligono) / len(poligono)
            tx, ty = ponto(cx, cy)
            canvas.setFont("Helvetica", 4.5)
            canvas.setFillColor(CINZA)
            canvas.drawCentredString(tx, ty, _cortar_texto(nome, 90, tamanho=4.5))
            canvas.setFillColor(PRETO)

    # Tamanho dos símbolos proporcional à escala: um símbolo elétrico real
    # ocupa ~18cm; clamped entre 2.5pt (legível) e 6pt (não sobrepõe).
    tam_simbolo = max(2.5, min(7, 0.28 * escala))
    tam_fonte = max(3.0, min(4.5, tam_simbolo * 0.82))

    comp_por_id = {_valor(c, "id"): c for c in componentes or []}
    for conexao in conexoes or []:
        origem = comp_por_id.get(_valor(conexao, "origem_id"))
        destino = comp_por_id.get(_valor(conexao, "destino_id"))
        if not origem or not destino:
            continue
        x1, y1 = ponto(_valor(origem, "x", 0), _valor(origem, "y", 0))
        x2, y2 = ponto(_valor(destino, "x", 0), _valor(destino, "y", 0))
        canvas.saveState()
        canvas.setLineWidth(max(0.25, min(0.55, 0.04 * escala)))
        c1x, c1y = _valor(conexao, "c1_x"), _valor(conexao, "c1_y")
        if c1x is not None and c1y is not None:
            cx, cy = ponto(c1x, c1y)
            path = canvas.beginPath()
            path.moveTo(x1, y1)
            path.curveTo(cx, cy, cx, cy, x2, y2)
            canvas.drawPath(path, stroke=1, fill=0)
        else:
            canvas.line(x1, y1, x2, y2)
        canvas.restoreState()

    label_rects = []
    for componente in componentes or []:
        x, y = ponto(_valor(componente, "x", 0), _valor(componente, "y", 0))
        tipo = _valor(componente, "tipo", "")
        rotacao = _valor(componente, "rotacao", 0.0)
        _desenhar_simbolo(canvas, tipo, x, y, tamanho=tam_simbolo, rotacao=rotacao)

        # Lâmpadas e interruptores mostram as letras dos comandos (ex: "a", "a, b", "1a").
        # Outros tipos (tomadas, caixas, fitas LED, JSONs) não exibem rótulo na planta.
        is_lampada = str(tipo).startswith("lampada") or tipo in ("lampada", "luminaria")
        is_interruptor = str(tipo).startswith("interruptor")
        if (is_lampada or is_interruptor) and tipo != "lampada_led_fita":
            rotulo = str(_valor(componente, "rotulo") or "").strip()
            if not rotulo or rotulo == tipo:
                if tipo == "interruptor_duplo":
                    rotulo = "a, b"
                elif tipo == "interruptor_triplo":
                    rotulo = "a, b, c"
                elif is_interruptor:
                    rotulo = "a"
            if rotulo and not rotulo.startswith(("{", "[")) and len(rotulo) <= 16:
                texto_comando = rotulo.replace(",", ", ")
                rad = math.radians(float(rotacao or 0.0))
                font_sz = tam_fonte * (1.15 if is_interruptor else 1.0)
                
                # Encontrar posição limpa sem sobrepor outros rótulos de agrupamento
                label_x, label_y = _posicao_limpa_rotulo(
                    x, y, rad, tam_simbolo, font_sz, texto_comando, is_interruptor, label_rects
                )

                canvas.saveState()
                if is_interruptor:
                    canvas.setFont("Helvetica-Bold", font_sz)
                    
                    # Posição do centro da cabeça do interruptor
                    sym_x = x + (tam_simbolo * 0.75) * math.sin(rad)
                    sym_y = y + (tam_simbolo * 0.75) * math.cos(rad)
                    
                    dx = label_x - sym_x
                    dy = label_y - sym_y
                    dist_tot = math.sqrt(dx * dx + dy * dy)
                    
                    if dist_tot > 2.0:
                        ux = dx / dist_tot
                        uy = dy / dist_tot
                        
                        # Vetor normal (perpendicular) apontando para cima da linha
                        nx, ny = -uy, ux
                        if ny < 0 or (abs(ny) < 1e-4 and nx < 0):
                            nx, ny = -nx, -ny
                        
                        r_sym = tam_simbolo * 0.45
                        start_x = sym_x + ux * r_sym
                        start_y = sym_y + uy * r_sym
                        
                        largura_t = stringWidth(_cortar_texto(texto_comando, 48, tamanho=font_sz), "Helvetica-Bold", font_sz)
                        end_x = label_x + ux * (largura_t / 2.0 + 1.0)
                        end_y = label_y + uy * (largura_t / 2.0 + 1.0)
                        
                        # Desenhar linha de chamada simples vinda do interruptor (sem setinha/triângulo)
                        canvas.setStrokeColor(PRETO)
                        canvas.setLineWidth(0.4)
                        canvas.line(start_x, start_y, end_x, end_y)
                        
                        # Posição do texto diretamente por cima da linha
                        text_x = label_x + nx * 2.5
                        text_y = label_y + ny * 2.5
                        canvas.drawCentredString(text_x, text_y, _cortar_texto(texto_comando, 48, tamanho=font_sz))
                    else:
                        canvas.drawCentredString(label_x, label_y + 2.5, _cortar_texto(texto_comando, 48, tamanho=font_sz))
                else:
                    canvas.setFont("Helvetica", font_sz)
                    canvas.drawCentredString(label_x, label_y - 1.5, _cortar_texto(texto_comando, 48, tamanho=font_sz))
                canvas.restoreState()
    _desenhar_anotacoes(canvas, anotacoes, ponto, escala)
    canvas.restoreState()  # fim do recorte à área da planta
    return escala, limite


COR_ANOTACAO = HexColor("#0369a1")


def _formatar_metros(valor):
    return f"{valor:.2f}".replace(".", ",") + " m"


def _desenhar_anotacoes(canvas, anotacoes, ponto, escala):
    """Cotas (linha com traços nas pontas e a medida a meio) e textos livres da planta."""
    for anotacao in anotacoes or []:
        tipo = _valor(anotacao, "tipo")
        dados = _valor(anotacao, "dados") or {}
        try:
            if tipo == "cota":
                x1, y1 = ponto(dados["x1"], dados["y1"])
                x2, y2 = ponto(dados["x2"], dados["y2"])
                comprimento_m = math.dist((dados["x1"], dados["y1"]), (dados["x2"], dados["y2"]))
            elif tipo == "texto":
                x, y = ponto(dados["x"], dados["y"])
                texto = str(dados.get("texto") or "")
                tamanho = max(4.0, float(dados.get("tamanho") or 0.25) * escala)
            else:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        canvas.saveState()
        canvas.setStrokeColor(COR_ANOTACAO)
        canvas.setFillColor(COR_ANOTACAO)
        if tipo == "cota":
            canvas.setLineWidth(0.35)
            canvas.line(x1, y1, x2, y2)
            angulo = math.atan2(y2 - y1, x2 - x1)
            # traço oblíquo a 45° nas pontas (cota de arquitetura)
            dx, dy = 2.2 * math.cos(angulo + math.pi / 4), 2.2 * math.sin(angulo + math.pi / 4)
            for px, py in ((x1, y1), (x2, y2)):
                canvas.line(px - dx, py - dy, px + dx, py + dy)
            graus = math.degrees(angulo)
            if graus > 90 or graus <= -90:
                graus += 180
            canvas.translate((x1 + x2) / 2, (y1 + y2) / 2)
            canvas.rotate(graus)
            canvas.setFont("Helvetica", 5.5)
            canvas.drawCentredString(0, 1.6, _formatar_metros(comprimento_m))
        else:
            canvas.setFont("Helvetica", tamanho)
            for i, linha in enumerate(texto.splitlines() or [""]):
                canvas.drawString(x, y - tamanho * (i + 1), linha)
        canvas.restoreState()


def _tamanho_pagina(formato):
    return landscape(A3 if str(formato).upper() == "A3" else A4)


def gerar_pdf_projeto(caminho_saida, projeto, geometria=None, componentes=None, circuitos=None, conexoes=None, rooms=None, resultados=None, config=None, quadros=None, anotacoes=None):
    """Gera o PDF completo e devolve o caminho do ficheiro criado.

    ``resultados`` é um dicionário indexado por ``circuit_id`` com o retorno
    normalizado do dimensionamento. Os objetos recebidos podem ser ORM ou dicts.
    """
    config = dict(config or {})
    largura, altura = _tamanho_pagina(config.get("formato", "A4"))
    nome = config.get("nome_projeto") or _valor(projeto, "nome", "Projeto")
    componentes = list(componentes or [])
    circuitos = list(circuitos or [])
    conexoes = list(conexoes or [])
    rooms = list(rooms or [])
    tipos = sorted({_valor(c, "tipo", "componente") for c in componentes}, key=lambda t: _tipo_nome(t).lower())

    canvas = PdfCanvas(caminho_saida, pagesize=(largura, altura))
    margem = 18
    canvas.setTitle(f"{nome} — Projeto elétrico")
    canvas.setStrokeColor(PRETO)
    canvas.setFillColor(PRETO)
    canvas.setLineWidth(0.8)
    canvas.rect(margem, margem, largura - 2 * margem, altura - 2 * margem, stroke=1, fill=0)

    canvas.setFont("Helvetica-Bold", 12)
    canvas.drawString(margem + 12, altura - margem - 19, "PROJETO ELÉTRICO")
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(largura - margem - 12, altura - margem - 18, _cortar_texto(nome, largura - 2 * margem - 24, tamanho=8))
    canvas.setLineWidth(0.35)
    canvas.line(margem + 12, altura - margem - 29, largura - margem - 12, altura - margem - 29)

    carimbo_w = min(300, largura * 0.32)
    carimbo_h = 58
    carimbo_x = largura - margem - carimbo_w
    carimbo_y = margem + 2
    planta_x = margem + 155
    planta_y = carimbo_y + carimbo_h + 84
    planta_w = max(100, largura - margem - carimbo_w - planta_x - 18)
    planta_h = max(120, altura - margem - planta_y - 42)
    legenda_y = altura - margem - 45
    _desenhar_legenda(canvas, margem + 10, legenda_y, 132, tipos)

    # Determinar escala automática a partir da área real, antes de desenhar.
    # Por omissão a planta é enquadrada na zona com componentes/divisões: DXFs de
    # arquitetura trazem muitas vezes outras vistas (cobertura, implantação).
    enquadrar = bool(config.get("enquadrar_zona_projeto", True))
    _, _, _, limite = _transformacao(geometria or {}, componentes, rooms, planta_x, planta_y, planta_w, planta_h, enquadrar=enquadrar)
    manual = _parse_scale(config.get("escala_manual"))
    denominador = manual
    if denominador is None:
        denominador, escala_texto = _escala_auto(limite)
    else:
        escala_real = PONTOS_POR_METRO_1_1 / denominador
        if limite > 0 and escala_real > limite:
            denominador_real = PONTOS_POR_METRO_1_1 / limite
            escala_texto = f"ajuste (1:{denominador_real:.0f})"
        else:
            escala_texto = f"1:{_numero_curto(denominador)}"
    _desenhar_planta(canvas, geometria, componentes, conexoes, rooms, planta_x, planta_y, planta_w, planta_h, denominador, enquadrar, anotacoes)
    canvas.setLineWidth(0.45)
    canvas.rect(planta_x, planta_y, planta_w, planta_h, stroke=1, fill=0)
    canvas.setFont("Helvetica", 6)
    canvas.drawString(planta_x + 5, planta_y + planta_h - 10, f"PLANTA — escala {escala_texto}")

    # A tabela completa pertence à folha do diagrama unifilar. A página da
    # planta fica reservada ao desenho, legenda, notas e carimbo.

    # Painel de informação rápida à direita, mantendo o carimbo limpo.
    painel_x = largura - margem - carimbo_w
    painel_y = carimbo_y + carimbo_h + 32
    painel_h = max(80, altura - painel_y - margem - 45)
    canvas.rect(painel_x, painel_y, carimbo_w, painel_h, stroke=1, fill=0)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(painel_x + 8, painel_y + painel_h - 14, "QUADRO / NOTAS")
    canvas.setFont("Helvetica", 6.5)
    linhas = [
        f"Circuitos: {len(circuitos)}",
        f"Componentes: {len(componentes)}",
        f"Conexões: {len(conexoes)}",
        "",
        "Diagrama unifilar na folha seguinte." if config.get("incluir_unifilar", True) else "Diagrama unifilar não incluído.",
        "",
        "Dimensionamento aproximado; validar",
        "por técnico responsável antes da execução.",
    ]
    yy = painel_y + painel_h - 28
    for linha in linhas:
        canvas.drawString(painel_x + 8, yy, linha)
        yy -= 10

    _desenhar_carimbo(canvas, carimbo_x, carimbo_y, carimbo_w, carimbo_h, {**config, "nome_projeto": nome}, escala_texto)
    canvas.setFont("Helvetica", 5.5)
    canvas.drawString(margem + 10, margem + 9, "Electrilal — exportação vectorial monocromática")

    if config.get("incluir_unifilar", True):
        canvas.showPage()
        paginas_diagrama = desenhar_diagrama_unifilar(
            canvas, largura, altura, circuitos, resultados, nome,
            quadros=quadros,
            disjuntor_geral=config.get("disjuntor_geral_a"),
            diferencial=config.get("diferencial_a"),
            cabo_alimentacao=config.get("cabo_alimentacao"),
            dps_texto=config.get("dps_texto"),
        )
        if paginas_diagrama and paginas_diagrama > 1:
            # Diagrama ocupou várias páginas: a tabela completa vai para uma
            # folha dedicada para não sobrepor o último quadro.
            canvas.showPage()
            _desenhar_tabela_circuitos_completa(canvas, largura, altura, circuitos, resultados, nome)
        else:
            # A tabela tenta ocupar a mesma folha do unifilar, na coluna
            # direita. Se não couber, cria-se uma folha dedicada completa.
            coluna_esquerda = largura * 0.52
            coluna_direita_x = coluna_esquerda + 18
            coluna_direita_w = largura - coluna_direita_x - 36
            tabela_altura = _desenhar_tabela_circuitos_completa(
                canvas, largura, altura, circuitos, resultados, nome,
                y_top=altura - 55, titulo=True,
                x_left=coluna_direita_x, largura_max=coluna_direita_w,
            )
            if tabela_altura > altura - 55 - 36:
                canvas.showPage()
                _desenhar_tabela_circuitos_completa(canvas, largura, altura, circuitos, resultados, nome)

    canvas.save()
    return caminho_saida
