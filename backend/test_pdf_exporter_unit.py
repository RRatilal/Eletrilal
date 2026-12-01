import pytest

from pdf_exporter import _parse_scale, _resultado_para_circuito, _quadro_nome_tabela, _descricao_tabela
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
