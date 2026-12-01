"""
Conexão com a base de dados MySQL.
Lê configuração de variáveis de ambiente (ou de backend/.env).
"""
import os
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

MYSQL_HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
MYSQL_PORT = os.environ.get("MYSQL_PORT", "3306")
MYSQL_USER = os.environ.get("MYSQL_USER", "root")
MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.environ.get("MYSQL_DATABASE", "electrilal")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    (
        f"mysql+pymysql://{quote_plus(MYSQL_USER)}:{quote_plus(MYSQL_PASSWORD)}"
        f"@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}?charset=utf8mb4"
    ),
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
)


def init_db():
    """
    Executado uma vez no arranque da aplicação: cria tabelas,
    aplica migrações de colunas e garante os índices FK no MySQL.
    """
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        # Migração automática: adicionar colunas novas se não existirem
        _migrar_coluna(conn, "circuits", "temperatura_c", "FLOAT DEFAULT 30.0")
        _migrar_coluna(conn, "circuits", "queda_tensao_max_pct", "FLOAT DEFAULT 4.0")
        _migrar_coluna(conn, "circuits", "quadro_id", "INT NULL")
        _migrar_coluna(conn, "circuits", "numero", "INT NULL")
        _migrar_coluna(conn, "circuits", "fases", "JSON NULL")
        _migrar_coluna(conn, "connections", "localizacao", "VARCHAR(50) DEFAULT 'teto_parede'")
        _migrar_coluna(conn, "connections", "circuitos_bloqueados", "TEXT")
        _migrar_coluna(conn, "connections", "c1_x", "FLOAT NULL")
        _migrar_coluna(conn, "connections", "c1_y", "FLOAT NULL")
        _migrar_coluna(conn, "components", "scale_x", "FLOAT DEFAULT 1.0")
        _migrar_coluna(conn, "components", "scale_y", "FLOAT DEFAULT 1.0")

        # Migração automática: garantir índices para as chaves estrangeiras
        _criar_indice(conn, "rooms", "project_id", "idx_rooms_project_id")
        _criar_indice(conn, "circuits", "project_id", "idx_circuits_project_id")
        _criar_indice(conn, "circuits", "quadro_id", "idx_circuits_quadro_id")
        _criar_indice(conn, "components", "project_id", "idx_components_project_id")
        _criar_indice(conn, "components", "circuit_id", "idx_components_circuit_id")
        _criar_indice(conn, "connections", "project_id", "idx_connections_project_id")
        _criar_indice(conn, "connections", "origem_id", "idx_connections_origem_id")
        _criar_indice(conn, "connections", "destino_id", "idx_connections_destino_id")


def _migrar_coluna(conn, tabela, coluna, tipo_def):
    """Adiciona coluna a uma tabela MySQL se ela ainda não existir."""
    existe = conn.execute(
        text(
            "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :tabela AND COLUMN_NAME = :coluna"
        ),
        {"tabela": tabela, "coluna": coluna},
    ).scalar()
    if not existe:
        conn.execute(text(f"ALTER TABLE `{tabela}` ADD COLUMN `{coluna}` {tipo_def};"))


def _criar_indice(conn, tabela, coluna, nome_indice):
    """Cria um índice numa coluna de uma tabela MySQL se ainda não existir índice nessa coluna."""
    existe = conn.execute(
        text(
            "SELECT COUNT(*) FROM INFORMATION_SCHEMA.STATISTICS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :tabela "
            "AND (INDEX_NAME = :nome_indice OR COLUMN_NAME = :coluna)"
        ),
        {"tabela": tabela, "nome_indice": nome_indice, "coluna": coluna},
    ).scalar()
    if not existe:
        conn.execute(text(f"CREATE INDEX `{nome_indice}` ON `{tabela}` (`{coluna}`);"))


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """Dependency do FastAPI: abre e fecha a sessão por request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
