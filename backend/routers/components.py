"""
Endpoints de CRUD para componentes, conexões e operações em lote.
"""
import json
import math
import os
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from shapely.geometry import shape
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db
from dxf_parser import DXFParseError, extrair_portas
from electrical.colocacao import (
    DISTANCIA_DUPLICADO_M, POTENCIA_MAX_MONOFASICA_W, divisao_em, gerar_componentes,
    posicao_interruptor, posicao_quadro, tracar_eletrodutos,
)
from electrical.routing import normalizar_circuitos_bloqueados as _normalizar_circuitos_bloqueados

router = APIRouter(tags=["components"])

def _divisoes_do_projeto(db: Session, project_id: int) -> list:
    """[(nome, geometria shapely)] das divisões do projeto (ignora GeoJSON inválido)."""
    divisoes = []
    for room in db.query(models.Room).filter(models.Room.project_id == project_id).all():
        try:
            divisoes.append((room.nome, shape(json.loads(room.poligono_geojson))))
        except Exception:
            continue
    return divisoes


# ---------- Components ----------

@router.post("/projects/{project_id}/components", response_model=schemas.ComponentOut)
def criar_componente(project_id: int, payload: schemas.ComponentCreate, db: Session = Depends(get_db)):
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    if payload.circuit_id is not None:
        circuito = db.query(models.Circuit).filter(
            models.Circuit.id == payload.circuit_id,
            models.Circuit.project_id == project_id,
        ).first()
        if not circuito:
            raise HTTPException(status_code=422, detail="Circuito inválido para este projeto.")
    componente = models.Component(project_id=project_id, **payload.model_dump())
    db.add(componente)
    db.commit()
    db.refresh(componente)
    return componente


@router.get("/projects/{project_id}/components", response_model=List[schemas.ComponentOut])
def listar_componentes(project_id: int, db: Session = Depends(get_db)):
    return db.query(models.Component).filter(models.Component.project_id == project_id).all()


@router.post("/projects/{project_id}/components/interruptores-portas")
def criar_interruptores_das_portas(project_id: int, db: Session = Depends(get_db)):
    """Põe um interruptor simples junto a cada porta de batente do DXF original.

    Fica do lado do fecho (puxador), a 20 cm da ombreira e 10 cm da parede,
    dentro da divisão para onde a porta abre (ou do outro lado, se esse for
    exterior). Não duplica: uma porta que já tem um interruptor a menos de
    60 cm, na mesma divisão, é saltada. Os interruptores ficam sem circuito.
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    if not projeto.dxf_original_path or not os.path.exists(projeto.dxf_original_path):
        raise HTTPException(status_code=404, detail="Este projeto não tem ficheiro DXF associado.")
    try:
        resultado = extrair_portas(projeto.dxf_original_path)
    except DXFParseError as e:
        raise HTTPException(status_code=422, detail=f"Erro ao ler as portas do DXF: {str(e)}")

    divisoes = _divisoes_do_projeto(db, project_id)
    # Interruptores já existentes, com a divisão onde estão: só contam como
    # duplicado os da mesma divisão (portas vizinhas de divisões diferentes
    # podem ter interruptores a poucos centímetros, de cada lado da parede).
    existentes = [
        (c.x or 0.0, c.y or 0.0, divisao_em(divisoes, c.x or 0.0, c.y or 0.0))
        for c in db.query(models.Component).filter(models.Component.project_id == project_id).all()
        if str(c.tipo or "").startswith("interruptor")
    ]

    criados, ja_existiam, sem_divisao = [], 0, 0
    for porta in resultado["portas"]:
        posicao = posicao_interruptor(porta, divisoes)
        if posicao is None:
            sem_divisao += 1
            continue
        x, y, rotacao, divisao = posicao
        if any(math.dist((x, y), (ex, ey)) < DISTANCIA_DUPLICADO_M and edivisao == divisao
               for ex, ey, edivisao in existentes):
            ja_existiam += 1
            continue
        componente = models.Component(
            project_id=project_id, tipo="interruptor_simples",
            x=round(x, 4), y=round(y, 4), rotacao=rotacao, potencia_w=0.0,
        )
        db.add(componente)
        criados.append(componente)
        existentes.append((x, y, divisao))
    db.commit()
    for componente in criados:
        db.refresh(componente)
    return {
        "portas": len(resultado["portas"]),
        "ambiguas": resultado["ambiguas"],
        "ja_existiam": ja_existiam,
        "sem_divisao": sem_divisao,
        "criados": [schemas.ComponentOut.model_validate(c) for c in criados],
    }


@router.post("/projects/{project_id}/components/gerar-por-divisao")
def gerar_componentes_por_divisao(project_id: int, db: Session = Depends(get_db)):
    """Pré-projeto automático: luzes, tomadas e interruptores em cada divisão.

    Segue os pontos recomendados por tipo de divisão (sala, quarto, cozinha,
    casa de banho...) — ver ``electrical/colocacao.py``. Os interruptores vão
    para junto das portas do DXF, se o projeto tiver DXF. Só preenche divisões
    que ainda não têm luzes nem tomadas; os componentes ficam sem circuito.
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    divisoes = _divisoes_do_projeto(db, project_id)
    if not divisoes:
        raise HTTPException(status_code=422, detail="O projeto não tem divisões: importe-as do DXF ou desenhe-as primeiro.")
    portas = []
    if projeto.dxf_original_path and os.path.exists(projeto.dxf_original_path):
        try:
            portas = extrair_portas(projeto.dxf_original_path)["portas"]
        except DXFParseError:
            portas = []  # sem portas: os interruptores ficam junto às passagens entre divisões

    existentes = db.query(models.Component).filter(models.Component.project_id == project_id).all()
    resultado = gerar_componentes(divisoes, portas, existentes)
    criados = []
    for dados in resultado["componentes"]:
        componente = models.Component(
            project_id=project_id, tipo=dados["tipo"],
            x=round(dados["x"], 4), y=round(dados["y"], 4), rotacao=dados["rotacao"],
            potencia_w=dados["potencia_w"], rotulo=dados["rotulo"],
        )
        db.add(componente)
        criados.append(componente)
    db.commit()
    for componente in criados:
        db.refresh(componente)
    return {
        "portas": len(portas),
        "resumo": resultado["resumo"],
        "ignoradas": resultado["ignoradas"],
        "criados": [schemas.ComponentOut.model_validate(c) for c in criados],
    }


