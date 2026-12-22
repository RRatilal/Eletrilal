"""Testes de API, precisão eléctrica RTIEBT, robustez e migração SQLite."""
import asyncio
import json
import math
import sqlite3
import uuid
from dataclasses import dataclass

import pytest
from starlette.datastructures import Headers

from database import Base, engine, init_db
from electrical import calculator
from main import app
from migrate_sqlite_to_mysql import migrar_sqlite_para_destino
from routers.dimensionamento import _detect_circuit_type
from routers.upload import _validar_extensao


@dataclass
class _AsgiResponse:
    status_code: int
    headers: dict
    content: bytes

    def json(self):
        return json.loads(self.content.decode("utf-8"))


class _AsgiClient:
    """Cliente ASGI síncrono leve sem dependência externa de httpx."""

    def __init__(self, asgi_app):
        self.app = asgi_app

    def request(self, method: str, path: str, json_body=None, files=None):
        headers = []
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers.append((b"content-type", b"application/json"))
            headers.append((b"content-length", str(len(body)).encode("ascii")))
        elif files is not None:
            boundary = f"----ElectrilalBoundary{uuid.uuid4().hex}"
            partes = []
            for field, (filename, data, ctype) in files.items():
                disp = f'form-data; name="{field}"'
                if filename is not None:
                    disp += f'; filename="{filename}"'
                partes.append(f"--{boundary}\r\n".encode("ascii"))
                partes.append(f"Content-Disposition: {disp}\r\n".encode("utf-8"))
                partes.append(f"Content-Type: {ctype}\r\n\r\n".encode("ascii"))
                partes.append(data)
                partes.append(b"\r\n")
            partes.append(f"--{boundary}--\r\n".encode("ascii"))
            body = b"".join(partes)
            headers.append((b"content-type", f"multipart/form-data; boundary={boundary}".encode("ascii")))
            headers.append((b"content-length", str(len(body)).encode("ascii")))
        else:
            body = b""

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "headers": headers,
            "client": ("127.0.0.1", 50000),
            "server": ("testserver", 80),
        }

        async def _run():
            sent = False
            status_code = 500
            resp_headers = {}
            chunks = []

            async def receive():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return {"type": "http.disconnect"}

            async def send(message):
                nonlocal status_code, resp_headers
                if message["type"] == "http.response.start":
                    status_code = message["status"]
                    resp_headers = {
                        k.decode("latin1").lower(): v.decode("latin1")
                        for k, v in message.get("headers", [])
                    }
                elif message["type"] == "http.response.body":
                    chunks.append(message.get("body", b""))

            await self.app(scope, receive, send)
            return _AsgiResponse(status_code=status_code, headers=resp_headers, content=b"".join(chunks))

        return asyncio.run(_run())

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, json=None, files=None):
        return self.request("POST", path, json_body=json, files=files)

    def patch(self, path, json=None):
        return self.request("PATCH", path, json_body=json)


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    init_db()
    return _AsgiClient(app)


# ─── Bug 3 + Precisão Eléctrica RTIEBT ───────────────────────────────────────

def test_rtiebt_constants_and_grouping_factors():
    assert calculator.COPPER_CONDUCTIVITY == 48.0
    assert calculator.TABLE_IZ_B1_2COND[0] == (1.5, 17.5)
    assert calculator.TABLE_IZ_B1_3COND[0] == (1.5, 15.5)
    assert calculator.get_grouping_factor(6) == 0.57
    assert calculator.get_grouping_factor(7) == 0.54
    assert calculator.get_grouping_factor(8) == 0.52
    assert calculator.get_grouping_factor(9) == 0.50


def test_trifasico_voltage_drop_not_underestimated():
    # Para 3 fases, deltaV% = sqrt(3)*L*I*cosPhi / (48*S*V_L) * 100
    i_3p = 10000.0 / (math.sqrt(3.0) * 380.0 * 0.95)
    esperado = (math.sqrt(3.0) * 30.0 * i_3p * 0.95) / (48.0 * 4.0 * 380.0) * 100.0
    calculado = calculator.calculate_voltage_drop_pct(
        current_A=i_3p,
        length_m=30.0,
        section_mm2=4.0,
        voltage_V=380.0,
        cos_phi=0.95,
        phases=3,
    )
    assert math.isclose(calculado, esperado, rel_tol=1e-6)

    res = calculator.calculateCircuit(
        power_W=10000.0,
        voltage_V=380.0,
        circuitType="specific",
        length_m=30.0,
        cos_phi=0.95,
        phases=3,
    )
    assert math.isclose(res.nominalCurrent_A, round(i_3p, 2), abs_tol=0.01)


