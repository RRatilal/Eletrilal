import pytest

from pdf_exporter import _parse_scale
from pdf_tables import _resultado_para_circuito, _quadro_nome_tabela, _descricao_tabela
from pdf_unifilar import _altura_quadro, _escolher_espacamento, _desenhar_disjuntor_vertical
from pdf_utils import nome_legivel


class _CanvasFake:
    """Regista as chamadas de desenho para inspecionar a geometria."""

    def __init__(self):
        self.chamadas = []

    def circle(self, x, y, raio, stroke=1, fill=0):
        self.chamadas.append(("circle", x, y, raio))

    def line(self, x1, y1, x2, y2):
        self.chamadas.append(("line", x1, y1, x2, y2))

    def setFont(self, *args):
        self.chamadas.append(("setFont", args))

    def drawCentredString(self, x, y, texto):
        self.chamadas.append(("drawCentredString", x, y, texto))


def _geometria_disjuntor():
    """Devolve (topo_do_texto, fundo_do_circulo, espacamento_necessario)."""
    canvas = _CanvasFake()
    _desenhar_disjuntor_vertical(canvas, 100, 50, 10)
    circulo = next(c for c in canvas.chamadas if c[0] == "circle" and c[3] == 5.0)
    texto = next(c for c in canvas.chamadas if c[0] == "drawCentredString")
    raio = circulo[3]
    fonte = next(c[1][1] for c in canvas.chamadas if c[0] == "setFont")
    ascento = fonte * 0.718  # Helvetica
    topo_texto = texto[2] + ascento
    fundo_circulo = circulo[1] - raio
    return topo_texto - 50, fundo_circulo - 50, (topo_texto - 50) - (fundo_circulo - 50)


def test_disjuntor_amperagem_nao_sobrepoe_circulo_anterior():
    """A altura total da ramificação cabe no espaçamento mínimo (18 pt)."""
    _, _, necessidade = _geometria_disjuntor()
    assert necessidade <= 18.0


def test_disjuntor_rotulo_fica_acima_do_circulo():
    canvas = _CanvasFake()
    _desenhar_disjuntor_vertical(canvas, 100, 50, 16)
    circulo = next(c for c in canvas.chamadas if c[0] == "circle" and c[3] == 5.0)
    texto = next(c for c in canvas.chamadas if c[0] == "drawCentredString")
    # O texto inclui a amperagem com " A" e está centrado no x do disjuntor.
    assert texto[3] == "16 A"
    assert texto[1] == circulo[1]  # centrado no x do disjuntor
    assert texto[2] > circulo[2]  # baseline acima do centro do círculo



def test_parse_scale_accepts_common_formats():
    assert _parse_scale("1:50") == 50
    assert _parse_scale(" 1:100 ") == 100
    assert _parse_scale("50") == 50


def test_parse_scale_rejects_invalid_values():
    with pytest.raises(ValueError):
        _parse_scale("1:abc")
    with pytest.raises(ValueError):
        _parse_scale("1:0")


def test_resultado_para_circuito_accepts_integer_id():
    circuito = {"id": 7}
    assert _resultado_para_circuito(circuito, {7: {"potencia_total_w": 100}})["potencia_total_w"] == 100


def test_nome_legivel_extrai_nome_do_json():
    assert nome_legivel('{"nome": "quadro", "rotulo": "quadro", "tipo_fase": "trifasico"}') == "quadro"


def test_nome_legivel_devolve_texto_simples():
    assert nome_legivel("QGBT") == "QGBT"


def test_nome_legivel_ignora_json_invalido():
    assert nome_legivel("{nome invalido") == ""


def test_quadro_nome_tabela_nao_vaza_json():
    circuito = {"quadro_nome": '{"nome": "quadro_parcial", "tipo_fase": "monofasico"}'}
    assert _quadro_nome_tabela(circuito) == "quadro_parcial"


def test_quadro_nome_tabela_fallback():
    assert _quadro_nome_tabela({}) == "—"