@router.patch("/components/{component_id}", response_model=schemas.ComponentOut)
def atualizar_componente(component_id: int, payload: schemas.ComponentUpdate, db: Session = Depends(get_db)):
    componente = db.query(models.Component).filter(models.Component.id == component_id).first()
    if not componente:
        raise HTTPException(status_code=404, detail="Componente não encontrado.")
    update_data = payload.model_dump(exclude_unset=True)
    if update_data.get("circuit_id") is not None:
        circuito = db.query(models.Circuit).filter(
            models.Circuit.id == update_data["circuit_id"],
            models.Circuit.project_id == componente.project_id,
        ).first()
        if not circuito:
            raise HTTPException(status_code=422, detail="Circuito inválido para este projeto.")
    for campo, valor in update_data.items():
        setattr(componente, campo, valor)
    db.commit()
    db.refresh(componente)
    return componente


@router.post("/components/batch-update", response_model=List[schemas.ComponentOut])
def atualizar_componentes_lote(payload: schemas.ComponentBatchUpdate, db: Session = Depends(get_db)):
    if not payload.ids:
        return []
    query = db.query(models.Component).filter(models.Component.id.in_(payload.ids))
    if payload.project_id is not None:
        query = query.filter(models.Component.project_id == payload.project_id)
    componentes = query.all()
    if not componentes:
        return []
    update_data = payload.dados.model_dump(exclude_unset=True)
    if update_data.get("circuit_id") is not None:
        circuito = db.query(models.Circuit).filter(
            models.Circuit.id == update_data["circuit_id"]
        ).first()
        if not circuito or any(c.project_id != circuito.project_id for c in componentes):
            raise HTTPException(status_code=422, detail="Circuito inválido para um ou mais componentes.")
    for comp in componentes:
        for campo, valor in update_data.items():
            setattr(comp, campo, valor)
    db.commit()
    for comp in componentes:
        db.refresh(comp)
    return componentes


