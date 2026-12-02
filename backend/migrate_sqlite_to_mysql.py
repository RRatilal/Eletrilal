"""
Script de migração de dados do antigo ficheiro SQLite (data/projeto.db) para MySQL.

Uso:
    cd backend
    python migrate_sqlite_to_mysql.py --sqlite-path ../data/projeto.db

Opções:
    --replace   Limpa as tabelas de destino antes de importar (use com cuidado).
    --dry-run   Lê a origem e mostra contagens sem escrever no destino.
    --target-url URL SQLAlchemy de destino (omissão: configuração de database.py/.env).
"""
import argparse
import json
import os
import sqlite3
from datetime import datetime
from typing import Optional

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import models
from database import BASE_DIR, DATABASE_URL, init_db


DEFAULT_SQLITE_PATH = os.path.abspath(os.path.join(BASE_DIR, "..", "data", "projeto.db"))


def _parse_datetime(valor):
    if valor is None or isinstance(valor, datetime):
        return valor
    texto = str(valor).strip()
    if not texto:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(texto, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_fases(valor):
    if valor is None or valor == "":
        return []
    if isinstance(valor, list):
        return valor
    try:
        dados = json.loads(valor)
        return dados if isinstance(dados, list) else []
    except (TypeError, ValueError):
        return []


def _colunas_tabela(sqlite_conn: sqlite3.Connection, tabela: str) -> set:
    rows = sqlite_conn.execute(f"PRAGMA table_info('{tabela}')").fetchall()
    return {row[1] for row in rows}


def _ler_tabela_sqlite(sqlite_conn: sqlite3.Connection, tabela: str) -> list:
    existe = sqlite_conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (tabela,),
    ).fetchone()
    if not existe:
        return []
    sqlite_conn.row_factory = sqlite3.Row
    rows = sqlite_conn.execute(f"SELECT * FROM `{tabela}`").fetchall()
    return [dict(r) for r in rows]


