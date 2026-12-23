"""Testes da divisão automática, numeração, equilíbrio de fases e alimentação geral."""
import json
from types import SimpleNamespace

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas as PdfCanvas

from electrical import calculator
from electrical.phases import balancear_por_fase
from pdf_unifilar import _escolher_disjuntor_geral, desenhar_diagrama_unifilar
from pdf_utils import numeros_de_circuito
from test_api_and_fixes import client  # noqa: F401  (fixture)
from test_pdf_exporter_unit import _PdfCanvasSpy


def _quadro(client, pid, tipo_fase):
    rotulo = json.dumps({"nome": "QE", "rotulo": "QE", "tipo_fase": tipo_fase})
    return client.post(f"/api/projects/{pid}/components", json={"tipo": "quadro", "x": 0, "y": 0, "rotulo": rotulo}).json()


def _divisao(client, pid, nome, x0, y0, x1, y1):
    geo = {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
    client.post(f"/api/projects/{pid}/rooms", json={"nome": nome, "poligono_geojson": json.dumps(geo)})


def _componente(client, pid, tipo, x, y, potencia, rotulo=None):
    corpo = {"tipo": tipo, "x": x, "y": y, "potencia_w": potencia}
    if rotulo:
        corpo["rotulo"] = rotulo
    return client.post(f"/api/projects/{pid}/components", json=corpo).json()


def _membros(client, pid):
    comps = client.get(f"/api/projects/{pid}/components").json()
    membros = {}
    for c in comps:
        if c["circuit_id"]:
            membros.setdefault(c["circuit_id"], []).append(c["id"])
    return membros


def test_divisao_associa_quadro_monofasico_numera_e_reconhece_instalacao_sanitaria(client):
    pid = client.post("/api/projects", json={"nome": "T2"}).json()["id"]
    q = _quadro(client, pid, "monofasico")
    _divisao(client, pid, "Sala", 0, 0, 4, 5)
    _divisao(client, pid, "Instalação Sanitária", 4, 0, 6, 2)
    _componente(client, pid, "lampada_simples", 2, 2, 60)
    _componente(client, pid, "tomada_baixa", 1, 1, 150)
    ts = _componente(client, pid, "tomada_media", 5, 1, 600)
    _componente(client, pid, "tomada_baixa", 3, 4, 6000, rotulo="Carregador")  # sugeriria bifásico

    res = client.post(f"/api/projects/{pid}/dividir-circuitos-automatico").json()
    assert res["quadro_id"] == q["id"]
    assert res["aviso_quadro"] is None

    circuitos = client.get(f"/api/projects/{pid}/circuits").json()
    assert {c["quadro_id"] for c in circuitos} == {q["id"]}
    # Quadro monofásico: tudo em L1, incluindo a carga que sugeriria bifásico.
    assert all(c["fase"] == "monofasico" and c["fases"] == ["L1"] for c in circuitos)
    assert sorted(c["numero"] for c in circuitos) == list(range(1, len(circuitos) + 1))

    molhada = next(c for c in circuitos if "Área Molhada" in c["nome"])
    assert ts["id"] in _membros(client, pid)[molhada["id"]]


def test_divisao_sem_quadro_avisa(client):
    pid = client.post("/api/projects", json={"nome": "Sem quadro"}).json()["id"]
    _componente(client, pid, "lampada_simples", 1, 1, 60)
    res = client.post(f"/api/projects/{pid}/dividir-circuitos-automatico").json()
    assert res["quadro_id"] is None
    assert "não tem quadro" in res["aviso_quadro"]


def test_divisao_trifasica_distribui_tue_pelas_fases(client):
    pid = client.post("/api/projects", json={"nome": "Tri"}).json()["id"]
    _quadro(client, pid, "trifasico")
    for i in range(3):
        _componente(client, pid, "tomada_baixa", i, 0, 3000, rotulo=f"TUE {i}")
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")
    circuitos = client.get(f"/api/projects/{pid}/circuits").json()
    assert sorted(c["fases"][0] for c in circuitos) == ["L1", "L2", "L3"]


def test_divisao_mantem_cada_divisao_no_mesmo_circuito(client):
    pid = client.post("/api/projects", json={"nome": "Quartos"}).json()["id"]
    _quadro(client, pid, "monofasico")
    _divisao(client, pid, "Quarto 1", 0, 0, 4, 4)
    _divisao(client, pid, "Quarto 2", 5, 0, 9, 4)
    por_quarto = {"Quarto 1": set(), "Quarto 2": set()}
    # Criadas intercaladas: o bin-packing antigo misturava os dois quartos.
    for i in range(3):
        por_quarto["Quarto 1"].add(_componente(client, pid, "tomada_baixa", 1 + i, 1, 700)["id"])
        por_quarto["Quarto 2"].add(_componente(client, pid, "tomada_baixa", 6 + i, 1, 700)["id"])
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")
    grupos = [set(ids) for ids in _membros(client, pid).values()]
    assert sorted(map(sorted, grupos)) == sorted(map(sorted, por_quarto.values()))


def test_criar_circuito_sem_numero_recebe_o_seguinte(client):
    pid = client.post("/api/projects", json={"nome": "Numeros"}).json()["id"]
    q = _quadro(client, pid, "monofasico")
    corpo = {"quadro_id": q["id"], "fase": "monofasico", "fases": ["L1"]}
    c1 = client.post(f"/api/projects/{pid}/circuits", json={"nome": "A", **corpo}).json()
    c2 = client.post(f"/api/projects/{pid}/circuits", json={"nome": "B", "numero": 7, **corpo}).json()
    c3 = client.post(f"/api/projects/{pid}/circuits", json={"nome": "C", **corpo}).json()
    assert (c1["numero"], c2["numero"], c3["numero"]) == (1, 7, 8)


def test_tue_sem_aviso_de_uso_geral_e_avisos_em_portugues(client):
    pid = client.post("/api/projects", json={"nome": "TUE"}).json()["id"]
    q = _quadro(client, pid, "monofasico")
    c = client.post(f"/api/projects/{pid}/circuits", json={"nome": "Placa", "quadro_id": q["id"], "fase": "monofasico", "fases": ["L1"]}).json()
    client.post(f"/api/projects/{pid}/components", json={"tipo": "tomada_baixa", "x": 2, "y": 0, "potencia_w": 3600, "circuit_id": c["id"]})
    dim = client.post(f"/api/circuits/{c['id']}/dimensionamento").json()
    assert dim["dimensionamento"]["dedicado"] is True
    assert not any("uso geral" in a for a in dim["avisos_validacao"])

    geral = calculator.calculateCircuit(power_W=3000, voltage_V=220, circuitType="sockets")
    assert any("uso geral" in w for w in geral.warnings)
    assert not any("exceeds" in w or "Power of" in w for w in geral.warnings)


def test_balanco_monofasico_nao_tem_desequilibrio_e_usa_nome_legivel():
    quadro = SimpleNamespace(id=1, tipo="quadro", rotulo=json.dumps({"nome": "QE", "tipo_fase": "monofasico"}))
    circuitos = [SimpleNamespace(id=i, quadro_id=1, fase="monofasico", fases=["L1"]) for i in (1, 2)]
    res = balancear_por_fase(circuitos, {1: {"potencia_total_w": 3000}, 2: {"potencia_total_w": 2000}}, [quadro])
    assert len(res) == 1, "o grupo 'Sem quadro atribuído' vazio não deve aparecer"
    assert res[0]["quadro_nome"] == "QE"
    assert res[0]["fases_quadro"] == ["L1"]
    assert res[0]["desequilibrio_pct"] == 0
    assert res[0]["nivel"] == "ok"


def test_disjuntor_geral_aplica_fator_de_simultaneidade():
    circuitos = [{"id": i, "fase": "monofasico", "fases": ["L1"]} for i in range(10)]
    resultados = {i: {"potencia_total_w": 2000, "disjuntor_recomendado_a": 16} for i in range(10)}
    # 20 kW em L1 ≈ 95,7 A; com RDF 0,6 (10 circuitos) ≈ 57,4 A → 63 A (antes: 100 A).
    assert _escolher_disjuntor_geral(circuitos, resultados) == 63.0
    # Nunca abaixo do maior disjuntor de circuito.
    unico = [{"id": 1, "fase": "monofasico", "fases": ["L1"]}]
    assert _escolher_disjuntor_geral(unico, {1: {"potencia_total_w": 100, "disjuntor_recomendado_a": 25}}) == 25.0


def test_numeracao_de_exibicao_preenche_circuitos_sem_numero():
    circuitos = [{"id": 1, "numero": None}, {"id": 2, "numero": 5}, {"id": 3}]
    assert numeros_de_circuito(circuitos) == {1: 6, 2: 5, 3: 7}


def test_unifilar_monofasico_numera_e_dps_bipolar(tmp_path):
    w, h = landscape(A4)
    quadros = [{"id": 1, "tipo": "quadro", "rotulo": json.dumps({"nome": "QE", "tipo_fase": "monofasico"})}]
    circs = [
        {"id": 1, "numero": None, "nome": "Luz", "fase": "monofasico", "fases": ["L1"], "quadro_id": 1},
        {"id": 2, "numero": None, "nome": "Tomadas", "fase": "monofasico", "fases": ["L1"], "quadro_id": 1},
    ]
    real = PdfCanvas(str(tmp_path / "mono.pdf"), pagesize=(w, h))
    spy = _PdfCanvasSpy(real)
    desenhar_diagrama_unifilar(spy, w, h, circs, {}, quadros=quadros)
    real.save()
    assert any(t.startswith("CIRC 1 - Luz") for t in spy.textos)
    assert any(t.startswith("CIRC 2 - Tomadas") for t in spy.textos)
    assert "1P+N" in spy.textos and "4x11" not in spy.textos


# ─── Vários quadros: divisão por quadro, comprimentos, alimentação do QP ─────

def _ligar(client, pid, a, b, localizacao="teto_parede"):
    client.post(f"/api/projects/{pid}/connections", json={"origem_id": a["id"], "destino_id": b["id"], "localizacao": localizacao})


def _projeto_com_anexo(client):
    """QE (trifásico) na casa e QP monofásico no anexo, a 20 m, ligado ao QE."""
    pid = client.post("/api/projects", json={"nome": "Casa + anexo"}).json()["id"]
    qe = _quadro(client, pid, "trifasico")
    rotulo_qp = json.dumps({"nome": "QP Anexo", "tipo_fase": "monofasico", "quadro_pai_id": qe["id"]})
    qp = client.post(f"/api/projects/{pid}/components", json={"tipo": "quadro_parcial", "x": 20, "y": 0, "rotulo": rotulo_qp}).json()
    _ligar(client, pid, qe, qp, "subterraneo")
    casa = [_componente(client, pid, "lampada_simples", 2, 1, 60), _componente(client, pid, "tomada_baixa", 3, 0, 150)]
    anexo = [_componente(client, pid, "lampada_simples", 22, 1, 60), _componente(client, pid, "tomada_baixa", 23, 0, 2500, rotulo="Máq. roupa")]
    _ligar(client, pid, qe, casa[0]); _ligar(client, pid, casa[0], casa[1])
    _ligar(client, pid, qp, anexo[0]); _ligar(client, pid, anexo[0], anexo[1])
    return pid, qe, qp, casa, anexo


def test_divisao_atribui_cada_ponto_ao_quadro_que_o_alimenta(client):
    pid, qe, qp, casa, anexo = _projeto_com_anexo(client)
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")
    circuitos = {c["id"]: c for c in client.get(f"/api/projects/{pid}/circuits").json()}
    comps = {c["id"]: c for c in client.get(f"/api/projects/{pid}/components").json()}
    for comp in casa:
        assert circuitos[comps[comp["id"]]["circuit_id"]]["quadro_id"] == qe["id"]
    for comp in anexo:
        circ = circuitos[comps[comp["id"]]["circuit_id"]]
        assert circ["quadro_id"] == qp["id"]
        assert circ["fases"] == ["L1"], "o QP é monofásico"
        assert circ["nome"].endswith("— QP Anexo")


def test_comprimento_e_medido_a_partir_do_quadro_do_circuito(client):
    pid, qe, qp, casa, anexo = _projeto_com_anexo(client)
    # Circuito do QE que alimenta um ponto do anexo (passa pelo conduto até ao QP).
    c = client.post(f"/api/projects/{pid}/circuits", json={"nome": "Anexo pelo QE", "quadro_id": qe["id"], "fase": "monofasico", "fases": ["L1"]}).json()
    client.patch(f"/api/components/{anexo[0]['id']}", json={"circuit_id": c["id"]})
    comprimento = client.post(f"/api/circuits/{c['id']}/dimensionamento").json()["dimensionamento"]["comprimento_m"]
    assert comprimento > 20, f"medido a partir do QP em vez do QE ({comprimento} m)"


def test_unifilar_desenha_alimentacao_do_quadro_parcial(tmp_path):
    w, h = landscape(A4)
    quadros = [
        {"id": 1, "tipo": "quadro", "rotulo": json.dumps({"nome": "QE", "tipo_fase": "trifasico"})},
        {"id": 2, "tipo": "quadro_parcial", "rotulo": json.dumps({"nome": "QP Anexo", "tipo_fase": "monofasico", "quadro_pai_id": 1})},
    ]
    circs = [
        {"id": 1, "numero": 1, "nome": "Luz", "fase": "monofasico", "fases": ["L1"], "quadro_id": 1},
        {"id": 2, "numero": 2, "nome": "Máq. roupa", "fase": "monofasico", "fases": ["L1"], "quadro_id": 2},
    ]
    resultados = {2: {"potencia_total_w": 2300, "disjuntor_recomendado_a": 16, "cabo_recomendado_mm2": 2.5}}
    real = PdfCanvas(str(tmp_path / "qp.pdf"), pagesize=(w, h))
    spy = _PdfCanvasSpy(real)
    desenhar_diagrama_unifilar(spy, w, h, circs, resultados, quadros=quadros)
    real.save()
    assert "ALIM. QP Anexo" in spy.textos
    assert "1#6(6)mm²" in spy.textos, "ramal monofásico com a secção mínima de alimentação"
    assert set(resultados) == {2}, "o dicionário de resultados de quem chama não é alterado"


def test_escala_de_ajuste_usa_formato_1_para_n():
    from pdf_exporter import PONTOS_POR_METRO_1_1, _escala_auto
    denominador, texto = _escala_auto(10.0)
    assert denominador is None
    assert texto == f"ajuste (1:{PONTOS_POR_METRO_1_1 / 10.0:.0f})"


def test_planta_enquadra_zona_do_projeto():
    from pdf_exporter import MARGEM_ZONA_PROJETO_M, _bounds
    geometria = {"linhas": [{"x1": -100, "y1": -100, "x2": 100, "y2": 100}]}
    componentes = [{"x": 0, "y": 0}, {"x": 10, "y": 5}]
    assert _bounds(geometria, componentes, []) == (-100, -100, 100, 100)
    m = MARGEM_ZONA_PROJETO_M
    assert _bounds(geometria, componentes, [], enquadrar=True) == (-m, -m, 10 + m, 5 + m)
    # Sem componentes nem divisões, mantém a planta inteira.
    assert _bounds(geometria, [], [], enquadrar=True) == (-100, -100, 100, 100)


# ─── Divisão por zonas: teto de pontos, zonas e sem circuitos residuais ─────

def test_iluminacao_respeita_8_pontos_e_separa_as_alas(client):
    pid = client.post("/api/projects", json={"nome": "Alas"}).json()["id"]
    _quadro(client, pid, "monofasico")
    alas = {"Este": [(10, 0), (10, 5)], "Oeste": [(-14, 0), (-14, 5)]}
    por_ala = {}
    for ala, cantos in alas.items():
        for i, (x0, y0) in enumerate(cantos):
            _divisao(client, pid, f"{ala} {i}", x0, y0, x0 + 4, y0 + 4)
            for k in range(4):
                lamp = _componente(client, pid, "lampada_simples", x0 + 0.5 + k, y0 + 2, 60)
                por_ala.setdefault(ala, set()).add(lamp["id"])
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")
    grupos = [set(ids) for ids in _membros(client, pid).values()]
    assert all(len(g) <= 8 for g in grupos), "no máximo 8 pontos por circuito"
    assert sorted(map(sorted, grupos)) == sorted(map(sorted, por_ala.values())), "cada ala num circuito"


def test_divisao_nao_deixa_circuito_residual(client):
    pid = client.post("/api/projects", json={"nome": "Residual"}).json()["id"]
    _quadro(client, pid, "monofasico")
    _divisao(client, pid, "Cozinha", 2, 0, 6, 4)
    for k, p in enumerate((600, 600, 600, 300, 250)):
        _componente(client, pid, "tomada_media", 2.5 + k * 0.6, 0.2, p)
    for i, x0 in enumerate((7, 9, 11)):
        _divisao(client, pid, f"W.c {i}", x0, 0, x0 + 1.8, 2)
        _componente(client, pid, "tomada_media", x0 + 0.5, 0.2, 600)
    for i, x0 in enumerate((2, 8)):
        _divisao(client, pid, f"Varanda {i}", x0, -3, x0 + 3, -1)
        _componente(client, pid, "tomada_baixa", x0 + 1, -2, 150)
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")
    comps = client.get(f"/api/projects/{pid}/components").json()
    potencias = {}
    for c in comps:
        if c["circuit_id"]:
            potencias[c["circuit_id"]] = potencias.get(c["circuit_id"], 0) + c["potencia_w"]
    assert len(potencias) == 3, potencias  # 4450 W → mínimo de 3 circuitos de 2200 W
    assert max(potencias.values()) <= 2200
    assert min(potencias.values()) >= 400, f"circuito residual: {sorted(potencias.values())}"


def test_um_componente_acima_do_teto_fica_sozinho():
    from routers.dimensionamento import _particao_por_zonas
    blocos = [[SimpleNamespace(x=0, y=0, potencia_w=3000)], [SimpleNamespace(x=1, y=0, potencia_w=100)]]
    grupos = _particao_por_zonas(blocos, 2200, 8)
    assert sorted(len(g) for g in grupos) == [1, 1]


# ─── Importação de divisões do DXF ───────────────────────────────────────────

def _dxf_com_divisoes(caminho):
    """DXF em mm com duas divisões (zonas com rótulo), um texto de área e uma linha solta."""
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # mm
    msp = doc.modelspace()
    msp.add_line((0, 0), (9000, 0))
    msp.add_lwpolyline([(0, 0), (4000, 0), (4000, 3000), (0, 3000)], close=True, dxfattribs={"layer": "Zona"})
    msp.add_lwpolyline([(5000, 0), (9000, 0), (9000, 2000), (7000, 2000), (7000, 4000), (5000, 4000)], close=True, dxfattribs={"layer": "Zona"})
    msp.add_mtext("Quarto 1", dxfattribs={"layer": "Zona", "insert": (2000, 1500)})
    msp.add_mtext("Sala", dxfattribs={"layer": "Zona", "insert": (6000, 1000)})
    msp.add_mtext("A: 12 m2", dxfattribs={"layer": "Zona", "insert": (2000, 1200)})
    msp.add_mtext("Nota solta", dxfattribs={"layer": "Texto", "insert": (20000, 20000)})
    doc.saveas(caminho)


def test_extrair_divisoes_do_dxf(tmp_path):
    from dxf_parser import extrair_divisoes, extrair_geometria
    caminho = str(tmp_path / "divisoes.dxf")
    _dxf_com_divisoes(caminho)
    divisoes = {d["nome"]: d["coordenadas"] for d in extrair_divisoes(caminho)}
    assert set(divisoes) == {"Quarto 1", "Sala"}, "ignora o texto da área e os textos fora de zonas"
    assert len(divisoes["Sala"]) == 7, "polígono em L completo (6 vértices + fecho)"
    off = extrair_geometria(caminho)["offset"]
    xs = [p[0] for p in divisoes["Quarto 1"]]
    assert min(xs) == round(0 - off["x"], 4) and max(xs) == round(4 - off["x"], 4), "mm → m e mesmo offset da planta"


def test_importar_divisoes_dxf_nao_duplica(client, tmp_path):
    caminho = str(tmp_path / "planta.dxf")
    _dxf_com_divisoes(caminho)
    import os
    pid = client.post("/api/projects", json={"nome": "Importar"}).json()["id"]
    with open(caminho, "rb") as f:
        resposta = client.post(f"/api/projects/{pid}/upload-dxf", files={"file": ("planta.dxf", f.read(), "application/dxf")})
    assert resposta.status_code == 200
    enviado = client.get(f"/api/projects/{pid}").json()["dxf_original_path"]
    try:
        r1 = client.post(f"/api/projects/{pid}/rooms/importar-dxf").json()
        assert (r1["detetadas"], len(r1["criadas"]), r1["ignoradas"]) == (2, 2, 0)
        r2 = client.post(f"/api/projects/{pid}/rooms/importar-dxf").json()
        assert (len(r2["criadas"]), r2["ignoradas"]) == (0, 2)
        assert len(client.get(f"/api/projects/{pid}/rooms").json()) == 2
    finally:
        if enviado and os.path.exists(enviado):
            os.remove(enviado)  # o upload grava em backend/data/uploads


def test_zonas_com_quadro_encostado_a_uma_ponta(client):
    """Quadro numa ponta: as divisões perto ficam juntas e as longe também,
    mesmo estando todas praticamente na mesma direção a partir do quadro."""
    pid = client.post("/api/projects", json={"nome": "Quadro na ponta"}).json()["id"]
    _quadro(client, pid, "monofasico")  # em (0, 0)
    divisoes = {"Perto A": (3, -1), "Perto B": (3, 4), "Longe A": (13, -1), "Longe B": (13, 4)}
    ids = {}
    for nome, (x0, y0) in divisoes.items():
        _divisao(client, pid, nome, x0, y0, x0 + 4, y0 + 2)
        ids[nome] = {_componente(client, pid, "tomada_baixa", x0 + 0.5 + k, y0 + 0.2, 150)["id"] for k in range(4)}
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")
    grupos = sorted(map(sorted, (set(v) for v in _membros(client, pid).values())))
    esperado = sorted(map(sorted, (ids["Perto A"] | ids["Perto B"], ids["Longe A"] | ids["Longe B"])))
    assert grupos == esperado


def _dxf_com_portas(caminho):
    """DXF em mm: Quarto, Corredor e Varanda, com paredes de 15 cm e duas portas.

    - Corredor → Quarto: 0,90 m, dobradiça em (1000, 3000), abre para dentro do quarto.
    - Quarto → Varanda: 0,80 m, dobradiça em (4150, 1000), abre para a varanda.
    Também tem um arco de 180° e um bloco de sanita com arco, que não são portas.
    """
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # mm
    msp = doc.modelspace()
    zonas = {
        "Quarto": [(0, 0), (4000, 0), (4000, 3000), (0, 3000)],
        "Corredor": [(0, 3150), (4000, 3150), (4000, 4500), (0, 4500)],
        "Varanda": [(4150, 0), (7000, 0), (7000, 3000), (4150, 3000)],
    }
    for nome, pontos in zonas.items():
        msp.add_lwpolyline(pontos, close=True, dxfattribs={"layer": "Zona"})
        cx = sum(p[0] for p in pontos) / 4
        cy = sum(p[1] for p in pontos) / 4
        msp.add_mtext(nome, dxfattribs={"layer": "Zona", "insert": (cx, cy)})
    paredes = [
        # parede Quarto | Corredor (y 3000–3150), vão x 1000–1900
        ((0, 3000), (1000, 3000)), ((1900, 3000), (4000, 3000)),
        ((0, 3150), (1000, 3150)), ((1900, 3150), (4000, 3150)),
        ((1000, 3000), (1000, 3150)), ((1900, 3000), (1900, 3150)),
        # parede Quarto | Varanda (x 4000–4150), vão y 1000–1800
        ((4000, 0), (4000, 1000)), ((4000, 1800), (4000, 3000)),
        ((4150, 0), (4150, 1000)), ((4150, 1800), (4150, 3000)),
        ((4000, 1000), (4150, 1000)), ((4000, 1800), (4150, 1800)),
    ]
    for a, b in paredes:
        msp.add_line(a, b, dxfattribs={"layer": "Paredes"})
    # Porta 1: folha aberta para baixo (para dentro do quarto)
    msp.add_arc((1000, 3000), 900, 270, 360, dxfattribs={"layer": "Portas"})
    msp.add_lwpolyline([(1000, 3000), (1040, 3000), (1040, 2100), (1000, 2100)], close=True, dxfattribs={"layer": "Portas"})
    # Porta 2: folha aberta para a direita (para a varanda)
    msp.add_arc((4150, 1000), 800, 0, 90, dxfattribs={"layer": "Portas"})
    msp.add_lwpolyline([(4150, 1000), (4950, 1000), (4950, 1040), (4150, 1040)], close=True, dxfattribs={"layer": "Portas"})
    # Não são portas
    msp.add_arc((2000, 1000), 600, 0, 180)
    sanita = doc.blocks.new(name="Sanita")
    sanita.add_arc((0, 0), 500, 0, 90)
    sanita.add_line((0, 0), (500, 0))
    msp.add_blockref("Sanita", (3000, 500))
    doc.saveas(caminho)


def test_extrair_portas_do_dxf(tmp_path):
    from dxf_parser import extrair_geometria, extrair_portas
    caminho = str(tmp_path / "portas.dxf")
    _dxf_com_portas(caminho)
    resultado = extrair_portas(caminho)
    off = extrair_geometria(caminho)["offset"]
    m = lambda x, y: [round(x - off["x"], 4), round(y - off["y"], 4)]
    assert resultado["ambiguas"] == 0
    folhas = sorted((p["folhas"][0] for p in resultado["portas"]), key=lambda f: -f["largura"])
    assert [p["tipo"] for p in resultado["portas"]] == ["batente", "batente"], "o arco de 180° e o da sanita não contam"
    quarto, varanda = folhas
    assert (quarto["largura"], quarto["dobradica"], quarto["fecho"], quarto["aberta"]) == (0.9, m(1, 3), m(1.9, 3), m(1, 2.1))
    assert (varanda["largura"], varanda["dobradica"], varanda["fecho"], varanda["aberta"]) == (0.8, m(4.15, 1), m(4.15, 1.8), m(4.95, 1))


def test_interruptores_junto_as_portas(client, tmp_path):
    """Do lado do fecho, na divisão para onde a porta abre; se abrir para a varanda,
    fica do outro lado da parede. Uma segunda corrida não duplica."""
    import os
    from dxf_parser import extrair_geometria
    caminho = str(tmp_path / "portas.dxf")
    _dxf_com_portas(caminho)
    off = extrair_geometria(caminho)["offset"]
    pid = client.post("/api/projects", json={"nome": "Interruptores"}).json()["id"]
    with open(caminho, "rb") as f:
        resposta = client.post(f"/api/projects/{pid}/upload-dxf", files={"file": ("portas.dxf", f.read(), "application/dxf")})
    assert resposta.status_code == 200
    enviado = client.get(f"/api/projects/{pid}").json()["dxf_original_path"]
    try:
        client.post(f"/api/projects/{pid}/rooms/importar-dxf")
        r1 = client.post(f"/api/projects/{pid}/components/interruptores-portas").json()
        assert (r1["portas"], r1["ambiguas"], len(r1["criados"]), r1["ja_existiam"], r1["sem_divisao"]) == (2, 0, 2, 0, 0)
        criados = sorted(r1["criados"], key=lambda c: c["y"], reverse=True)
        posicoes = [(round(c["x"] + off["x"], 2), round(c["y"] + off["y"], 2), c["rotacao"]) for c in criados]
        # Porta do corredor: 20 cm para lá do fecho (1,90 m), 12 cm dentro do quarto, cabeça virada para baixo.
        assert posicoes[0] == (2.10, 2.88, 180.0)
        # Porta da varanda: para lá do fecho (1,80 m) mas do lado do quarto, cabeça virada para o quarto.
        assert posicoes[1] == (3.88, 2.0, -90.0)
        assert all(c["tipo"] == "interruptor_simples" and c["circuit_id"] is None for c in criados)

        r2 = client.post(f"/api/projects/{pid}/components/interruptores-portas").json()
        assert (len(r2["criados"]), r2["ja_existiam"]) == (0, 2)
    finally:
        if enviado and os.path.exists(enviado):
            os.remove(enviado)  # o upload grava em backend/data/uploads


def test_interruptor_sem_divisoes_fica_para_onde_a_porta_abre():
    from electrical.colocacao import posicao_interruptor as _posicao_interruptor
    porta = {"tipo": "batente", "folhas": [{"dobradica": [4.15, 1.0], "fecho": [4.15, 1.8], "aberta": [4.95, 1.0], "largura": 0.8}]}
    x, y, rotacao, divisao = _posicao_interruptor(porta, [])
    assert (round(x, 2), round(y, 2), rotacao, divisao) == (4.25, 2.0, 90.0, None)


def test_porta_dentro_de_bloco_rodado(tmp_path):
    """Portas em blocos (comum no AutoCAD): o bloco "Porta 80" é expandido com a rotação do INSERT."""
    import ezdxf
    from dxf_parser import extrair_geometria, extrair_portas
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # mm
    msp = doc.modelspace()
    bloco = doc.blocks.new(name="Porta 80")
    bloco.add_arc((0, 0), 800, 0, 90)  # fechada ao longo de +x, aberta ao longo de +y
    bloco.add_lwpolyline([(0, 0), (40, 0), (40, 800), (0, 800)], close=True)
    msp.add_blockref("Porta 80", (10000, 0), dxfattribs={"rotation": 90})
    msp.add_line((10000, 800), (10000, 2000))  # parede que continua depois do fecho
    msp.add_line((10000, 0), (10000, -1200))
    caminho = str(tmp_path / "bloco.dxf")
    doc.saveas(caminho)
    off = extrair_geometria(caminho)["offset"]
    m = lambda x, y: [round(x - off["x"], 4), round(y - off["y"], 4)]
    (porta,) = extrair_portas(caminho)["portas"]
    folha = porta["folhas"][0]
    assert (folha["dobradica"], folha["fecho"], folha["aberta"]) == (m(10, 0), m(10, 0.8), m(9.2, 0))


def test_interruptores_de_portas_vizinhas_nao_se_anulam(client, tmp_path):
    """Duas portas lado a lado, para divisões diferentes: os interruptores ficam a
    30 cm um do outro, cada um do seu lado da parede, e são os dois criados."""
    import os
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # mm
    msp = doc.modelspace()
    for nome, pontos in {
        "Quarto A": [(0, 0), (2000, 0), (2000, 3000), (0, 3000)],
        "Quarto B": [(2100, 0), (4000, 0), (4000, 3000), (2100, 3000)],
        "Corredor": [(0, 3150), (4000, 3150), (4000, 4500), (0, 4500)],
    }.items():
        msp.add_lwpolyline(pontos, close=True, dxfattribs={"layer": "Zona"})
        msp.add_mtext(nome, dxfattribs={"layer": "Zona", "insert": (sum(p[0] for p in pontos) / 4, sum(p[1] for p in pontos) / 4)})
    for a, b in [((0, 3000), (1000, 3000)), ((1700, 3000), (2000, 3000)), ((2100, 3000), (2400, 3000)), ((3200, 3000), (4000, 3000)),
                 ((0, 3150), (1000, 3150)), ((1700, 3150), (2400, 3150)), ((3200, 3150), (4000, 3150)),
                 ((2000, 0), (2000, 3000)), ((2100, 0), (2100, 3000))]:
        msp.add_line(a, b)
    msp.add_arc((1000, 3000), 700, 270, 360)  # Quarto A: fecho em x = 1700
    msp.add_lwpolyline([(1000, 3000), (1040, 3000), (1040, 2300), (1000, 2300)], close=True)
    msp.add_arc((3200, 3000), 800, 180, 270)  # Quarto B: fecho em x = 2400
    msp.add_lwpolyline([(3200, 3000), (3160, 3000), (3160, 2200), (3200, 2200)], close=True)
    caminho = str(tmp_path / "vizinhas.dxf")
    doc.saveas(caminho)

    pid = client.post("/api/projects", json={"nome": "Portas vizinhas"}).json()["id"]
    with open(caminho, "rb") as f:
        client.post(f"/api/projects/{pid}/upload-dxf", files={"file": ("vizinhas.dxf", f.read(), "application/dxf")})
    enviado = client.get(f"/api/projects/{pid}").json()["dxf_original_path"]
    try:
        client.post(f"/api/projects/{pid}/rooms/importar-dxf")
        r = client.post(f"/api/projects/{pid}/components/interruptores-portas").json()
        assert (r["portas"], len(r["criados"]), r["ja_existiam"]) == (2, 2, 0)
        a, b = sorted(r["criados"], key=lambda c: c["x"])
        assert round(b["x"] - a["x"], 2) == 0.30
    finally:
        if enviado and os.path.exists(enviado):
            os.remove(enviado)  # o upload grava em backend/data/uploads


def test_tipo_de_divisao_pelo_nome():
    from electrical.colocacao import tipo_de_divisao
    casos = {
        "W.c 2": "casa_banho", "WC": "casa_banho", "I.S.": "casa_banho", "Lavabo": "casa_banho",
        "Casa de banho": "casa_banho", "Sala de Jantar": "sala", "Sala de  Estar": "sala",
        "Quarto 1": "quarto", "Suite": "quarto", "Cozinha ": "cozinha", "Lavandaria": "lavandaria",
        "Corredor": "corredor", "Hall de entrada": "corredor", "Vestíbulo": "corredor",
        "Vestiario": "arrumos", "Dispensa": "arrumos", "Arrumo": "arrumos", "Garagem": "arrumos",
        "Varanda Principal": "exterior", "Terraço": "exterior", "Escritório": "compartimento",
    }
    assert {nome: tipo_de_divisao(nome) for nome in casos} == casos


def test_gerar_cozinha_sem_portas():
    """Cozinha de 4 × 4 m sem DXF: 2 pontos de luz, 5 tomadas de bancada e as 4 dedicadas,
    todas junto às paredes, dentro da divisão e afastadas pelo menos 80 cm."""
    import math
    from shapely.geometry import Point, box
    from electrical.colocacao import gerar_componentes
    cozinha = box(0, 0, 4, 4)
    resultado = gerar_componentes([("Cozinha", cozinha)], [], [])
    comps = resultado["componentes"]
    luzes = [c for c in comps if c["tipo"] == "lampada_simples"]
    parede = [c for c in comps if c["tipo"].startswith("tomada")]
    assert len(luzes) == 2 and all(c["rotulo"] is None for c in luzes), "sem interruptor, sem letra de comando"
    dedicadas = {c["rotulo"]: (c["tipo"], c["potencia_w"]) for c in parede if c["rotulo"]}
    assert dedicadas == {
        "Placa vitrocerâmica": ("tomada_media", 7000.0), "Exaustor": ("tomada_alta", 200.0),
        "Forno": ("tomada_baixa", 3500.0), "Máquina de lavar louça": ("tomada_baixa", 3300.0),
    }
    assert sum(1 for c in parede if c["tipo"] == "tomada_media" and not c["rotulo"]) == 5
    assert all(cozinha.contains(Point(c["x"], c["y"])) for c in comps)
    assert all(abs(cozinha.exterior.distance(Point(c["x"], c["y"])) - 0.10) < 1e-6 for c in parede)
    assert min(math.dist((a["x"], a["y"]), (b["x"], b["y"])) for i, a in enumerate(parede) for b in parede[i + 1:]) >= 0.8
    assert resultado["resumo"][0]["tomadas"] == 9


def test_gerar_componentes_por_divisao(client, tmp_path):
    """Quarto com duas portas (corredor e varanda) → dois comutadores de escada; o corredor
    fica com o interruptor junto à passagem para o quarto; a varanda só leva luz.
    Uma segunda corrida não mexe em divisões que já têm componentes."""
    import os
    from shapely.geometry import LineString, Point
    from dxf_parser import extrair_geometria
    caminho = str(tmp_path / "portas.dxf")
    _dxf_com_portas(caminho)
    off = extrair_geometria(caminho)["offset"]
    pid = client.post("/api/projects", json={"nome": "Gerar"}).json()["id"]
    sem_divisoes = client.post(f"/api/projects/{pid}/components/gerar-por-divisao")
    assert sem_divisoes.status_code == 422
    with open(caminho, "rb") as f:
        client.post(f"/api/projects/{pid}/upload-dxf", files={"file": ("portas.dxf", f.read(), "application/dxf")})
    enviado = client.get(f"/api/projects/{pid}").json()["dxf_original_path"]
    try:
        client.post(f"/api/projects/{pid}/rooms/importar-dxf")
        r = client.post(f"/api/projects/{pid}/components/gerar-por-divisao").json()
        resumo = {linha["divisao"]: (linha["tipo_divisao"], linha["luzes"], linha["tomadas"], linha["interruptores"]) for linha in r["resumo"]}
        assert resumo == {
            "Quarto": ("quarto", 1, 3, 2),
            "Corredor": ("corredor", 2, 1, 1),
            "Varanda": ("exterior", 1, 0, 0),
        }
        rooms = {room["nome"]: room for room in client.get(f"/api/projects/{pid}/rooms").json()}
        from shapely.geometry import shape
        import json as _json
        poligonos = {n: shape(_json.loads(room["poligono_geojson"])) for n, room in rooms.items()}
        no_quarto = [c for c in r["criados"] if poligonos["Quarto"].contains(Point(c["x"], c["y"]))]
        assert sorted(c["tipo"] for c in no_quarto if c["tipo"].startswith("interruptor")) == ["interruptor_paralelo"] * 2
        assert [c["rotulo"] for c in no_quarto if c["tipo"] == "lampada_simples"] == ["a"]
        luz = next(c for c in no_quarto if c["tipo"] == "lampada_simples")
        assert (round(luz["x"] + off["x"], 1), round(luz["y"] + off["y"], 1)) == (2.0, 1.5), "centro do quarto"
        # Nenhuma tomada nos vãos das portas (nem a menos de 35 cm deles)
        vaos = [LineString([(1 - off["x"], 3 - off["y"]), (1.9 - off["x"], 3 - off["y"])]),
                LineString([(4.15 - off["x"], 1 - off["y"]), (4.15 - off["x"], 1.8 - off["y"])])]
        tomadas = [c for c in r["criados"] if c["tipo"].startswith("tomada")]
        assert all(v.distance(Point(c["x"], c["y"])) > 0.35 for v in vaos for c in tomadas)
        assert all(c["circuit_id"] is None for c in r["criados"])

        r2 = client.post(f"/api/projects/{pid}/components/gerar-por-divisao").json()
        assert len(r2["criados"]) == 0 and len(r2["ignoradas"]) == 3
    finally:
        if enviado and os.path.exists(enviado):
            os.remove(enviado)  # o upload grava em backend/data/uploads


def test_mudar_nome_do_projeto(client):
    pid = client.post("/api/projects", json={"nome": "Sem título"}).json()["id"]
    r = client.patch(f"/api/projects/{pid}", json={"nome": "  Moradia T4  "})
    assert r.status_code == 200 and r.json()["nome"] == "Moradia T4"
    assert client.get(f"/api/projects/{pid}").json()["nome"] == "Moradia T4"
    assert client.patch(f"/api/projects/{pid}", json={"nome": "   "}).status_code == 422
    assert client.patch("/api/projects/999999", json={"nome": "X"}).status_code == 404


def _casa_tres_divisoes(client):
    """Hall | Sala | Quarto lado a lado (4 m de fundo) com luzes e tomadas na sala e no quarto."""
    pid = client.post("/api/projects", json={"nome": "Auto"}).json()["id"]
    _divisao(client, pid, "Hall", 0, 0, 2, 4)
    _divisao(client, pid, "Sala", 2, 0, 7, 4)
    _divisao(client, pid, "Quarto", 7, 0, 10, 4)
    pontos = [
        ("lampada_simples", 4.5, 2.0, 100), ("tomada_baixa", 2.2, 1.0, 150), ("tomada_baixa", 6.8, 3.0, 150),
        ("lampada_simples", 8.5, 2.0, 100), ("tomada_baixa", 7.2, 1.0, 150), ("tomada_baixa", 9.8, 3.0, 150),
    ]
    ids = [_componente(client, pid, t, x, y, p)["id"] for t, x, y, p in pontos]
    return pid, ids


def test_contador_e_um_componente_valido(client):
    pid = client.post("/api/projects", json={"nome": "Contador"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/components", json={"tipo": "contador", "x": 0, "y": 0})
    assert r.status_code == 200 and r.json()["tipo"] == "contador"
    import io
    from pdf_symbols import _desenhar_simbolo
    espiao = _PdfCanvasSpy(PdfCanvas(io.BytesIO(), pagesize=landscape(A4)))
    _desenhar_simbolo(espiao, "contador", 10, 10, tamanho=6)
    assert "kWh" in espiao.textos


def test_quadro_automatico_no_hall_junto_ao_centro_de_cargas(client):
    pid, _ = _casa_tres_divisoes(client)
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")  # sem quadro: circuitos sem quadro
    sem_quadro = client.get(f"/api/projects/{pid}/circuits").json()
    assert sem_quadro and all(c["quadro_id"] is None for c in sem_quadro)
    r = client.post(f"/api/projects/{pid}/components/quadro-automatico").json()
    quadro = r["criado"]
    assert r["divisao"] == "Hall", "prefere a divisão de passagem"
    assert (round(quadro["x"], 2), round(quadro["y"], 2)) == (1.9, 2.0), "parede do hall virada para a sala, à altura do centro de cargas"
    assert quadro["rotacao"] == -90.0
    assert json.loads(quadro["rotulo"])["tipo_fase"] == "monofasico"
    assert r["circuitos_associados"] == len(sem_quadro)
    assert all(c["quadro_id"] == quadro["id"] for c in client.get(f"/api/projects/{pid}/circuits").json())
    again = client.post(f"/api/projects/{pid}/components/quadro-automatico").json()
    assert again["criado"] is None, "não põe um segundo quadro geral"


def test_eletrodutos_automaticos_ligam_tudo_ao_quadro(client):
    pid, ids = _casa_tres_divisoes(client)
    client.post(f"/api/projects/{pid}/components/quadro-automatico")
    contador = _componente(client, pid, "contador", 0.1, 3.9, 0)
    r = client.post(f"/api/projects/{pid}/connections/automaticas").json()
    assert len(r["criadas"]) == len(ids) + 1, "uma árvore: um troço por ponto + o contador"
    comps = {c["id"]: c for c in client.get(f"/api/projects/{pid}/components").json()}
    quadro = next(c for c in comps.values() if c["tipo"] == "quadro")
    pares = [(c["origem_id"], c["destino_id"]) for c in r["criadas"]]
    assert (contador["id"], quadro["id"]) in pares, "o contador liga diretamente ao quadro geral"
    # Tudo ligado ao quadro
    vizinhos = {}
    for a, b in pares:
        vizinhos.setdefault(a, set()).add(b)
        vizinhos.setdefault(b, set()).add(a)
    vistos, pilha = {quadro["id"]}, [quadro["id"]]
    while pilha:
        for v in vizinhos.get(pilha.pop(), ()):
            if v not in vistos:
                vistos.add(v)
                pilha.append(v)
    assert set(ids) | {contador["id"]} <= vistos
    # Só um troço por fronteira entre divisões (hall→sala e sala→quarto)
    sala = lambda c: "Hall" if c["x"] < 2 else ("Sala" if c["x"] < 7 else "Quarto")
    cruzam = [p for p in pares if contador["id"] not in p and sala(comps[p[0]]) != sala(comps[p[1]])]
    assert len(cruzam) == 2
    assert client.post(f"/api/projects/{pid}/connections/automaticas").json()["criadas"] == [], "não duplica"


def test_eletrodutos_alimentam_o_quadro_parcial(client):
    pid = client.post("/api/projects", json={"nome": "QP"}).json()["id"]
    qe = _quadro(client, pid, "monofasico")
    qp = client.post(f"/api/projects/{pid}/components", json={
        "tipo": "quadro_parcial", "x": 20, "y": 0, "rotulo": json.dumps({"nome": "QP", "quadro_pai_id": qe["id"]}),
    }).json()
    r = client.post(f"/api/projects/{pid}/connections/automaticas").json()
    assert [(c["origem_id"], c["destino_id"]) for c in r["criadas"]] == [(qe["id"], qp["id"])]
    assert client.post(f"/api/projects/{pid}/connections/automaticas").json()["criadas"] == []


def test_anotacoes_crud_e_pdf(client, tmp_path):
    pid = client.post("/api/projects", json={"nome": "Cotas"}).json()["id"]
    cota = client.post(f"/api/projects/{pid}/anotacoes", json={"tipo": "cota", "dados": {"x1": 0, "y1": 0, "x2": 3.45, "y2": 0}})
    assert cota.status_code == 200 and cota.json()["dados"] == {"x1": 0.0, "y1": 0.0, "x2": 3.45, "y2": 0.0}
    texto = client.post(f"/api/projects/{pid}/anotacoes", json={"tipo": "texto", "dados": {"x": 1, "y": 2, "texto": "  Quadro aqui  "}}).json()
    assert texto["dados"] == {"x": 1.0, "y": 2.0, "texto": "Quadro aqui", "tamanho": 0.25}
    assert client.post(f"/api/projects/{pid}/anotacoes", json={"tipo": "cota", "dados": {"x1": 1, "y1": 1, "x2": 1, "y2": 1}}).status_code == 422
    assert client.post(f"/api/projects/{pid}/anotacoes", json={"tipo": "texto", "dados": {"x": 0, "y": 0, "texto": " "}}).status_code == 422

    movido = client.patch(f"/api/anotacoes/{texto['id']}", json={"dados": {"x": 5, "y": 6, "texto": "Novo"}}).json()
    assert movido["dados"]["x"] == 5.0 and movido["dados"]["texto"] == "Novo"
    assert client.patch(f"/api/anotacoes/{texto['id']}", json={"dados": {"x": 5, "y": 6, "texto": ""}}).status_code == 422

    # Vão para o PDF da planta (medida com vírgula decimal)
    from pdf_exporter import _desenhar_anotacoes
    import io
    from types import SimpleNamespace as NS
    espiao = _PdfCanvasSpy(PdfCanvas(io.BytesIO(), pagesize=landscape(A4)))
    lista = [NS(**a) for a in client.get(f"/api/projects/{pid}/anotacoes").json()]
    _desenhar_anotacoes(espiao, lista, lambda x, y: (x * 10, y * 10), 10.0)
    assert "3,45 m" in espiao.textos and "Novo" in espiao.textos

    assert client.request("DELETE", f"/api/anotacoes/{texto['id']}").json() == {"ok": True}
    assert [a["tipo"] for a in client.get(f"/api/projects/{pid}/anotacoes").json()] == ["cota"]
    # (Apagar o projeto apaga as anotações por ON DELETE CASCADE no MySQL; o SQLite
    # dos testes não ativa chaves estrangeiras, por isso não se verifica aqui.)


def test_orcamento_do_projeto(client):
    """Quadro + circuitos + eletrodutos + dimensionamento → lista de materiais coerente."""
    pid, ids = _casa_tres_divisoes(client)
    _componente(client, pid, "interruptor_simples", 2.1, 3.9, 0)
    _componente(client, pid, "contador", 0.1, 3.9, 0)
    vazio = client.get(f"/api/projects/{pid}/orcamento").json()
    assert any("Ainda não há eletrodutos" in n for n in vazio["notas"])

    client.post(f"/api/projects/{pid}/components/quadro-automatico")
    client.post(f"/api/projects/{pid}/dividir-circuitos-automatico")
    client.post(f"/api/projects/{pid}/connections/automaticas")
    client.post(f"/api/projects/{pid}/dimensionamento-global")
    r = client.get(f"/api/projects/{pid}/orcamento").json()
    itens = {i["chave"]: i for i in r["itens"]}

    assert itens["ap:tomada_baixa"]["quantidade"] == 4
    assert itens["ap:interruptor_simples"]["quantidade"] == 1
    assert itens["luz:lampada_simples"]["quantidade"] == 2
    assert itens["caixa_aparelhagem"]["quantidade"] == 5, "uma por tomada e interruptor"
    assert itens["contador"]["quantidade"] == 1
    assert any(k.startswith("quadro:") for k in itens) and "dg" in itens and "dr" in itens
    disjuntores = [i for k, i in itens.items() if k.startswith("dj:")]
    circuitos = client.get(f"/api/projects/{pid}/circuits").json()
    assert sum(i["quantidade"] for i in disjuntores) == len(circuitos)
    assert not any(i["estimado"] for i in disjuntores), "calibres do dimensionamento"
    cabos = [i for k, i in itens.items() if k.startswith("cabo:")]
    assert cabos and all(i["unidade"] == "m" and i["quantidade"] > 0 and not i["estimado"] for i in cabos)
    assert itens["tubo:embutido"]["quantidade"] > 0
    categorias = [i["categoria"] for i in r["itens"]]
    assert categorias == sorted(categorias, key=["Aparelhagem", "Iluminação", "Comunicações", "Quadros e proteções", "Condutores", "Tubos e caixas"].index)