@router.delete("/components/{component_id}")
def apagar_componente(component_id: int, db: Session = Depends(get_db)):
    componente = db.query(models.Component).filter(models.Component.id == component_id).first()
    if not componente:
        raise HTTPException(status_code=404, detail="Componente não encontrado.")
    # B10: Apagar conexões associadas ao componente (origem ou destino)
    db.query(models.Connection).filter(
        (models.Connection.origem_id == component_id) |
        (models.Connection.destino_id == component_id)
    ).delete(synchronize_session='fetch')
    db.delete(componente)
    db.commit()
    return {"ok": True}


@router.post("/projects/{project_id}/components/quadro-automatico")
def colocar_quadro_automatico(project_id: int, db: Session = Depends(get_db)):
    """Põe o quadro geral (QE) junto ao centro de cargas, numa divisão de passagem.

    Monofásico até 13,8 kVA de carga instalada, trifásico acima. Os circuitos que
    ainda não têm quadro passam para o QE. Se o projeto já tiver quadro geral,
    não faz nada (o quadro pode ser movido à mão para um sítio mais acessível).
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    componentes = db.query(models.Component).filter(models.Component.project_id == project_id).all()
    if any(c.tipo == "quadro" for c in componentes):
        return {"criado": None, "mensagem": "O projeto já tem quadro geral: mova-o na planta se for preciso."}
    divisoes = _divisoes_do_projeto(db, project_id)
    if not divisoes:
        raise HTTPException(status_code=422, detail="O projeto não tem divisões: importe-as do DXF ou desenhe-as primeiro.")
    portas = []
    if projeto.dxf_original_path and os.path.exists(projeto.dxf_original_path):
        try:
            portas = extrair_portas(projeto.dxf_original_path)["portas"]
        except DXFParseError:
            portas = []

    cargas = [
        (c.x or 0.0, c.y or 0.0, c.potencia_w or 0.0)
        for c in componentes
        if str(c.tipo or "").startswith(("lampada", "tomada"))
    ]
    posicao = posicao_quadro(divisoes, cargas, portas)
    if posicao is None:
        raise HTTPException(status_code=422, detail="Não encontrei uma parede livre para o quadro numa divisão interior.")
    x, y, rotacao, divisao = posicao
    potencia_total = sum(p for _, _, p in cargas)
    tipo_fase = "trifasico" if potencia_total > POTENCIA_MAX_MONOFASICA_W else "monofasico"
    rotulo = json.dumps({
        "nome": "QE", "rotulo": "QE", "tipo_fase": tipo_fase,
        "incluir_idr": True, "incluir_dps": True, "quadro_pai_id": None,
    })
    quadro = models.Component(
        project_id=project_id, tipo="quadro", x=round(x, 4), y=round(y, 4),
        rotacao=rotacao, potencia_w=0.0, rotulo=rotulo,
    )
    db.add(quadro)
    db.flush()
    sem_quadro = db.query(models.Circuit).filter(
        models.Circuit.project_id == project_id, models.Circuit.quadro_id.is_(None)
    ).all()
    for circuito in sem_quadro:
        circuito.quadro_id = quadro.id
    db.commit()
    db.refresh(quadro)
    return {
        "criado": schemas.ComponentOut.model_validate(quadro),
        "divisao": divisao,
        "tipo_fase": tipo_fase,
        "potencia_total_w": round(potencia_total, 1),
        "circuitos_associados": len(sem_quadro),
    }


def _quadro_pai(quadro, quadros: list):
    """Quadro que alimenta um quadro parcial: o ``quadro_pai_id`` do rótulo ou, sem ele, o quadro geral."""
    try:
        pai_id = json.loads(quadro.rotulo or "{}").get("quadro_pai_id")
    except (TypeError, ValueError, AttributeError):
        pai_id = None
    pai = next((q for q in quadros if q.id == pai_id and q.id != quadro.id), None)
    return pai or next((q for q in quadros if q.tipo == "quadro" and q.id != quadro.id), None)


@router.post("/projects/{project_id}/connections/automaticas")
def tracar_eletrodutos_automaticos(project_id: int, db: Session = Depends(get_db)):
    """Liga por eletrodutos todos os pontos ao seu quadro (árvore de custo mínimo).

    O quadro de cada ponto é o do seu circuito; os pontos sem circuito (por ex.
    interruptores) ficam com o quadro do ponto com circuito mais perto na mesma
    divisão, ou com o quadro mais perto. O contador liga ao quadro geral e cada
    quadro parcial ao quadro que o alimenta. Os eletrodutos existentes mantêm-se.
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    todos = db.query(models.Component).filter(models.Component.project_id == project_id).all()
    quadros = [c for c in todos if c.tipo in ("quadro", "quadro_parcial")]
    if not quadros:
        raise HTTPException(status_code=422, detail="Coloque primeiro um quadro na planta (ou use o quadro automático).")
    quadros.sort(key=lambda q: (q.tipo != "quadro", q.id))  # quadro geral primeiro
    contadores = [c for c in todos if c.tipo == "contador"]
    pontos = [c for c in todos if c.tipo not in ("quadro", "quadro_parcial", "contador")]
    circuitos = {c.id: c for c in db.query(models.Circuit).filter(models.Circuit.project_id == project_id).all()}
    conexoes = db.query(models.Connection).filter(models.Connection.project_id == project_id).all()
    divisoes = _divisoes_do_projeto(db, project_id)
    ids_quadros = {q.id for q in quadros}

    quadro_de = {}
    for c in pontos:
        circuito = circuitos.get(c.circuit_id)
        if circuito is not None and circuito.quadro_id in ids_quadros:
            quadro_de[c.id] = circuito.quadro_id
    for c in pontos:
        if c.id in quadro_de:
            continue
        sala = divisao_em(divisoes, c.x or 0.0, c.y or 0.0)
        vizinhos = [o for o in pontos if o.id in quadro_de and sala is not None
                    and divisao_em(divisoes, o.x or 0.0, o.y or 0.0) == sala]
        if vizinhos:
            perto = min(vizinhos, key=lambda o: math.dist((c.x, c.y), (o.x, o.y)))
            quadro_de[c.id] = quadro_de[perto.id]
        else:
            quadro_de[c.id] = min(quadros, key=lambda q: math.dist((c.x, c.y), (q.x, q.y))).id

    ligados = {(con.origem_id, con.destino_id) for con in conexoes} | {(con.destino_id, con.origem_id) for con in conexoes}
    pares = []
    # Alimentações: contador → quadro geral, quadro parcial → quadro que o alimenta
    geral = next((q for q in quadros if q.tipo == "quadro"), None)
    for contador in contadores:
        if geral and not any(contador.id in par for par in ligados):
            pares.append((contador.id, geral.id))
    for quadro in quadros:
        if quadro.tipo == "quadro_parcial":
            pai = _quadro_pai(quadro, quadros)
            if pai and (pai.id, quadro.id) not in ligados:
                pares.append((pai.id, quadro.id))
    pares += tracar_eletrodutos(quadros, pontos, conexoes, quadro_de, divisoes)

    criadas = []
    for origem, destino in pares:
        conexao = models.Connection(
            project_id=project_id, origem_id=origem, destino_id=destino,
            localizacao="teto_parede", circuitos_bloqueados="[]",
        )
        db.add(conexao)
        criadas.append(conexao)
    db.commit()
    for conexao in criadas:
        db.refresh(conexao)
    comprimento = sum(
        math.dist((a.x, a.y), (b.x, b.y))
        for a, b in ((next(c for c in todos if c.id == con.origem_id), next(c for c in todos if c.id == con.destino_id)) for con in criadas)
    )
    return {
        "criadas": [schemas.ConnectionOut.model_validate(c) for c in criadas],
        "comprimento_m": round(comprimento, 1),
        "ja_existiam": len(conexoes),
    }


