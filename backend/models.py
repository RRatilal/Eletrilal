"""
Modelos SQLAlchemy - definem as tabelas da base de dados.
"""
# pyrefly: ignore [missing-import]
from sqlalchemy import (
    Column, Integer, String, Float, ForeignKey, DateTime, Text
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.types import JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(255), nullable=False)
    criado_em = Column(DateTime(timezone=True), server_default=func.now())
    atualizado_em = Column(DateTime(timezone=True), onupdate=func.now())
    dxf_original_path = Column(String(512), nullable=True)

    rooms = relationship("Room", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)
    components = relationship("Component", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)
    circuits = relationship("Circuit", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)
    connections = relationship("Connection", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)
    anotacoes = relationship("Anotacao", back_populates="project", cascade="all, delete-orphan", passive_deletes=True)


class Room(Base):
    """Divisões/compartimentos extraídos do DXF."""
    __tablename__ = "rooms"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    nome = Column(String(255), nullable=True)
    poligono_geojson = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=False)  # guardado como string JSON

    project = relationship("Project", back_populates="rooms")


class Circuit(Base):
    """Circuito elétrico: agrupa componentes e define o disjuntor/cabo."""
    __tablename__ = "circuits"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    nome = Column(String(255), nullable=False)
    numero = Column(Integer, nullable=True)      # número de identificação no quadro (ex: 1, 2, 13)
    disjuntor_amperagem = Column(Float, nullable=True)
    cabo_bitola_mm2 = Column(Float, nullable=True)
    fase = Column(String(50), nullable=False, default="monofasico")  # monofasico | bifasico | trifasico
    fases = Column(JSON, default=list)  # fases físicas: L1/L2/L3
    temperatura_c = Column(Float, default=30.0)        # Temperatura ambiente (°C)
    queda_tensao_max_pct = Column(Float, default=4.0)  # Queda de tensão máxima (%)
    quadro_id = Column(Integer, ForeignKey("components.id", ondelete="SET NULL", use_alter=True, name="fk_circuits_quadro_id"), nullable=True, index=True)

    project = relationship("Project", back_populates="circuits")
    components = relationship("Component", back_populates="circuit", foreign_keys="Component.circuit_id")
    quadro = relationship("Component", foreign_keys=[quadro_id])


class Component(Base):
    """Componente elétrico: tomada, interruptor, luminária, quadro, etc."""
    __tablename__ = "components"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    circuit_id = Column(Integer, ForeignKey("circuits.id", ondelete="SET NULL"), nullable=True, index=True)

    tipo = Column(String(100), nullable=False)  # tomada | interruptor | luminaria | quadro
    x = Column(Float, nullable=False)
    y = Column(Float, nullable=False)
    rotacao = Column(Float, default=0.0)
    scale_x = Column(Float, default=1.0)
    scale_y = Column(Float, default=1.0)
    potencia_w = Column(Float, default=0.0)
    rotulo = Column(Text, nullable=True)  # ex: "Tomada Cozinha 1" ou JSON de config do quadro

    project = relationship("Project", back_populates="components")
    circuit = relationship("Circuit", back_populates="components", foreign_keys=[circuit_id])


class Connection(Base):
    """Ligação (conduto) entre dois componentes."""
    __tablename__ = "connections"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    origem_id = Column(Integer, ForeignKey("components.id", ondelete="CASCADE"), nullable=False, index=True)
    destino_id = Column(Integer, ForeignKey("components.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo_cabo = Column(String(100), nullable=True)  # ex: "2.5mm2"
    localizacao = Column(String(50), default="teto_parede")  # teto_parede | subterraneo
    circuitos_bloqueados = Column(Text, default="[]")   # JSON array string ex: '["1", "3"]'
    c1_x = Column(Float, nullable=True)  # Ponto de controlo X (curva Bezier)
    c1_y = Column(Float, nullable=True)  # Ponto de controlo Y (curva Bezier)

    project = relationship("Project", back_populates="connections")


class Anotacao(Base):
    """Cota ou texto desenhado sobre a planta.

    ``dados`` (JSON, metros no referencial da planta):
    - cota: {"x1", "y1", "x2", "y2"}
    - texto: {"x", "y", "texto", "tamanho"} (tamanho = altura da letra em m)
    """
    __tablename__ = "anotacoes"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    tipo = Column(String(20), nullable=False)  # cota | texto
    dados = Column(JSON, nullable=False)

    project = relationship("Project", back_populates="anotacoes")