def test_descricao_tabela_usa_nome_do_circuito():
    circuito = {"nome": "ILUM2"}
    resultado = {"avisos": ["Power of 1050W exceeds the common limit."]}
    assert _descricao_tabela(circuito, resultado) == "ILUM2"


def test_descricao_tabela_marca_erro_real():
    circuito = {"nome": "TUG1"}
    resultado = {"erro": "Falha ao dimensionar."}
    assert _descricao_tabela(circuito, resultado) == "ERRO: Falha ao dimensionar."


def test_altura_quadro_cresce_com_numero_de_circuitos():
    assert _altura_quadro(0, 20) == 150.0
    assert _altura_quadro(1, 20) == 150.0
    assert _altura_quadro(22, 18) > _altura_quadro(8, 18)
    # 22 circuitos a 18pt: 21*18 + 90 reserva
    assert _altura_quadro(22, 18) == 21 * 18 + 90


def test_escolher_espacamento_cabe_tudo_na_pagina():
    # QGBT 22 + parcial 8 numa página A3 (altura disponível ≈ 686pt)
    espacamento = _escolher_espacamento([22, 8], 686)
    assert espacamento is not None
    assert espacamento >= 14
    total = _altura_quadro(22, espacamento) + _altura_quadro(8, espacamento)
    assert total <= 686


def test_escolher_espacamento_devolve_none_quando_nao_cabe():
    # Muitos circuitos para uma página pequena → obriga a paginar.
    assert _escolher_espacamento([60, 60], 400) is None


class _PdfCanvasSpy:
    """Delega para o PdfCanvas real do ReportLab enquanto regista textos desenhados."""

    def __init__(self, real_canvas):
        self._real = real_canvas
        self.textos = []
        self.show_pages = 0

    def __getattr__(self, name):
        return getattr(self._real, name)

    def drawString(self, x, y, text, *args, **kwargs):
        self.textos.append(str(text))
        return self._real.drawString(x, y, text, *args, **kwargs)

    def drawCentredString(self, x, y, text, *args, **kwargs):
        self.textos.append(str(text))
        return self._real.drawCentredString(x, y, text, *args, **kwargs)

    def drawRightString(self, x, y, text, *args, **kwargs):
        self.textos.append(str(text))
        return self._real.drawRightString(x, y, text, *args, **kwargs)

    def showPage(self):
        self.show_pages += 1
        return self._real.showPage()