# ---------- Connections ----------

@router.post("/projects/{project_id}/connections", response_model=schemas.ConnectionOut)
def criar_conexao(project_id: int, payload: schemas.ConnectionCreate, db: Session = Depends(get_db)):
    # Validação: não permitir self-loop
    if payload.origem_id == payload.destino_id:
        raise HTTPException(status_code=400, detail="Não é possível ligar um componente a si mesmo.")

    # Validação: verificar que ambos os componentes existem e pertencem ao projeto
    origem = db.query(models.Component).filter(
        models.Component.id == payload.origem_id,
        models.Component.project_id == project_id,
    ).first()
    destino = db.query(models.Component).filter(
        models.Component.id == payload.destino_id,
        models.Component.project_id == project_id,
    ).first()
    if not origem or not destino:
        raise HTTPException(status_code=404, detail="Componente de origem ou destino não encontrado neste projeto.")

    # Validação: não permitir conexão duplicada (em qualquer direção)
    existente = db.query(models.Connection).filter(
        models.Connection.project_id == project_id,
        or_(
            and_(models.Connection.origem_id == payload.origem_id, models.Connection.destino_id == payload.destino_id),
            and_(models.Connection.origem_id == payload.destino_id, models.Connection.destino_id == payload.origem_id),
        )
    ).first()
    if existente:
        raise HTTPException(status_code=409, detail="Já existe uma conexão entre estes dois componentes.")

    data = payload.model_dump()
    if "circuitos_bloqueados" in data and isinstance(data["circuitos_bloqueados"], list):
        canonicos = _normalizar_circuitos_bloqueados(project_id, data["circuitos_bloqueados"], db)
        data["circuitos_bloqueados"] = json.dumps(canonicos)

    conexao = models.Connection(project_id=project_id, **data)
    db.add(conexao)
    db.commit()
    db.refresh(conexao)
    return conexao


