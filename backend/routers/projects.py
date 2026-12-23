"""
Endpoints de CRUD: projetos, divisões (rooms) e circuitos.
"""
import json
import os
from types import SimpleNamespace
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from shapely.geometry import Polygon, shape
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db
from dxf_parser import DXFParseError, extrair_divisoes, extrair_geometria
from electrical.phases import validar_fase_do_circuito

router = APIRouter(tags=["projects"])


def proximo_numero_circuito(db: Session, project_id: int) -> int:
    """Próximo número de circuito livre no projeto (numeração sequencial)."""
    maior = db.query(func.max(models.Circuit.numero)).filter(
        models.Circuit.project_id == project_id
    ).scalar()
    return int(maior or 0) + 1


# ---------- Projects ----------
@router.post("/projects", response_model=schemas.ProjectOut)
def criar_projeto(payload: schemas.ProjectCreate, db: Session = Depends(get_db)):
    projeto = models.Project(nome=payload.nome)
    db.add(projeto)
    db.commit()
    db.refresh(projeto)
    return projeto


@router.get("/projects", response_model=List[schemas.ProjectOut])
def listar_projetos(db: Session = Depends(get_db)):
    return db.query(models.Project).order_by(models.Project.atualizado_em.desc()).all()


@router.get("/projects/{project_id}", response_model=schemas.ProjectOut)
def obter_projeto(project_id: int, db: Session = Depends(get_db)):
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    return projeto


@router.patch("/projects/{project_id}", response_model=schemas.ProjectOut)
def atualizar_projeto(project_id: int, payload: schemas.ProjectUpdate, db: Session = Depends(get_db)):
    """Muda o nome do projeto (editável na barra superior do editor)."""
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    projeto.nome = payload.nome
    db.commit()
    db.refresh(projeto)
    return projeto