def test_unifilar_multipagina_nao_falha_no_restore_state(tmp_path):
    from reportlab.lib.pagesizes import A3, A4, landscape
    from reportlab.pdfgen.canvas import Canvas as PdfCanvas
    from pdf_unifilar import desenhar_diagrama_unifilar

    # Caso 1: A4 paisagem com 2 quadros (12 + 10 circuitos)
    quadros2 = [
        {"id": 1, "tipo": "quadro", "rotulo": "QGBT"},
        {"id": 2, "tipo": "quadro_parcial", "rotulo": "QP1"},
    ]
    circs2 = [
        {"id": i, "numero": i, "nome": f"C{i}", "fase": "monofasico", "fases": ["L1"], "quadro_id": 1 if i <= 12 else 2}
        for i in range(1, 23)
    ]
    w_a4_l, h_a4_l = landscape(A4)
    c1 = PdfCanvas(str(tmp_path / "dois_quadros.pdf"), pagesize=(w_a4_l, h_a4_l))
    paginas = desenhar_diagrama_unifilar(c1, w_a4_l, h_a4_l, circs2, {}, quadros=quadros2)
    c1.save()
    assert paginas >= 2

    # Caso 2: 3 quadros de 15 circuitos em A4 paisagem, A4 retrato e A3 paisagem
    quadros3 = [
        {"id": 1, "tipo": "quadro", "rotulo": "QGBT"},
        {"id": 2, "tipo": "quadro_parcial", "rotulo": "QP1"},
        {"id": 3, "tipo": "quadro_parcial", "rotulo": "QP2"},
    ]
    circs3 = [
        {"id": i, "numero": i, "nome": f"Circ{i}", "fase": "monofasico", "fases": ["L1"], "quadro_id": ((i - 1) // 15) + 1}
        for i in range(1, 46)
    ]
    for idx, (larg, alt) in enumerate([landscape(A4), A4, landscape(A3)]):
        c = PdfCanvas(str(tmp_path / f"tres_quadros_{idx}.pdf"), pagesize=(larg, alt))
        p = desenhar_diagrama_unifilar(c, larg, alt, circs3, {}, quadros=quadros3)
        c.save()
        assert p >= 2


def test_unifilar_quadro_unico_30_circuitos_nao_omite_nenhum(tmp_path):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen.canvas import Canvas as PdfCanvas
    from pdf_unifilar import desenhar_diagrama_unifilar

    w, h = landscape(A4)
    quadros = [{"id": 1, "tipo": "quadro", "rotulo": "QGBT"}]
    circs = [
        {"id": i, "numero": i, "nome": f"Carga {i}", "fase": "monofasico", "fases": ["L1"], "quadro_id": 1}
        for i in range(1, 31)
    ]
    resultados = {
        i: {"disjuntor_recomendado_a": 16, "cabo_recomendado_mm2": 2.5, "potencia_total_w": 500}
        for i in range(1, 31)
    }
    real = PdfCanvas(str(tmp_path / "30_circuitos.pdf"), pagesize=(w, h))
    spy = _PdfCanvasSpy(real)
    paginas = desenhar_diagrama_unifilar(spy, w, h, circs, resultados, quadros=quadros)
    real.save()

    assert paginas >= 2
    for i in range(1, 31):
        assert any(t.startswith(f"CIRC {i} - ") for t in spy.textos), f"Circuito {i} omitido no unifilar"


def test_unifilar_cabos_por_fase_disjuntor_geral_e_diferencial(tmp_path):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen.canvas import Canvas as PdfCanvas
    from pdf_unifilar import desenhar_diagrama_unifilar

    w, h = landscape(A4)
    quadros = [{"id": 1, "tipo": "quadro", "rotulo": '{"nome": "QGBT", "tipo_fase": "trifasico"}'}]
    circs = [
        {"id": 1, "numero": 1, "nome": "Luz", "fase": "monofasico", "fases": ["L1"], "quadro_id": 1},
        {"id": 2, "numero": 2, "nome": "Termo", "fase": "bifasico", "fases": ["L1", "L2"], "quadro_id": 1},
        {"id": 3, "numero": 3, "nome": "Bomba", "fase": "trifasico", "fases": ["L1", "L2", "L3"], "quadro_id": 1},
    ]
    # Carga alta na fase L1 (11000 + 1000 + 1000 = 13000 W => ~59,5 A => DG 63 A => DR 63 A)
    resultados = {
        1: {"disjuntor_recomendado_a": 10, "cabo_recomendado_mm2": 1.5, "potencia_total_w": 11000},
        2: {"disjuntor_recomendado_a": 20, "cabo_recomendado_mm2": 4.0, "potencia_total_w": 2000},
        3: {"disjuntor_recomendado_a": 25, "cabo_recomendado_mm2": 4.0, "potencia_total_w": 3000},
    }
    real = PdfCanvas(str(tmp_path / "fases_e_dg.pdf"), pagesize=(w, h))
    spy = _PdfCanvasSpy(real)
    desenhar_diagrama_unifilar(spy, w, h, circs, resultados, quadros=quadros)
    real.save()

    assert "1#1.5(1.5)mm²" in spy.textos
    assert "2#4(4)mm²" in spy.textos
    assert "3#4(4)mm²" in spy.textos
    assert "Alimentação: 3P+N+PE ~ 380V/220V 50Hz" in spy.textos
    assert "63 A" in spy.textos
    assert "3#16(16)" in spy.textos
