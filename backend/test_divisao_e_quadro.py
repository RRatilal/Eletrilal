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