def test_iz_table_distinguishes_2_and_3_loaded_conductors():
    # 16 A em iluminação monofásica (2 condutores B1: 1.5mm² suporta 17.5A > 16A)
    res_1p = calculator.calculateCircuit(
        power_W=2000.0,
        voltage_V=220.0,
        circuitType="lighting",
        length_m=5.0,
        phases=1,
    )
    assert res_1p.breaker_A == 16.0
    assert res_1p.cableSection_mm2 == 1.5

    # Mesmo disjuntor 16 A num circuito trifásico (3 condutores B1: 1.5mm² só suporta 15.5A <= 16A -> sobe para 2.5mm²)
    res_3p = calculator.calculateCircuit(
        power_W=7500.0,
        voltage_V=380.0,
        circuitType="lighting",
        length_m=5.0,
        phases=3,
    )
    assert res_3p.breaker_A == 16.0
    assert res_3p.cableSection_mm2 == 2.5


def test_mixed_circuit_type_detection():
    class FakeComp:
        def __init__(self, tipo):
            self.tipo = tipo

    # Lâmpada seguida de tomada -> conservadoramente "sockets" (min 2.5 mm² / 16 A)
    assert _detect_circuit_type([FakeComp("lampada_simples"), FakeComp("tomada_dupla")]) == "sockets"
    # Interruptor seguido de lâmpada -> continua "lighting"
    assert _detect_circuit_type([FakeComp("interruptor_simples"), FakeComp("lampada_jardim")]) == "lighting"
    # Apenas cargas dedicadas / sem lâmpada nem tomada -> "specific"
    assert _detect_circuit_type([FakeComp("camera")]) == "specific"


# ─── Bug 4 & Bug 5: Paridade Global/Individual & Sem Cache Obsoleta ─────────

def test_dimensionamento_individual_e_global_identicos(client):
    proj = client.post("/api/projects", json={"nome": "Paridade"}).json()
    quadro = client.post(
        f"/api/projects/{proj['id']}/components",
        json={"tipo": "quadro", "x": 0.0, "y": 0.0, "rotulo": '{"nome":"QGBT","tipo_fase":"trifasico"}'},
    ).json()
    # Circuito com fase='monofasico' mas fases=['L1','L2','L3']
    circ = client.post(
        f"/api/projects/{proj['id']}/circuits",
        json={"nome": "Motor", "quadro_id": quadro["id"], "fase": "monofasico", "fases": ["L1", "L2", "L3"]},
    ).json()
    carga = client.post(
        f"/api/projects/{proj['id']}/components",
        json={"tipo": "tomada_trifasica", "x": 20.0, "y": 0.0, "potencia_w": 9000.0, "circuit_id": circ["id"]},
    ).json()
    client.post(
        f"/api/projects/{proj['id']}/connections",
        json={"origem_id": quadro["id"], "destino_id": carga["id"]},
    )

    indiv = client.post(f"/api/circuits/{circ['id']}/dimensionamento").json()["dimensionamento"]
    glob = client.post(f"/api/projects/{proj['id']}/dimensionamento-global").json()["results"][0]

    assert indiv["corrente_a"] == glob["nominalCurrent_A"]
    assert indiv["disjuntor_recomendado_a"] == glob["breaker_A"]
    assert indiv["cabo_recomendado_mm2"] == glob["cableSection_mm2"]
    assert indiv["queda_tensao_pct"] == glob["voltageDrop_percentage"]


