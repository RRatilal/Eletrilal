"""Símbolos vectoriais, formatação e legenda para o exportador PDF."""
import math

from reportlab.pdfbase.pdfmetrics import stringWidth

from pdf_utils import PRETO, cortar_texto as _cortar_texto

TIPOS_NOMES = {
    "tomada": "Tomada",
    "tomada_baixa": "Tomada baixa",
    "tomada_media": "Tomada média",
    "tomada_alta": "Tomada alta",
    "tomada_trifasica": "Tomada trifásica",
    "tomada_sensor": "Tomada com sensor",
    "tomada_dupla": "Tomada dupla",
    "tomada_tripla": "Tomada tripla",
    "interruptor": "Interruptor",
    "interruptor_simples": "Interruptor simples",
    "interruptor_duplo": "Interruptor duplo",
    "interruptor_triplo": "Interruptor triplo",
    "interruptor_intermediario": "Interruptor intermédio",
    "interruptor_paralelo": "Interruptor paralelo",
    "interruptor_dimmer": "Interruptor dimmer",
    "interruptor_pulsador": "Interruptor pulsador",
    "lampada": "Lâmpada",
    "lampada_simples": "Lâmpada simples",
    "lampada_arandela": "Lâmpada arandela",
    "lampada_spot": "Lâmpada spot",
    "lampada_tubular": "Lâmpada tubular",
    "lampada_led": "Lâmpada LED",
    "lampada_led_fita": "Fita LED",
    "lampada_pendente": "Lâmpada pendente",
    "lampada_jardim": "Lâmpada de jardim",
    "quadro": "Quadro Geral (QGBT)",
    "quadro_parcial": "Quadro Parcial (QP)",
    "contador": "Contador de energia",
    "caixa_passagem": "Caixa de passagem",
    "passagem_sobe": "Passagem sobe",
    "passagem_desce": "Passagem desce",
    "campainha": "Campainha",
    "camera": "Câmara",
    "telefonia": "Telefonia",
    "dados": "Dados",
    "tv": "Televisão",
}


def _tipo_nome(tipo):
    if tipo in TIPOS_NOMES:
        return TIPOS_NOMES[tipo]
    tipo = str(tipo or "Componente").replace("_", " ")
    return tipo[:1].upper() + tipo[1:]


def _numero(valor, casas=2, padrao="—"):
    if valor is None or valor == "":
        return padrao
    try:
        return f"{float(valor):.{casas}f}".replace(".", ",")
    except (TypeError, ValueError):
        return str(valor)


def _numero_curto(valor, padrao="—"):
    if valor is None or valor == "":
        return padrao
    try:
        numero = float(valor)
        if numero.is_integer():
            return str(int(numero))
        return f"{numero:.2f}".replace(".", ",")
    except (TypeError, ValueError):
        return str(valor)


def _posicao_limpa_rotulo(x, y, rad, tam_simbolo, tam_fonte, texto, is_interruptor, label_rects):
    """Encontra uma posição (lx, ly) em torno do componente sem sobreposição de rótulos."""
    fonte = "Helvetica-Bold" if is_interruptor else "Helvetica"
    largura = stringWidth(texto, fonte, tam_fonte)
    altura = tam_fonte

    def get_box(lx, ly):
        hw = largura / 2.0 + 1.5
        hh = altura / 2.0 + 1.0
        return (lx - hw, ly - hh, lx + hw, ly + hh)

    def colide(b1, b2):
        return not (b1[2] < b2[0] or b1[0] > b2[2] or b1[3] < b2[1] or b1[1] > b2[3])

    sin_a = math.sin(rad)
    cos_a = math.cos(rad)
    perp_x = cos_a
    perp_y = -sin_a

    base_dist = 1.8 if is_interruptor else 1.0
    tentativas = [
        (base_dist, 0.0),
        (base_dist, 10.0),
        (base_dist, -10.0),
        (base_dist + 0.8, 0.0),
        (base_dist + 0.8, 10.0),
        (base_dist + 0.8, -10.0),
        (base_dist, 20.0),
        (base_dist, -20.0),
        (base_dist + 1.5, 0.0),
    ]

    for d_mult, p_off in tentativas:
        dist = tam_simbolo * d_mult
        lx = x + dist * sin_a + p_off * perp_x
        ly = y + dist * cos_a + p_off * perp_y
        box = get_box(lx, ly)
        if not any(colide(box, b) for b in label_rects):
            label_rects.append(box)
            return lx, ly

    dist = tam_simbolo * base_dist
    lx = x + dist * sin_a
    ly = y + dist * cos_a
    box = get_box(lx, ly)
    label_rects.append(box)
    return lx, ly