def migrar_sqlite_para_destino(
    sqlite_path: str,
    target_url: Optional[str] = None,
    replace: bool = False,
    dry_run: bool = False,
) -> dict:
    """Migra todos os dados de uma base SQLite antiga para a base de destino."""
    if not os.path.exists(sqlite_path):
        raise FileNotFoundError(f"Ficheiro SQLite não encontrado: {sqlite_path}")

    src_conn = sqlite3.connect(sqlite_path)
    try:
        projetos = _ler_tabela_sqlite(src_conn, "projects")
        rooms = _ler_tabela_sqlite(src_conn, "rooms")
        componentes = _ler_tabela_sqlite(src_conn, "components")
        circuitos = _ler_tabela_sqlite(src_conn, "circuits")
        conexoes = _ler_tabela_sqlite(src_conn, "connections")
    finally:
        src_conn.close()

    resumo = {
        "projects": len(projetos),
        "rooms": len(rooms),
        "components": len(componentes),
        "circuits": len(circuitos),
        "connections": len(conexoes),
        "dry_run": dry_run,
    }
    if dry_run:
        return resumo

    url = target_url or DATABASE_URL
    if url.startswith("sqlite"):
        target_engine = create_engine(url, connect_args={"check_same_thread": False})
    else:
        target_engine = create_engine(url, pool_pre_ping=True, pool_recycle=3600)

    init_db(target_engine=target_engine)
    TargetSession = sessionmaker(autocommit=False, autoflush=False, bind=target_engine)
    db = TargetSession()
    try:
        existentes = db.query(models.Project).count()
        if existentes > 0 and not replace:
            raise RuntimeError(
                f"A base de destino já contém {existentes} projeto(s). "
                "Use --replace para substituir os dados existentes."
            )

        if replace:
            # Apaga em ordem inversa das chaves estrangeiras e quebra o ciclo components<->circuits
            db.query(models.Connection).delete()
            db.query(models.Component).update({models.Component.circuit_id: None})
            db.query(models.Circuit).update({models.Circuit.quadro_id: None})
            db.query(models.Circuit).delete()
            db.query(models.Component).delete()
            db.query(models.Room).delete()
            db.query(models.Project).delete()
            db.flush()

        for row in projetos:
            db.add(models.Project(
                id=row["id"],
                nome=row.get("nome") or f"Projeto {row['id']}",
                criado_em=_parse_datetime(row.get("criado_em")),
                atualizado_em=_parse_datetime(row.get("atualizado_em")),
                dxf_original_path=row.get("dxf_original_path"),
            ))
        db.flush()

        for row in rooms:
            db.add(models.Room(
                id=row["id"],
                project_id=row["project_id"],
                nome=row.get("nome"),
                poligono_geojson=row["poligono_geojson"],
            ))
        db.flush()

        # Passo 1 do ciclo components <-> circuits: inserir componentes sem circuit_id
        comp_circuit_map = {}
        for row in componentes:
            if row.get("circuit_id") is not None:
                comp_circuit_map[row["id"]] = row["circuit_id"]
            db.add(models.Component(
                id=row["id"],
                project_id=row["project_id"],
                circuit_id=None,
                tipo=row["tipo"],
                x=float(row.get("x") or 0.0),
                y=float(row.get("y") or 0.0),
                rotacao=float(row.get("rotacao") or 0.0),
                scale_x=float(row["scale_x"]) if row.get("scale_x") is not None else 1.0,
                scale_y=float(row["scale_y"]) if row.get("scale_y") is not None else 1.0,
                potencia_w=float(row.get("potencia_w") or 0.0),
                rotulo=row.get("rotulo"),
            ))
        db.flush()

        circuit_ids_validos = set()
        for row in circuitos:
            circuit_ids_validos.add(row["id"])
            fase_val = row.get("fase") or "monofasico"
            db.add(models.Circuit(
                id=row["id"],
                project_id=row["project_id"],
                nome=row.get("nome") or f"Circuito {row['id']}",
                numero=row.get("numero"),
                disjuntor_amperagem=row.get("disjuntor_amperagem"),
                cabo_bitola_mm2=row.get("cabo_bitola_mm2"),
                fase=fase_val if fase_val in ("monofasico", "bifasico", "trifasico") else "monofasico",
                fases=_parse_fases(row.get("fases")),
                temperatura_c=float(row["temperatura_c"]) if row.get("temperatura_c") is not None else 30.0,
                queda_tensao_max_pct=float(row["queda_tensao_max_pct"]) if row.get("queda_tensao_max_pct") is not None else 4.0,
                quadro_id=row.get("quadro_id"),
            ))
        db.flush()

        # Passo 2 do ciclo: restaurar circuit_id nos componentes
        for comp_id, circ_id in comp_circuit_map.items():
            if circ_id in circuit_ids_validos:
                db.query(models.Component).filter(models.Component.id == comp_id).update(
                    {models.Component.circuit_id: circ_id}
                )
        db.flush()

        for row in conexoes:
            loc = row.get("localizacao")
            if loc not in ("teto_parede", "subterraneo"):
                loc = "teto_parede"
            bloq = row.get("circuitos_bloqueados")
            if isinstance(bloq, list):
                bloq = json.dumps(bloq)
            elif bloq is None:
                bloq = "[]"
            db.add(models.Connection(
                id=row["id"],
                project_id=row["project_id"],
                origem_id=row["origem_id"],
                destino_id=row["destino_id"],
                tipo_cabo=row.get("tipo_cabo"),
                localizacao=loc,
                circuitos_bloqueados=bloq,
                c1_x=row.get("c1_x"),
                c1_y=row.get("c1_y"),
            ))
        db.commit()

        if target_engine.dialect.name == "mysql":
            with target_engine.begin() as conn:
                for tabela in ("projects", "rooms", "components", "circuits", "connections"):
                    max_id = conn.execute(text(f"SELECT COALESCE(MAX(id), 0) FROM `{tabela}`")).scalar() or 0
                    conn.execute(text(f"ALTER TABLE `{tabela}` AUTO_INCREMENT = {int(max_id) + 1}"))
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return resumo


def main():
    parser = argparse.ArgumentParser(description="Migra dados de SQLite (projeto.db) para MySQL.")
    parser.add_argument(
        "--sqlite-path",
        default=DEFAULT_SQLITE_PATH,
        help=f"Caminho para o ficheiro SQLite (omissão: {DEFAULT_SQLITE_PATH})",
    )
    parser.add_argument(
        "--target-url",
        default=None,
        help="URL SQLAlchemy de destino (omissão: configuração MySQL em backend/.env)",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Substitui dados já existentes na base de destino.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Lê apenas a base SQLite e imprime os totais sem alterar o destino.",
    )
    args = parser.parse_args()

    resumo = migrar_sqlite_para_destino(
        sqlite_path=args.sqlite_path,
        target_url=args.target_url,
        replace=args.replace,
        dry_run=args.dry_run,
    )
    acao = "Pré-visualização (dry-run)" if args.dry_run else "Migração concluída"
    print(f"{acao}: {resumo}")


if __name__ == "__main__":
    main()
