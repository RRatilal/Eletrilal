"""
Conexão com a base de dados (MySQL por omissão; suporta SQLite via DATABASE_URL).
Lê configuração de variáveis de ambiente (ou de backend/.env).
"""
import os
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import StaticPool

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

if DATABASE_URL.startswith("sqlite"):
    _engine_kwargs = {
        "connect_args": {"check_same_thread": False},
    }
    if ":memory:" in DATABASE_URL:
        _engine_kwargs["poolclass"] = StaticPool
    engine = create_engine(DATABASE_URL, **_engine_kwargs)
else:
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_recycle=3600,
    )


def init_db(target_engine=None):
    """
    Executado no arranque da aplicação: cria tabelas,
    aplica migrações de colunas e garante os índices FK (MySQL ou SQLite).
    """
    bind_engine = target_engine or engine
    Base.metadata.create_all(bind=bind_engine)
    dialect_name = bind_engine.dialect.name
    with bind_engine.begin() as conn:
        # Migração automática: adicionar colunas novas se não existirem
        _migrar_coluna(conn, "circuits", "temperatura_c", "FLOAT DEFAULT 30.0", dialect_name)
        _migrar_coluna(conn, "circuits", "queda_tensao_max_pct", "FLOAT DEFAULT 4.0", dialect_name)
        _migrar_coluna(conn, "circuits", "quadro_id", "INT NULL", dialect_name)
        _migrar_coluna(conn, "circuits", "numero", "INT NULL", dialect_name)
        _migrar_coluna(conn, "circuits", "fases", "JSON NULL", dialect_name)
        _migrar_coluna(conn, "connections", "localizacao", "VARCHAR(50) DEFAULT 'teto_parede'", dialect_name)
        _migrar_coluna(conn, "connections", "circuitos_bloqueados", "TEXT", dialect_name)
        _migrar_coluna(conn, "connections", "c1_x", "FLOAT NULL", dialect_name)
        _migrar_coluna(conn, "connections", "c1_y", "FLOAT NULL", dialect_name)
        _migrar_coluna(conn, "components", "scale_x", "FLOAT DEFAULT 1.0", dialect_name)
        _migrar_coluna(conn, "components", "scale_y", "FLOAT DEFAULT 1.0", dialect_name)

        # Migração automática: garantir índices para as chaves estrangeiras
        _criar_indice(conn, "rooms", "project_id", "idx_rooms_project_id", dialect_name)
        _criar_indice(conn, "circuits", "project_id", "idx_circuits_project_id", dialect_name)
        _criar_indice(conn, "circuits", "quadro_id", "idx_circuits_quadro_id", dialect_name)
        _criar_indice(conn, "components", "project_id", "idx_components_project_id", dialect_name)
        _criar_indice(conn, "components", "circuit_id", "idx_components_circuit_id", dialect_name)
        _criar_indice(conn, "connections", "project_id", "idx_connections_project_id", dialect_name)
        _criar_indice(conn, "connections", "origem_id", "idx_connections_origem_id", dialect_name)
        _criar_indice(conn, "connections", "destino_id", "idx_connections_destino_id", dialect_name)


def _tipo_sqlite(tipo_def):
    """Adapta definições de coluna MySQL para SQLite em migrações leves."""
    return tipo_def.replace("INT NULL", "INTEGER").replace("JSON NULL", "TEXT")


def _migrar_coluna(conn, tabela, coluna, tipo_def, dialect_name="mysql"):
    """Adiciona coluna a uma tabela se ela ainda não existir."""
    colunas_existentes = {col["name"] for col in inspect(conn).get_columns(tabela)}
    if coluna not in colunas_existentes:
        definicao = _tipo_sqlite(tipo_def) if dialect_name == "sqlite" else tipo_def
        conn.execute(text(f"ALTER TABLE `{tabela}` ADD COLUMN `{coluna}` {definicao};"))


def _criar_indice(conn, tabela, coluna, nome_indice, dialect_name="mysql"):
    """Cria um índice numa coluna de uma tabela se ainda não existir índice nessa coluna."""
    indices = inspect(conn).get_indexes(tabela)
    existe = any(
        idx.get("name") == nome_indice or coluna in (idx.get("column_names") or [])
        for idx in indices
    )
    if not existe:
        if dialect_name == "sqlite":
            conn.execute(text(f"CREATE INDEX IF NOT EXISTS `{nome_indice}` ON `{tabela}` (`{coluna}`);"))
        else:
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
