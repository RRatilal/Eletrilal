"""Tabelas QGBT, tabela completa de circuitos e carimbo para o exportador PDF."""
from datetime import date

from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Table, TableStyle, Paragraph

from pdf_symbols import _numero, _numero_curto
from pdf_utils import (
    CINZA_CLARO,
    PRETO,
    cortar_texto as _cortar_texto,
    nome_legivel as _nome_legivel,
    numeros_de_circuito,
    texto_fase as _fase,
    valor as _valor,
)


def _resultado_para_circuito(circuito, resultados):
    resultado = (resultados or {}).get(_valor(circuito, "id"), {})
    return resultado if isinstance(resultado, dict) else {}


def _quadro_nome_tabela(circuito):
    """Nome do quadro na tabela, sem vazar JSON de configuração."""
    return _nome_legivel(_valor(circuito, "quadro_nome")) or "—"


def _descricao_tabela(circuito, resultado):
    """Texto da coluna Descrição: nome do circuito ou erro real de cálculo.

    Avisos de dimensionamento (ex.: potência acima do recomendado) não
    substituem o nome do circuito — apenas falhas reais com a chave ``erro``
    são indicadas na tabela.
    """
    nome = str(_valor(circuito, "nome", "Circuito") or "Circuito").strip()
    if not isinstance(resultado, dict):
        return nome
    if resultado.get("erro"):
        return f"ERRO: {resultado['erro']}"
    return nome


def _estilo_tabela_qgbt():
    estilos = getSampleStyleSheet()
    estilo = ParagraphStyle("celula_pdf", parent=estilos["Normal"], fontName="Helvetica", fontSize=5.1, leading=6)
    estilo_cab = ParagraphStyle("cab_pdf", parent=estilo, fontName="Helvetica-Bold", alignment=1)
    return estilo, estilo_cab


def _criar_tabela_qgbt(dados, larguras):
    tabela = Table(dados, colWidths=larguras, repeatRows=1)
    tabela.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.35, PRETO),
        ("BACKGROUND", (0, 0), (-1, 0), CINZA_CLARO),
        ("ALIGN", (0, 1), (-2, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return tabela


def _desenhar_tabela_circuitos_completa(canvas, largura, altura, circuitos, resultados, nome, y_top=None, titulo=True, x_left=36, largura_max=None):
    """Desenha a tabela completa e devolve a altura ocupada."""
    margem = 36
    x_left = float(x_left)
    largura_disponivel = float(largura_max or (largura - x_left - margem))
    canvas.setStrokeColor(PRETO)
    canvas.setFillColor(PRETO)
    if y_top is None:
        y_top = altura - margem
    if titulo:
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(x_left, y_top, "TABELA COMPLETA DE CIRCUITOS")
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(x_left + largura_disponivel, y_top, _cortar_texto(nome, 180, tamanho=7))
        y_top -= 35

    estilo, estilo_cab = _estilo_tabela_qgbt()
    cabecalho = ["Nº", "Potência\\n(VA)", "Corrente\\n(A)", "Fase", "Disj.\\n(A)", "Cabo\\n(mm²)", "Comp.\\n(m)", "Queda\\n(%)", "Quadro", "Descrição"]
    dados = [[Paragraph(c.replace("\\n", "<br/>"), estilo_cab) for c in cabecalho]]
    numeros = numeros_de_circuito(circuitos)
    for indice, circuito in enumerate(circuitos or [], start=1):
        resultado = _resultado_para_circuito(circuito, resultados)
        cabo = resultado.get("cabo_recomendado_mm2", _valor(circuito, "cabo_bitola_mm2"))
        dados.append([
            _numero_curto(numeros.get(_valor(circuito, "id"), indice)),
            _numero_curto(resultado.get("potencia_total_w")),
            _numero(resultado.get("corrente_a"), 2),
            _fase(_valor(circuito, "fase"), _valor(circuito, "fases")),
            _numero_curto(resultado.get("disjuntor_recomendado_a", _valor(circuito, "disjuntor_amperagem"))),
            _numero_curto(cabo),
            _numero(resultado.get("comprimento_m"), 2),
            _numero(resultado.get("queda_tensao_pct"), 2),
            Paragraph(_cortar_texto(_quadro_nome_tabela(circuito), 54, tamanho=5.5), estilo),
            Paragraph(_cortar_texto(_descricao_tabela(circuito, resultado), 180, tamanho=5.5), estilo),
        ])

    larguras_base = [28, 55, 52, 58, 48, 52, 52, 52, 68, 180]
    fator = min(1.0, largura_disponivel / sum(larguras_base))
    larguras = [valor * fator for valor in larguras_base]
    tabela = _criar_tabela_qgbt(dados, larguras)
    tabela.wrapOn(canvas, largura_disponivel, altura - 2 * margem - 30)
    tabela.drawOn(canvas, x_left, y_top - tabela._height)
    if titulo:
        canvas.setFont("Helvetica", 6)
        canvas.drawString(x_left, margem, "Todos os circuitos incluídos — validar os valores pelo técnico responsável.")
    return tabela._height + (35 if titulo else 0)


def _desenhar_carimbo(canvas, x, y, largura, altura, config, escala_texto):
    """Carimbo técnico — layout: nome do projeto (topo), autor, notas, Data|Escala|Folha.

    Sem rectângulo próprio; as bordas externas coincidem com a margem da folha.
    Apenas linhas divisórias internas.
    """
    notas = str(config.get("notas") or "")
    barra_h = 18  # altura da barra inferior Data|Escala|Folha
    col_escala = largura * 0.55
    col_folha = largura * 0.78

    canvas.setLineWidth(0.5)
    # Bordas externas
    canvas.rect(x, y, largura, altura, stroke=1, fill=0)

    # Divisória horizontal entre conteúdo superior e barra inferior
    canvas.line(x, y + barra_h, x + largura, y + barra_h)

    # Divisórias verticais da barra inferior (3 células: Data | Escala | Folha)
    canvas.line(x + col_escala, y, x + col_escala, y + barra_h)
    canvas.line(x + col_folha, y, x + col_folha, y + barra_h)

    # ── Conteúdo superior: nome do projeto ──
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(x + 6, y + altura - 14,
                      _cortar_texto(config.get("nome_projeto") or "Projeto", largura - 12, tamanho=9))

    # ── Autor ──
    canvas.setFont("Helvetica", 7)
    canvas.drawString(x + 6, y + altura - 28,
                      _cortar_texto(f"Autor: {config.get('autor') or 'Electrilal'}", largura - 12, tamanho=7))

    # ── Notas (opcionais, entre autor e barra) ──
    if notas:
        canvas.setFont("Helvetica-Oblique", 5.5)
        canvas.drawString(x + 6, y + barra_h + 6,
                          _cortar_texto(notas, largura - 12, tamanho=5.5))

    # ── Barra inferior: Data | Escala | Folha ──
    canvas.setFont("Helvetica", 6.5)
    canvas.drawString(x + 5, y + 5,
                      f"Data: {config.get('data') or date.today().strftime('%d/%m/%Y')}")
    canvas.drawString(x + col_escala + 5, y + 5,
                      f"Escala: {escala_texto}")
    canvas.drawString(x + col_folha + 5, y + 5,
                      f"Folha: {config.get('numero_folha') or 1}")