def test_dimensionamento_sem_cache_em_projetos_grandes(client):
    proj = client.post("/api/projects", json={"nome": "Grande"}).json()
    quadro = client.post(
        f"/api/projects/{proj['id']}/components",
        json={"tipo": "quadro", "x": 0.0, "y": 0.0, "rotulo": "QGBT"},
    ).json()
    circ = client.post(
        f"/api/projects/{proj['id']}/circuits",
        json={"nome": "TUG", "quadro_id": quadro["id"], "fase": "monofasico", "fases": ["L1"]},
    ).json()
    # >50 componentes no projeto
    alvo = client.post(
        f"/api/projects/{proj['id']}/components",
        json={"tipo": "tomada_baixa", "x": 5.0, "y": 0.0, "potencia_w": 500.0, "circuit_id": circ["id"]},
    ).json()
    for i in range(52):
        client.post(
            f"/api/projects/{proj['id']}/components",
            json={"tipo": "caixa_passagem", "x": float(i), "y": 1.0},
        )

    primeiro = client.post(f"/api/circuits/{circ['id']}/dimensionamento").json()["dimensionamento"]
    assert primeiro["potencia_total_w"] == 500.0

    # Editar carga deve refletir imediatamente na chamada seguinte (sem cache)
    client.patch(f"/api/components/{alvo['id']}", json={"potencia_w": 3500.0})
    segundo = client.post(f"/api/circuits/{circ['id']}/dimensionamento").json()["dimensionamento"]
    assert segundo["potencia_total_w"] == 3500.0
    assert segundo["disjuntor_recomendado_a"] > primeiro["disjuntor_recomendado_a"]


# ─── Robustez, Validações e Bloqueios ────────────────────────────────────────

def test_validacoes_componentes_e_schemas(client):
    # Projeto inexistente -> 404 (não 500)
    r_404 = client.post(
        "/api/projects/99999/components",
        json={"tipo": "tomada", "x": 0, "y": 0},
    )
    assert r_404.status_code == 404

    p1 = client.post("/api/projects", json={"nome": "P1"}).json()
    p2 = client.post("/api/projects", json={"nome": "P2"}).json()
    q2 = client.post(f"/api/projects/{p2['id']}/components", json={"tipo": "quadro", "x": 0, "y": 0}).json()
    c2 = client.post(
        f"/api/projects/{p2['id']}/circuits",
        json={"nome": "C2", "quadro_id": q2["id"], "fase": "monofasico"},
    ).json()

    # circuit_id de outro projeto -> 422
    r_cross = client.post(
        f"/api/projects/{p1['id']}/components",
        json={"tipo": "tomada", "x": 1, "y": 1, "circuit_id": c2["id"]},
    )
    assert r_cross.status_code == 422

    # batch-update não permite atribuir circuit_id de outro projeto
    comp1 = client.post(f"/api/projects/{p1['id']}/components", json={"tipo": "tomada", "x": 1, "y": 1}).json()
    r_batch = client.post(
        "/api/components/batch-update",
        json={"ids": [comp1["id"]], "dados": {"circuit_id": c2["id"]}},
    )
    assert r_batch.status_code == 422

    # Validações de schema
    assert client.post(f"/api/projects/{p1['id']}/rooms", json={"poligono_geojson": "not json"}).status_code == 422
    assert client.post(f"/api/projects/{p1['id']}/rooms", json={"poligono_geojson": '{"type":"Point","coordinates":[0,0]}'}).status_code == 422
    assert client.post(f"/api/projects/{p1['id']}/components", json={"tipo": "tomada", "x": 0, "y": 0, "scale_x": -1}).status_code == 422
    assert client.post(f"/api/projects/{p1['id']}/circuits", json={"nome": "X", "quadro_id": q2["id"], "queda_tensao_max_pct": 0}).status_code == 422

    comp_b = client.post(f"/api/projects/{p1['id']}/components", json={"tipo": "lampada", "x": 2, "y": 2}).json()
    r_conn_bad_loc = client.post(
        f"/api/projects/{p1['id']}/connections",
        json={"origem_id": comp1["id"], "destino_id": comp_b["id"], "localizacao": "invalido"},
    )
    assert r_conn_bad_loc.status_code == 422


def test_upload_sem_nome_devolve_400(client):
    from fastapi import HTTPException, UploadFile
    import io

    fake_upload = UploadFile(file=io.BytesIO(b"abc"), filename=None, headers=Headers({}))
    with pytest.raises(HTTPException) as exc:
        _validar_extensao(fake_upload, ".dxf", "Apenas ficheiros .dxf são aceites.")
    assert exc.value.status_code == 400

    proj = client.post("/api/projects", json={"nome": "Upload"}).json()
    res = client.post(
        f"/api/projects/{proj['id']}/upload-dxf",
        files={"file": ("", b"0\nEOF\n", "application/octet-stream")},
    )
    assert res.status_code in (400, 422)