def _desenhar_simbolo(canvas, tipo, x, y, tamanho=6, rotacao=0.0):
    """Símbolos compactos, monocromáticos e vectoriais para planta/legenda.

    Cada subtipo de lâmpada e interruptor tem uma representação distinta,
    baseada nas convenções IEC 60617 / NBR 5444. Suporta rotação em graus.
    """
    tipo = str(tipo or "").lower()
    s = tamanho
    canvas.saveState()
    canvas.translate(x, y)
    if rotacao:
        try:
            canvas.rotate(-float(rotacao))
        except (TypeError, ValueError):
            pass

    # Avançar símbolos de parede (tomadas, interruptores) para o interior da divisão
    if tipo.startswith("tomada") or tipo.startswith("interruptor"):
        canvas.translate(0, s * 0.45)

    x, y = 0.0, 0.0
    canvas.setStrokeColor(PRETO)
    canvas.setFillColor(PRETO)
    canvas.setLineWidth(0.25)

    # ── Lâmpadas ──────────────────────────────────────────────────────────
    if tipo == "lampada_spot":
        # Spot: círculo com ponto preenchido no centro
        canvas.circle(x, y, s * 0.72, stroke=1, fill=0)
        canvas.circle(x, y, s * 0.22, stroke=0, fill=1)
    elif tipo == "lampada_arandela":
        # Arandela: meia-lua (parede) com X
        canvas.arc(x - s * 0.72, y - s * 0.72, x + s * 0.72, y + s * 0.72, -90, 180)
        canvas.line(x, y - s * 0.72, x, y + s * 0.72)
        canvas.line(x - s * 0.35, y - s * 0.35, x + s * 0.35, y + s * 0.35)
        canvas.line(x - s * 0.35, y + s * 0.35, x + s * 0.35, y - s * 0.35)
    elif tipo == "lampada_tubular":
        # Tubular/fluorescente: rectângulo estreito
        canvas.rect(x - s * 0.9, y - s * 0.28, s * 1.8, s * 0.56, stroke=1, fill=0)
        canvas.line(x - s * 0.5, y - s * 0.28, x - s * 0.5, y + s * 0.28)
        canvas.line(x + s * 0.5, y - s * 0.28, x + s * 0.5, y + s * 0.28)
    elif tipo == "lampada_led":
        # LED: círculo com X + marca "LED" (pequeno triângulo)
        canvas.circle(x, y, s * 0.72, stroke=1, fill=0)
        canvas.line(x - s * 0.5, y - s * 0.5, x + s * 0.5, y + s * 0.5)
        canvas.line(x - s * 0.5, y + s * 0.5, x + s * 0.5, y - s * 0.5)
        # Pequeno triângulo no canto superior direito
        path = canvas.beginPath()
        path.moveTo(x + s * 0.45, y + s * 0.72)
        path.lineTo(x + s * 0.72, y + s * 0.72)
        path.lineTo(x + s * 0.72, y + s * 0.45)
        path.close()
        canvas.drawPath(path, stroke=0, fill=1)
    elif tipo == "lampada_led_fita":
        # Fita LED: linha ondulada
        canvas.circle(x, y, s * 0.72, stroke=1, fill=0)
        path = canvas.beginPath()
        path.moveTo(x - s * 0.5, y)
        path.curveTo(x - s * 0.25, y + s * 0.35, x, y - s * 0.35, x + s * 0.25, y + s * 0.2)
        path.lineTo(x + s * 0.5, y)
        canvas.drawPath(path, stroke=1, fill=0)
    elif tipo == "lampada_pendente":
        # Pendente: círculo com X + linha vertical para baixo
        canvas.circle(x, y, s * 0.55, stroke=1, fill=0)
        canvas.line(x - s * 0.38, y - s * 0.38, x + s * 0.38, y + s * 0.38)
        canvas.line(x - s * 0.38, y + s * 0.38, x + s * 0.38, y - s * 0.38)
        canvas.line(x, y - s * 0.55, x, y - s * 0.88)
        canvas.line(x - s * 0.18, y - s * 0.88, x + s * 0.18, y - s * 0.88)
    elif tipo == "lampada_jardim":
        # Jardim: círculo com X + estaca (linha para baixo com base)
        canvas.circle(x, y + s * 0.15, s * 0.55, stroke=1, fill=0)
        canvas.line(x - s * 0.38, y + s * 0.15 - s * 0.38, x + s * 0.38, y + s * 0.15 + s * 0.38)
        canvas.line(x - s * 0.38, y + s * 0.15 + s * 0.38, x + s * 0.38, y + s * 0.15 - s * 0.38)
        canvas.line(x, y - s * 0.4, x, y - s * 0.85)
        canvas.line(x - s * 0.25, y - s * 0.85, x + s * 0.25, y - s * 0.85)
    elif tipo.startswith("lampada") or tipo in ("luminaria", "luminária"):
        # Genérica / simples: círculo com X (NBR 5444)
        canvas.circle(x, y, s * 0.72, stroke=1, fill=0)
        canvas.line(x - s * 0.5, y - s * 0.5, x + s * 0.5, y + s * 0.5)
        canvas.line(x - s * 0.5, y + s * 0.5, x + s * 0.5, y - s * 0.5)

    # ── Interruptores (0° = Haste a -Y / Círculo a +Y) ───────────────────
    elif tipo.startswith("interruptor"):
        # Haste conectando à parede (para baixo)
        canvas.line(0, -s, 0, -s * 0.15)
        cy = s * 0.3
        cr = s * 0.45
        if tipo == "interruptor_paralelo" or tipo == "three_way":
            # Three-way: círculo totalmente preenchido (●)
            canvas.circle(0, cy, cr, stroke=1, fill=1)
        elif tipo == "interruptor_intermediario" or tipo == "four_way":
            # Four-way: círculo meio preenchido (◐)
            canvas.circle(0, cy, cr, stroke=1, fill=0)
            path_meio = canvas.beginPath()
            path_meio.arc(0 - cr, cy - cr, 0 + cr, cy + cr, 90, 180)
            path_meio.close()
            canvas.drawPath(path_meio, stroke=0, fill=1)
        elif tipo == "interruptor_duplo":
            canvas.circle(0, cy, cr, stroke=1, fill=0)
            canvas.line(-s * 0.2, cy + cr, -s * 0.2, cy + cr + s * 0.3)
            canvas.line(s * 0.2, cy + cr, s * 0.2, cy + cr + s * 0.3)
        elif tipo == "interruptor_triplo":
            canvas.circle(0, cy, cr, stroke=1, fill=0)
            canvas.line(-s * 0.3, cy + cr, -s * 0.3, cy + cr + s * 0.3)
            canvas.line(0, cy + cr, 0, cy + cr + s * 0.35)
            canvas.line(s * 0.3, cy + cr, s * 0.3, cy + cr + s * 0.3)
        elif tipo == "interruptor_dimmer":
            canvas.circle(0, cy, cr, stroke=1, fill=0)
            canvas.arc(-cr, cy - cr, cr, cy + cr, 45, 180)
        elif tipo == "interruptor_pulsador":
            canvas.circle(0, cy, cr, stroke=1, fill=0)
            canvas.circle(0, cy, cr * 0.35, stroke=0, fill=1)
        else:
            # Simples / genérico: círculo vazado (○)
            canvas.circle(0, cy, cr, stroke=1, fill=0)

    # ── Tomadas (0° = Haste a -Y / Triângulo apontando a +Y) ─────────────
    elif tipo.startswith("tomada"):
        if "dupla" in tipo or "tripla" in tipo:
            canvas.line(0, -s, 0, -s * 0.3)
            # Dois triângulos em série ao longo do eixo Y
            for dy in (-s * 0.3, s * 0.15):
                path = canvas.beginPath()
                path.moveTo(-s * 0.4, dy)
                path.lineTo(0, dy + s * 0.45)
                path.lineTo(s * 0.4, dy)
                path.close()
                canvas.drawPath(path, stroke=1, fill=0)
        else:
            canvas.line(0, -s, 0, -s * 0.2)
            path = canvas.beginPath()
            path.moveTo(-s * 0.5, -s * 0.2)
            path.lineTo(0, s * 0.6)
            path.lineTo(s * 0.5, -s * 0.2)
            path.close()

            if "alta" in tipo:
                # Tomada alta: triângulo totalmente preenchido (▲)
                canvas.drawPath(path, stroke=1, fill=1)
            elif "media" in tipo or "média" in tipo:
                # Tomada média: triângulo meio preenchido (metade esquerda)
                canvas.drawPath(path, stroke=1, fill=0)
                path_meio = canvas.beginPath()
                path_meio.moveTo(-s * 0.5, -s * 0.2)
                path_meio.lineTo(0, s * 0.6)
                path_meio.lineTo(0, -s * 0.2)
                path_meio.close()
                canvas.drawPath(path_meio, stroke=0, fill=1)
            else:
                # Tomada baixa / simples / trifásica: triângulo vazado (△)
                canvas.drawPath(path, stroke=1, fill=0)
                if "trifasica" in tipo or "trifásica" in tipo:
                    canvas.setFont("Helvetica-Bold", max(3.5, s * 0.5))
                    canvas.drawCentredString(0, -s * 0.05, "3")

    # ── Outros tipos ──────────────────────────────────────────────────────
    elif tipo == "quadro":
        canvas.rect(x - s, y - s * 0.72, 2 * s, 1.44 * s, stroke=1, fill=0)
        canvas.line(x - s * 0.7, y, x + s * 0.7, y)
    elif tipo == "contador":
        canvas.rect(x - s, y - s * 0.72, 2 * s, 1.44 * s, stroke=1, fill=0)
        canvas.setFont("Helvetica-Bold", max(3.0, s * 0.62))
        canvas.drawCentredString(x, y - s * 0.22, "kWh")
    elif "campainha" in tipo:
        canvas.arc(x - s, y - s * 0.5, x + s, y + s, 0, 180)
        canvas.circle(x, y - s * 0.15, s * 0.14, stroke=1, fill=1)
    elif "camera" in tipo:
        path = canvas.beginPath()
        path.moveTo(x, y + s)
        path.lineTo(x + s, y + s * 0.2)
        path.lineTo(x + s * 0.62, y - s)
        path.lineTo(x - s * 0.62, y - s)
        path.lineTo(x - s, y + s * 0.2)
        path.close()
        canvas.drawPath(path, stroke=1, fill=0)
    elif tipo in ("telefonia", "dados", "tv"):
        path = canvas.beginPath()
        path.moveTo(x, y + s)
        path.lineTo(x + s, y - s)
        path.lineTo(x - s, y - s)
        path.close()
        canvas.drawPath(path, stroke=1, fill=0)
        canvas.setFont("Helvetica-Bold", max(4, s))
        canvas.drawCentredString(x, y - s * 0.55, {"telefonia": "T", "dados": "D", "tv": "V"}.get(tipo, ""))
    elif "passagem" in tipo:
        canvas.rect(x - s * 0.72, y - s * 0.72, 1.44 * s, 1.44 * s, stroke=1, fill=0)
        canvas.line(x - s * 0.62, y - s * 0.62, x + s * 0.62, y + s * 0.62)
        canvas.line(x - s * 0.62, y + s * 0.62, x + s * 0.62, y - s * 0.62)
    else:
        canvas.circle(x, y, s * 0.65, stroke=1, fill=0)
        canvas.line(x - s * 0.45, y, x + s * 0.45, y)
        canvas.line(x, y - s * 0.45, x, y + s * 0.45)
    canvas.restoreState()


