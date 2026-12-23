"""
Anotações sobre a planta: cotas (medidas entre dois pontos) e textos.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
import schemas
from database import get_db

router = APIRouter(tags=["anotacoes"])


@router.get("/projects/{project_id}/anotacoes", response_model=List[schemas.AnotacaoOut])
def listar_anotacoes(project_id: int, db: Session = Depends(get_db)):
    return db.query(models.Anotacao).filter(models.Anotacao.project_id == project_id).order_by(models.Anotacao.id).all()


@router.post("/projects/{project_id}/anotacoes", response_model=schemas.AnotacaoOut)
def criar_anotacao(project_id: int, payload: schemas.AnotacaoCreate, db: Session = Depends(get_db)):
    if not db.query(models.Project).filter(models.Project.id == project_id).first():
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    anotacao = models.Anotacao(project_id=project_id, tipo=payload.tipo, dados=payload.dados)
    db.add(anotacao)
    db.commit()
    db.refresh(anotacao)
    return anotacao


@router.patch("/anotacoes/{anotacao_id}", response_model=schemas.AnotacaoOut)
def atualizar_anotacao(anotacao_id: int, payload: schemas.AnotacaoUpdate, db: Session = Depends(get_db)):
    anotacao = db.query(models.Anotacao).filter(models.Anotacao.id == anotacao_id).first()
    if not anotacao:
        raise HTTPException(status_code=404, detail="Anotação não encontrada.")
    try:
        anotacao.dados = schemas._validar_dados_anotacao(anotacao.tipo, payload.dados)
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro))
    db.commit()
    db.refresh(anotacao)
    return anotacao


@router.delete("/anotacoes/{anotacao_id}")
def apagar_anotacao(anotacao_id: int, db: Session = Depends(get_db)):
    anotacao = db.query(models.Anotacao).filter(models.Anotacao.id == anotacao_id).first()
    if not anotacao:
        raise HTTPException(status_code=404, detail="Anotação não encontrada.")
    db.delete(anotacao)
    db.commit()
    return {"ok": True}