def test_circuitos_bloqueados_nome_numerico_nao_colide_com_id(client):
    proj = client.post("/api/projects", json={"nome": "Bloqueio"}).json()
    q = client.post(f"/api/projects/{proj['id']}/components", json={"tipo": "quadro", "x": 0, "y": 0}).json()
    a = client.post(f"/api/projects/{proj['id']}/components", json={"tipo": "caixa_passagem", "x": 2, "y": 0}).json()

    c1 = client.post(
        f"/api/projects/{proj['id']}/circuits",
        json={"nome": "Iluminacao", "quadro_id": q["id"], "fase": "monofasico", "fases": ["L1"]},
    ).json()
    c2 = client.post(
        f"/api/projects/{proj['id']}/circuits",
        json={"nome": str(c1["id"]), "quadro_id": q["id"], "fase": "monofasico", "fases": ["L1"]},
    ).json()

    t1 = client.post(
        f"/api/projects/{proj['id']}/components",
        json={"tipo": "lampada", "x": 4, "y": 0, "potencia_w": 100, "circuit_id": c1["id"]},
    ).json()
    t2 = client.post(
        f"/api/projects/{proj['id']}/components",
        json={"tipo": "tomada", "x": 4, "y": 0, "potencia_w": 500, "circuit_id": c2["id"]},
    ).json()

    client.post(f"/api/projects/{proj['id']}/connections", json={"origem_id": q["id"], "destino_id": a["id"], "circuitos_bloqueados": [str(c1["id"])]})
    client.post(f"/api/projects/{proj['id']}/connections", json={"origem_id": a["id"], "destino_id": t1["id"]})
    client.post(f"/api/projects/{proj['id']}/connections", json={"origem_id": a["id"], "destino_id": t2["id"]})

    fiacao = client.get(f"/api/projects/{proj['id']}/eletrodutos/fiacao").json()["eletrodutos"]
    qa = next(e for e in fiacao if {e["origem_id"], e["destino_id"]} == {q["id"], a["id"]})
    ids_no_troco = {c["circuit_id"] for c in qa["circuitos"]}

    # Circuito 1 está bloqueado; Circuito 2 (cujo nome é str(c1.id)) NÃO pode ser bloqueado!
    assert c1["id"] not in ids_no_troco
    assert c2["id"] in ids_no_troco


def test_export_pdf_endpoint_multipagina_e_campos_unifilar(client):
    proj = client.post("/api/projects", json={"nome": "PDF 30 Circuitos"}).json()
    q = client.post(f"/api/projects/{proj['id']}/components", json={"tipo": "quadro", "x": 0, "y": 0, "rotulo": "QGBT"}).json()
    for i in range(1, 31):
        c = client.post(
            f"/api/projects/{proj['id']}/circuits",
            json={"nome": f"Circ {i}", "numero": i, "quadro_id": q["id"], "fase": "monofasico", "fases": ["L1"]},
        ).json()
        client.post(
            f"/api/projects/{proj['id']}/components",
            json={"tipo": "tomada_baixa", "x": float(i), "y": 1.0, "potencia_w": 200, "circuit_id": c["id"]},
        )

    res = client.post(
        f"/api/projects/{proj['id']}/export/pdf",
        json={
            "formato": "A4",
            "incluir_unifilar": True,
            "disjuntor_geral_a": 50,
            "diferencial_a": 63,
        },
    )
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")


