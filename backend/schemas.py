"""
Schemas Pydantic - validação de entrada/saída da API.
"""
import json
from datetime import datetime
from typing import Optional, List, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from shapely.geometry import shape

TipoComponente = Literal[
    # Originais
    "tomada", "interruptor", "lampada", "quadro", "quadro_parcial",
    # Entrada de energia
    "contador",
    # Lâmpadas
    "lampada_simples", "lampada_arandela", "lampada_spot", "lampada_tubular", "lampada_led", "lampada_led_fita", "lampada_pendente", "lampada_jardim",
    # Tomadas
    "tomada_baixa", "tomada_media", "tomada_alta", "tomada_trifasica", "tomada_sensor", "tomada_dupla", "tomada_tripla",
    # Comunicações
    "telefonia", "dados", "tv", "campainha", "camera",
    # Caixas de Passagem
    "caixa_passagem", "passagem_sobe", "passagem_desce",
    # Interruptores
    "interruptor_simples", "interruptor_duplo", "interruptor_triplo", "interruptor_intermediario", "interruptor_paralelo", "interruptor_dimmer", "interruptor_pulsador"
]
TipoFase = Literal["monofasico", "bifasico", "trifasico"]
TipoFaseRede = Literal["L1", "L2", "L3"]
LocalizacaoConduto = Literal["teto_parede", "subterraneo"]


def _validar_nome_nao_vazio(valor: Optional[str]) -> Optional[str]:
    if valor is None:
        return None
    texto = valor.strip()
    if not texto:
        raise ValueError("O nome não pode ser vazio.")
    return texto


def _validar_poligono_geojson(valor: Optional[str]) -> Optional[str]:
    if valor is None:
        return None
    try:
        geo = json.loads(valor)
    except (TypeError, ValueError) as erro:
        raise ValueError("poligono_geojson deve ser JSON válido.") from erro
    if not isinstance(geo, dict) or geo.get("type") not in ("Polygon", "MultiPolygon"):
        raise ValueError("poligono_geojson deve ser uma geometria GeoJSON Polygon ou MultiPolygon.")
    try:
        geom = shape(geo)
    except Exception as erro:
        raise ValueError("poligono_geojson contém coordenadas inválidas.") from erro
    if geom.is_empty:
        raise ValueError("poligono_geojson não pode ser vazio.")
    return valor


# ---------- Project ----------
class ProjectCreate(BaseModel):
    nome: str = Field(..., min_length=1, max_length=255)

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: str) -> str:
        return _validar_nome_nao_vazio(v)


class ProjectUpdate(BaseModel):
    nome: str = Field(..., min_length=1, max_length=255)

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: str) -> str:
        return _validar_nome_nao_vazio(v)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    criado_em: datetime
    atualizado_em: Optional[datetime] = None
    dxf_original_path: Optional[str] = None


# ---------- Room ----------
class RoomCreate(BaseModel):
    nome: Optional[str] = Field(default=None, max_length=255)
    poligono_geojson: str

    @field_validator("poligono_geojson")
    @classmethod
    def validar_geojson(cls, v: str) -> str:
        return _validar_poligono_geojson(v)


class RoomUpdate(BaseModel):
    nome: Optional[str] = Field(default=None, max_length=255)
    poligono_geojson: Optional[str] = None

    @field_validator("poligono_geojson")
    @classmethod
    def validar_geojson(cls, v: Optional[str]) -> Optional[str]:
        return _validar_poligono_geojson(v)


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    nome: Optional[str] = None
    poligono_geojson: str


# ---------- Circuit ----------
class CircuitCreate(BaseModel):
    nome: str = Field(..., min_length=1, max_length=255)
    numero: Optional[int] = Field(default=None, ge=1)
    # Mantido para compatibilidade; o cálculo deriva o tipo da lista fases.
    fase: TipoFase = "monofasico"
    fases: Optional[List[TipoFaseRede]] = None
    disjuntor_amperagem: Optional[float] = Field(default=None, gt=0)
    cabo_bitola_mm2: Optional[float] = Field(default=None, gt=0)
    temperatura_c: float = Field(default=30.0, ge=-20.0, le=100.0)
    queda_tensao_max_pct: float = Field(default=4.0, gt=0.0, le=100.0)
    quadro_id: Optional[int] = Field(default=None, gt=0)

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: str) -> str:
        return _validar_nome_nao_vazio(v)


class CircuitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    nome: str
    numero: Optional[int] = None
    fase: TipoFase = "monofasico"
    fases: Optional[List[TipoFaseRede]] = None
    disjuntor_amperagem: Optional[float] = None
    cabo_bitola_mm2: Optional[float] = None
    temperatura_c: Optional[float] = 30.0
    queda_tensao_max_pct: Optional[float] = 4.0
    quadro_id: Optional[int] = None

    @field_validator("fase", mode="before")
    @classmethod
    def normalizar_fase(cls, v):
        if isinstance(v, str) and v.lower() in ("monofasico", "bifasico", "trifasico"):
            return v.lower()
        return "monofasico"

    @field_validator("fases", mode="before")
    @classmethod
    def parse_fases(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return None
        return v


class CircuitUpdate(BaseModel):
    nome: Optional[str] = Field(default=None, min_length=1, max_length=255)
    numero: Optional[int] = Field(default=None, ge=1)
    # Mantido para compatibilidade; o cálculo deriva o tipo da lista fases.
    fase: Optional[TipoFase] = None
    fases: Optional[List[TipoFaseRede]] = None
    disjuntor_amperagem: Optional[float] = Field(default=None, gt=0)
    cabo_bitola_mm2: Optional[float] = Field(default=None, gt=0)
    temperatura_c: Optional[float] = Field(default=None, ge=-20.0, le=100.0)
    queda_tensao_max_pct: Optional[float] = Field(default=None, gt=0.0, le=100.0)
    quadro_id: Optional[int] = Field(default=None, gt=0)

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: Optional[str]) -> Optional[str]:
        return _validar_nome_nao_vazio(v)


# ---------- Component ----------
class ComponentCreate(BaseModel):
    tipo: TipoComponente
    x: float
    y: float
    rotacao: float = 0.0
    scale_x: Optional[float] = Field(default=1.0, gt=0)
    scale_y: Optional[float] = Field(default=1.0, gt=0)
    potencia_w: float = Field(default=0.0, ge=0)
    rotulo: Optional[str] = None
    circuit_id: Optional[int] = Field(default=None, gt=0)


class ComponentUpdate(BaseModel):
    x: Optional[float] = None
    y: Optional[float] = None
    rotacao: Optional[float] = None
    scale_x: Optional[float] = Field(default=None, gt=0)
    scale_y: Optional[float] = Field(default=None, gt=0)
    potencia_w: Optional[float] = Field(default=None, ge=0)
    rotulo: Optional[str] = None
    circuit_id: Optional[int] = Field(default=None, gt=0)


class ComponentBatchUpdate(BaseModel):
    ids: List[int]
    dados: ComponentUpdate
    project_id: Optional[int] = Field(default=None, gt=0)


class ComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    circuit_id: Optional[int] = None
    tipo: TipoComponente
    x: float
    y: float
    rotacao: float
    scale_x: Optional[float] = 1.0
    scale_y: Optional[float] = 1.0
    potencia_w: float
    rotulo: Optional[str] = None


# ---------- Connection ----------
class ConnectionCreate(BaseModel):
    origem_id: int = Field(..., gt=0)
    destino_id: int = Field(..., gt=0)
    tipo_cabo: Optional[str] = Field(default=None, max_length=100)
    localizacao: Optional[LocalizacaoConduto] = "teto_parede"
    circuitos_bloqueados: Optional[List[str]] = None
    c1_x: Optional[float] = None
    c1_y: Optional[float] = None


class ConnectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    origem_id: int
    destino_id: int
    tipo_cabo: Optional[str] = None
    localizacao: Optional[LocalizacaoConduto] = "teto_parede"
    circuitos_bloqueados: List[str] = []
    c1_x: Optional[float] = None
    c1_y: Optional[float] = None

    @field_validator("localizacao", mode="before")
    @classmethod
    def normalizar_localizacao(cls, v):
        if v in ("teto_parede", "subterraneo"):
            return v
        return "teto_parede"

    @field_validator("circuitos_bloqueados", mode="before")
    @classmethod
    def parse_circuitos_bloqueados(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return []
        return v or []


class ConnectionUpdate(BaseModel):
    tipo_cabo: Optional[str] = Field(default=None, max_length=100)
    localizacao: Optional[LocalizacaoConduto] = None
    circuitos_bloqueados: Optional[List[str]] = None
    c1_x: Optional[float] = None
    c1_y: Optional[float] = None


# ---------- Batch Delete ----------
class BatchDeleteRequest(BaseModel):
    ids: List[int]


# ---------- Exportação PDF ----------
class ExportPdfRequest(BaseModel):
    formato: Literal["A4", "A3"] = "A4"
    nome_projeto: Optional[str] = None
    autor: Optional[str] = "Electrilal"
    data: Optional[str] = None
    escala_manual: Optional[str] = None
    numero_folha: int = Field(default=1, ge=1)
    disjuntor_geral_a: Optional[float] = Field(default=None, gt=0)
    diferencial_a: Optional[float] = Field(default=None, gt=0)
    cabo_alimentacao: Optional[str] = Field(default=None, max_length=50)
    dps_texto: Optional[str] = Field(default=None, max_length=100)

    @field_validator("escala_manual")
    @classmethod
    def validar_escala_manual(cls, valor):
        if valor is None or not str(valor).strip():
            return valor
        texto = str(valor).strip().lower().replace(" ", "")
        if texto.startswith("1:"):
            texto = texto[2:]
        try:
            denominador = float(texto.replace(",", "."))
        except ValueError as erro:
            raise ValueError("A escala deve estar no formato 1:50.") from erro
        if denominador <= 0:
            raise ValueError("O denominador da escala deve ser maior que zero.")
        return valor
    notas: Optional[str] = None
    incluir_unifilar: bool = True
    # Enquadra a planta na zona com componentes/divisões (ignora outras vistas do DXF).
    enquadrar_zona_projeto: bool = True

    @field_validator("data")
    @classmethod
    def validar_data_pdf(cls, valor):
        if valor is None or valor == "":
            return valor
        try:
            datetime.strptime(valor, "%d/%m/%Y")
        except ValueError as erro:
            raise ValueError("A data deve estar no formato DD/MM/AAAA.") from erro
        return valor


# ---------- Anotações (cotas e textos na planta) ----------
TipoAnotacao = Literal["cota", "texto"]
TAMANHO_TEXTO_PADRAO_M = 0.25


def _validar_dados_anotacao(tipo: str, dados: dict) -> dict:
    if not isinstance(dados, dict):
        raise ValueError("dados deve ser um objeto.")

    def numero(chave):
        try:
            valor = float(dados[chave])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"dados.{chave} tem de ser um número.")
        if valor != valor or abs(valor) > 1e6:
            raise ValueError(f"dados.{chave} fora dos limites.")
        return valor

    if tipo == "cota":
        limpos = {k: numero(k) for k in ("x1", "y1", "x2", "y2")}
        if abs(limpos["x2"] - limpos["x1"]) + abs(limpos["y2"] - limpos["y1"]) < 1e-6:
            raise ValueError("A cota precisa de dois pontos diferentes.")
        return limpos
    texto = str(dados.get("texto") or "").strip()
    if not texto:
        raise ValueError("O texto não pode ser vazio.")
    if len(texto) > 500:
        raise ValueError("O texto tem no máximo 500 caracteres.")
    tamanho = dados.get("tamanho", TAMANHO_TEXTO_PADRAO_M)
    try:
        tamanho = float(tamanho)
    except (TypeError, ValueError):
        tamanho = TAMANHO_TEXTO_PADRAO_M
    return {"x": numero("x"), "y": numero("y"), "texto": texto, "tamanho": min(max(tamanho, 0.05), 5.0)}


class AnotacaoCreate(BaseModel):
    tipo: TipoAnotacao
    dados: dict

    @field_validator("dados")
    @classmethod
    def validar_dados(cls, v, info):
        tipo = info.data.get("tipo")
        if tipo is None:
            return v
        return _validar_dados_anotacao(tipo, v)


class AnotacaoUpdate(BaseModel):
    dados: dict


class AnotacaoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    tipo: TipoAnotacao
    dados: dict