@router.get("/projects/{project_id}/geometry")
def obter_geometria(project_id: int, db: Session = Depends(get_db)):
    """
    Retorna a geometria DXF do projeto re-processada a partir do ficheiro original.
    Isto permite que a planta persista mesmo após limpar o autosave/browser.
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")

    if not projeto.dxf_original_path:
        raise HTTPException(status_code=404, detail="Este projeto não tem ficheiro DXF associado.")

    if not os.path.exists(projeto.dxf_original_path):
        raise HTTPException(status_code=404, detail="O ficheiro DXF original já não existe em disco.")

    try:
        geometria = extrair_geometria(projeto.dxf_original_path)
    except DXFParseError as e:
        raise HTTPException(status_code=422, detail=f"Erro ao re-processar o DXF: {str(e)}")

    return {
        "project_id": project_id,
        "geometria": geometria,
    }


@router.delete("/projects/{project_id}")
def apagar_projeto(project_id: int, db: Session = Depends(get_db)):
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")

    # Apaga o arquivo DXF associado para evitar fugas de armazenamento
    if projeto.dxf_original_path and os.path.exists(projeto.dxf_original_path):
        try:
            os.remove(projeto.dxf_original_path)
        except Exception:
            pass  # Prossegue se o ficheiro já não existir ou estiver bloqueado

    db.delete(projeto)
    db.commit()
    return {"ok": True}


# ---------- Rooms (divisões) ----------
@router.get("/projects/{project_id}/rooms", response_model=List[schemas.RoomOut])
def listar_rooms(project_id: int, db: Session = Depends(get_db)):
    return db.query(models.Room).filter(models.Room.project_id == project_id).all()


@router.post("/projects/{project_id}/rooms", response_model=schemas.RoomOut)
def criar_room(project_id: int, payload: schemas.RoomCreate, db: Session = Depends(get_db)):
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    room = models.Room(project_id=project_id, **payload.model_dump())
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.post("/projects/{project_id}/rooms/importar-dxf")
def importar_divisoes_dxf(project_id: int, db: Session = Depends(get_db)):
    """Cria divisões a partir dos contornos e rótulos que o DXF original já traz.

    Não duplica: uma divisão cujo interior já está coberto por uma divisão do
    projeto é ignorada. Nomes repetidos recebem um número ("W.c 2").
    """
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    if not projeto.dxf_original_path or not os.path.exists(projeto.dxf_original_path):
        raise HTTPException(status_code=404, detail="Este projeto não tem ficheiro DXF associado.")
    try:
        divisoes = extrair_divisoes(projeto.dxf_original_path)
    except DXFParseError as e:
        raise HTTPException(status_code=422, detail=f"Erro ao ler as divisões do DXF: {str(e)}")

    existentes = db.query(models.Room).filter(models.Room.project_id == project_id).all()
    poligonos = []
    for room in existentes:
        try:
            poligonos.append(shape(json.loads(room.poligono_geojson)))
        except Exception:
            continue
    nomes = {room.nome for room in existentes}

    criadas, ignoradas = [], 0
    for divisao in divisoes:
        poligono = Polygon(divisao["coordenadas"])
        if any(p.contains(poligono.representative_point()) for p in poligonos):
            ignoradas += 1
            continue
        nome, n = divisao["nome"], 2
        while nome in nomes:
            nome, n = f"{divisao['nome']} {n}", n + 1
        nomes.add(nome)
        geojson = {"type": "Polygon", "coordinates": [divisao["coordenadas"]]}
        room = models.Room(project_id=project_id, nome=nome, poligono_geojson=json.dumps(geojson))
        db.add(room)
        criadas.append(room)
        poligonos.append(poligono)
    db.commit()
    for room in criadas:
        db.refresh(room)
    return {
        "detetadas": len(divisoes),
        "ignoradas": ignoradas,
        "criadas": [schemas.RoomOut.model_validate(room) for room in criadas],
    }


@router.patch("/rooms/{room_id}", response_model=schemas.RoomOut)
def atualizar_room(room_id: int, payload: schemas.RoomUpdate, db: Session = Depends(get_db)):
    room = db.query(models.Room).filter(models.Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Divisão não encontrada.")
    for campo, valor in payload.model_dump(exclude_unset=True).items():
        setattr(room, campo, valor)
    db.commit()
    db.refresh(room)
    return room


@router.delete("/rooms/{room_id}")
def apagar_room(room_id: int, db: Session = Depends(get_db)):
    room = db.query(models.Room).filter(models.Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Divisão não encontrada.")
    db.delete(room)
    db.commit()
    return {"ok": True}


@router.post("/rooms/batch-delete")
def apagar_rooms_batch(payload: schemas.BatchDeleteRequest, db: Session = Depends(get_db)):
    """Apaga múltiplas divisões de uma vez."""
    if not payload.ids:
        return {"ok": True, "deleted": 0}
    try:
        deleted = db.query(models.Room).filter(
            models.Room.id.in_(payload.ids)
        ).delete(synchronize_session='fetch')
        db.commit()
        return {"ok": True, "deleted": deleted}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Erro ao apagar divisões em lote: {str(e)}")


# ---------- Circuits ----------
@router.post("/projects/{project_id}/circuits", response_model=schemas.CircuitOut)
def criar_circuito(project_id: int, payload: schemas.CircuitCreate, db: Session = Depends(get_db)):
    projeto = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not projeto:
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    if not payload.quadro_id:
        raise HTTPException(status_code=422, detail="Todo circuito deve estar associado a um quadro.")
    quadro = db.query(models.Component).filter(
        models.Component.id == payload.quadro_id,
        models.Component.project_id == project_id,
        models.Component.tipo.in_(("quadro", "quadro_parcial")),
    ).first()
    if not quadro:
        raise HTTPException(status_code=422, detail="Quadro inválido para este projeto.")
    validar_fase_do_circuito(payload, quadro)
    dados = payload.model_dump()
    if dados.get("numero") is None:
        dados["numero"] = proximo_numero_circuito(db, project_id)
    circuito = models.Circuit(project_id=project_id, **dados)
    db.add(circuito)
    db.commit()
    db.refresh(circuito)
    return circuito


@router.get("/projects/{project_id}/circuits", response_model=List[schemas.CircuitOut])
def listar_circuitos(project_id: int, db: Session = Depends(get_db)):
    return db.query(models.Circuit).filter(models.Circuit.project_id == project_id).all()


@router.patch("/circuits/{circuit_id}", response_model=schemas.CircuitOut)
def atualizar_circuito(circuit_id: int, payload: schemas.CircuitUpdate, db: Session = Depends(get_db)):
    circuito = db.query(models.Circuit).filter(models.Circuit.id == circuit_id).first()
    if not circuito:
        raise HTTPException(status_code=404, detail="Circuito não encontrado.")
    dados = payload.model_dump(exclude_unset=True)
    quadro_id = dados.get("quadro_id", circuito.quadro_id)
    fase = dados.get("fase", circuito.fase)
    fases = dados.get("fases", circuito.fases)
    if not quadro_id:
        raise HTTPException(status_code=422, detail="Todo circuito deve estar associado a um quadro.")
    quadro = db.query(models.Component).filter(
        models.Component.id == quadro_id,
        models.Component.project_id == circuito.project_id,
        models.Component.tipo.in_(("quadro", "quadro_parcial")),
    ).first()
    if not quadro:
        raise HTTPException(status_code=422, detail="Quadro inválido para este projeto.")
    validar_fase_do_circuito(SimpleNamespace(fase=fase, fases=fases), quadro)
    for campo, valor in dados.items():
        setattr(circuito, campo, valor)
    db.commit()
    db.refresh(circuito)
    return circuito


@router.delete("/circuits/{circuit_id}")
def apagar_circuito(circuit_id: int, db: Session = Depends(get_db)):
    circuito = db.query(models.Circuit).filter(models.Circuit.id == circuit_id).first()
    if not circuito:
        raise HTTPException(status_code=404, detail="Circuito não encontrado.")
    # Remover a associação de componentes a este circuito antes de apagar
    db.query(models.Component).filter(models.Component.circuit_id == circuit_id).update(
        {models.Component.circuit_id: None}
    )
    db.delete(circuito)
    db.commit()
    return {"ok": True}