def _desenhar_legenda(canvas, x, y_top, largura, tipos):
    """Desenha todos os tipos usados, distribuindo-os por duas colunas."""
    colunas = 2 if len(tipos) > 13 else 1
    itens_por_coluna = max(1, math.ceil(len(tipos) / colunas))
    altura = 35 + itens_por_coluna * 13
    canvas.setStrokeColor(PRETO)
    canvas.rect(x, y_top - altura, largura, altura, stroke=1, fill=0)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(x + 8, y_top - 14, "LEGENDA")
    largura_coluna = largura / colunas
    canvas.setFont("Helvetica", 5.7)
    for indice, tipo in enumerate(tipos):
        coluna = indice // itens_por_coluna
        linha = indice % itens_por_coluna
        item_x = x + coluna * largura_coluna
        item_y = y_top - 29 - linha * 13
        _desenhar_simbolo(canvas, tipo, item_x + 9, item_y + 1, tamanho=5)
        nome = _tipo_nome(tipo)
        limite_texto = largura_coluna - 23
        texto = _cortar_texto(nome, limite_texto, tamanho=5.7)
        canvas.drawString(item_x + 18, item_y - 1, texto)
    if not tipos:
        canvas.setFont("Helvetica-Oblique", 6)
        canvas.drawString(x + 8, y_top - 30, "Sem componentes")