def test_migracao_sqlite_para_destino_preserva_ciclo_e_dados(tmp_path):
    src_path = str(tmp_path / "antigo.db")
    dst_path = str(tmp_path / "novo.db")

    src = sqlite3.connect(src_path)
    src.executescript(
        """
        CREATE TABLE projects (id INTEGER PRIMARY KEY, nome TEXT, criado_em TEXT, atualizado_em TEXT, dxf_original_path TEXT);
        CREATE TABLE rooms (id INTEGER PRIMARY KEY, project_id INTEGER, nome TEXT, poligono_geojson TEXT);
        CREATE TABLE components (id INTEGER PRIMARY KEY, project_id INTEGER, circuit_id INTEGER, tipo TEXT, x REAL, y REAL, rotacao REAL, scale_x REAL, scale_y REAL, potencia_w REAL, rotulo TEXT);
        CREATE TABLE circuits (id INTEGER PRIMARY KEY, project_id INTEGER, nome TEXT, numero INTEGER, disjuntor_amperagem REAL, cabo_bitola_mm2 REAL, fase TEXT, fases TEXT, temperatura_c REAL, queda_tensao_max_pct REAL, quadro_id INTEGER);
        CREATE TABLE connections (id INTEGER PRIMARY KEY, project_id INTEGER, origem_id INTEGER, destino_id INTEGER, tipo_cabo TEXT, localizacao TEXT, circuitos_bloqueados TEXT, c1_x REAL, c1_y REAL);

        INSERT INTO projects VALUES (7, 'Casa Antiga', '2026-01-01 10:00:00', NULL, NULL);
        INSERT INTO rooms VALUES (11, 7, 'Sala', '{"type":"Polygon","coordinates":[[[0,0],[4,0],[4,4],[0,4],[0,0]]]}');
        INSERT INTO components VALUES (21, 7, NULL, 'quadro', 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 'QGBT');
        INSERT INTO components VALUES (22, 7, 31, 'tomada', 2.0, 1.0, 0.0, 1.0, 1.0, 1200.0, 'T1');
        INSERT INTO circuits VALUES (31, 7, 'TUG Sala', 1, 16.0, 2.5, NULL, '["L1"]', 30.0, 4.0, 21);
        INSERT INTO connections VALUES (41, 7, 21, 22, NULL, 'teto_parede', '["31"]', NULL, NULL);
        """
    )
    src.commit()
    src.close()

    resumo = migrar_sqlite_para_destino(src_path, target_url=f"sqlite:///{dst_path}")
    assert resumo == {"projects": 1, "rooms": 1, "components": 2, "circuits": 1, "connections": 1, "dry_run": False}

    dst = sqlite3.connect(dst_path)
    comp22 = dst.execute("SELECT circuit_id FROM components WHERE id=22").fetchone()
    circ31 = dst.execute("SELECT quadro_id, fase, fases FROM circuits WHERE id=31").fetchone()
    dst.close()
    assert comp22[0] == 31
    assert circ31[0] == 21
    assert circ31[1] == "monofasico"
    assert json.loads(circ31[2]) == ["L1"]


def test_circuit_out_com_fase_null_na_bd_e_ordem_avisos(client):
    from sqlalchemy import text
    proj = client.post("/api/projects", json={"nome": "NullFase"}).json()
    q = client.post(f"/api/projects/{proj['id']}/components", json={"tipo": "quadro", "x": 0, "y": 0}).json()
    c = client.post(
        f"/api/projects/{proj['id']}/circuits",
        json={"nome": "C1", "quadro_id": q["id"], "fase": "monofasico", "fases": ["L1"]},
    ).json()
    # Duas tomadas de uso geral (3000 W no total) — uma só tomada seria um
    # circuito dedicado (TUE), que não recebe o aviso do limite de uso geral.
    for x in (10.0, 11.0):
        client.post(
            f"/api/projects/{proj['id']}/components",
            json={"tipo": "tomada_baixa", "x": x, "y": 0.0, "potencia_w": 1500.0, "circuit_id": c["id"]},
        )

    import schemas
    assert schemas.CircuitOut.model_validate({"id": 1, "project_id": 1, "nome": "X", "fase": None}).fase == "monofasico"

    # Simula registo legado com fase vazia diretamente via SQL
    with engine.begin() as conn:
        conn.execute(text("UPDATE circuits SET fase = '' WHERE id = :cid"), {"cid": c["id"]})

    lista = client.get(f"/api/projects/{proj['id']}/circuits").json()
    assert lista[0]["fase"] == "monofasico"

    # Ordem dos avisos determinística (validacao primeiro, depois calculator)
    dim1 = client.post(f"/api/circuits/{c['id']}/dimensionamento").json()["avisos_validacao"]
    dim2 = client.post(f"/api/circuits/{c['id']}/dimensionamento").json()["avisos_validacao"]
    assert len(dim1) >= 2
    assert dim1 == dim2


def test_import_main_nao_falha_com_bd_inacessivel():
    import os
    import subprocess
    import sys

    env = dict(os.environ)
    env["DATABASE_URL"] = "mysql+pymysql://bad:bad@127.0.0.1:1/inexistente"
    proc = subprocess.run(
        [sys.executable, "-c", "import main; assert main.app is not None"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
