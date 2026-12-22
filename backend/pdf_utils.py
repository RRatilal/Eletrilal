"""Utilitários comuns dos geradores PDF."""
import json

from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth

PRETO = colors.black
CINZA = colors.HexColor("#444444")
CINZA_CLARO = colors.HexColor("#dddddd")


def valor(obj, chave, padrao=None):
    """Lê uma propriedade tanto de um dicionário como de um objeto ORM."""
    if isinstance(obj, dict):
        return obj.get(chave, padrao)
    return getattr(obj, chave, padrao)


def nome_legivel(rotulo, padrao=""):
    """Extrai um nome legível de um rótulo que pode ser texto simples ou JSON.

    Os quadros guardam configuração em JSON no campo ``rotulo``; esta função
    devolve apenas o nome apresentável (``nome`` ou ``rotulo`` interno), nunca
    a representação JSON completa.
    """
    if rotulo is None:
        return padrao
    texto = str(rotulo).strip()
    if not texto:
        return padrao
    if texto.startswith("{") or texto.startswith("["):
        try:
            dados = json.loads(texto)
        except (TypeError, ValueError, json.JSONDecodeError):
            return padrao
        if isinstance(dados, dict):
            return str(dados.get("nome") or dados.get("rotulo") or padrao).strip() or padrao
        if isinstance(dados, list):
            return padrao
    return texto


def cortar_texto(texto, largura, fonte="Helvetica", tamanho=6, sufixo="…"):
    """Corta texto pela largura real em pontos, preservando o início legível."""
    texto = str(texto or "—")
    if stringWidth(texto, fonte, tamanho) <= largura:
        return texto
    while len(texto) > 3 and stringWidth(texto + sufixo, fonte, tamanho) > largura:
        texto = texto[:-1]
    return texto + sufixo


def fases_validas(fase, fases=None):
    """Lista de condutores de fase (L1/L2/L3) de um circuito, sem repetições.

    ``fases`` (lista ou JSON) tem prioridade; sem fases explícitas usa-se o
    tipo do circuito (monofásico → L1, bifásico → L1-L2, trifásico → L1-L2-L3).
    """
    if isinstance(fases, str):
        try:
            fases = json.loads(fases)
        except (TypeError, ValueError):
            fases = None
    validas = [f for f in (fases or []) if f in ("L1", "L2", "L3")]
    if validas:
        return list(dict.fromkeys(validas))
    mapa = {"monofasico": ["L1"], "bifasico": ["L1", "L2"], "trifasico": ["L1", "L2", "L3"]}
    return mapa.get(str(fase or "monofasico").lower(), ["L1"])


def texto_fase(fase, fases=None):
    """Texto das fases para tabelas e diagramas, ex.: ``"L1-L2"``."""
    validas = fases_validas(fase, fases)
    return "-".join(validas) if validas else "—"


def numeros_de_circuito(circuitos):
    """Número de exibição de cada circuito, indexado pelo ``id``.

    Mantém o ``numero`` gravado; circuitos sem número (legados ou criados
    antes da numeração automática) recebem números seguidos a partir do maior
    existente, pela ordem da lista — a tabela e o unifilar usam a mesma função
    para ficarem coerentes.
    """
    circuitos = list(circuitos or [])
    usados = []
    for c in circuitos:
        n = valor(c, "numero")
        try:
            if n not in (None, ""):
                usados.append(int(n))
        except (TypeError, ValueError):
            pass
    proximo = max(usados, default=0) + 1
    numeros = {}
    for c in circuitos:
        n = valor(c, "numero")
        if n in (None, ""):
            n = proximo
            proximo += 1
        numeros[valor(c, "id")] = n
    return numeros