@router.get("/projects/{project_id}/connections", response_model=List[schemas.ConnectionOut])
def listar_conexoes(project_id: int, db: Session = Depends(get_db)):
    return db.query(models.Connection).filter(models.Connection.project_id == project_id).all()


@router.patch("/connections/{connection_id}", response_model=schemas.ConnectionOut)
def atualizar_conexao(connection_id: int, payload: schemas.ConnectionUpdate, db: Session = Depends(get_db)):
    """Atualiza propriedades de uma conexão (ex: tipo_cabo, localizacao, circuitos_bloqueados, c1_x, c1_y)."""
    conexao = db.query(models.Connection).filter(models.Connection.id == connection_id).first()
    if not conexao:
        raise HTTPException(status_code=404, detail="Conexão não encontrada.")
    data = payload.model_dump(exclude_unset=True)
    if "circuitos_bloqueados" in data and isinstance(data["circuitos_bloqueados"], list):
        canonicos = _normalizar_circuitos_bloqueados(conexao.project_id, data["circuitos_bloqueados"], db)
        data["circuitos_bloqueados"] = json.dumps(canonicos)
    for campo, valor in data.items():
        setattr(conexao, campo, valor)
    db.commit()
    db.refresh(conexao)
    return conexao


@router.delete("/connections/{connection_id}")
def apagar_conexao(connection_id: int, db: Session = Depends(get_db)):
    conexao = db.query(models.Connection).filter(models.Connection.id == connection_id).first()
    if not conexao:
        raise HTTPException(status_code=404, detail="Conexão não encontrada.")
    db.delete(conexao)
    db.commit()
    return {"ok": True}


# ---------- Batch Delete ----------

@router.post("/components/batch-delete")
def apagar_componentes_batch(payload: schemas.BatchDeleteRequest, db: Session = Depends(get_db)):
    """Apaga múltiplos componentes de uma vez (e suas conexões associadas)."""
    if not payload.ids:
        return {"ok": True, "deleted": 0}
    try:
        # Apagar conexões associadas a qualquer dos componentes
        db.query(models.Connection).filter(
            (models.Connection.origem_id.in_(payload.ids)) |
            (models.Connection.destino_id.in_(payload.ids))
        ).delete(synchronize_session='fetch')
        # Apagar os componentes
        deleted = db.query(models.Component).filter(
            models.Component.id.in_(payload.ids)
        ).delete(synchronize_session='fetch')
        db.commit()
        return {"ok": True, "deleted": deleted}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Erro ao apagar componentes em lote: {str(e)}")


@router.post("/connections/batch-delete")
def apagar_conexoes_batch(payload: schemas.BatchDeleteRequest, db: Session = Depends(get_db)):
    """Apaga múltiplas conexões de uma vez."""
    if not payload.ids:
        return {"ok": True, "deleted": 0}
    try:
        deleted = db.query(models.Connection).filter(
            models.Connection.id.in_(payload.ids)
        ).delete(synchronize_session='fetch')
        db.commit()
        return {"ok": True, "deleted": deleted}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Erro ao apagar conexões em lote: {str(e)}")
