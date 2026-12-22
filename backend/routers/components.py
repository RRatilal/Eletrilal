"""
Endpoints de CRUD para componentes, conexões e operações em lote.
"""
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db
from electrical.routing import normalizar_circuitos_bloqueados as _normalizar_circuitos_bloqueados

router = APIRouter(tags=["components"])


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
