"""
Extracao e identificacao de entidades a partir de consultas textuais.
"""

import logging
import re
import unicodedata
from typing import List, Optional

logger = logging.getLogger(__name__)

# =============================================================================
# Padroes Regex compilados no nivel do modulo (compilados UMA vez, reusados)
# =============================================================================

# Padrao para artigos: artigo X, art. X, paragrafo X, par. X, alinea a, inciso I, § X
_ARTICLE_RE = re.compile(
    r"\b(?:artigo|art\.?|par[àa]grafo|par\.?|alínea|alinea|inciso|§)[s]?\s*(\d+|[a-df-z]|[ivxlcdm]+)\b",
    re.IGNORECASE,
)

# Pattern principal para Lei nº X.Y/Z e similares
_NORM_RE = re.compile(
    r"(?:lei|decreto|portaria|resolu[cç]ao|instru[cç]ao|deliberaca[o])\s+(?:n[\u00ba\u00b0]\.?\s+)?([\d]+\.[\d]+(?:\.[\d]+)?(?:/[\d]+)?)",
    re.IGNORECASE,
)

# Pattern alternativo para Portaria XYZ/2024
_ALT_NORM_RE = re.compile(
    r"(?:portaria|resolu[cç]ao|instru[cç]ao)\s+([A-Z]{2,4}/[\d]{4})",
    re.IGNORECASE,
)

# Pattern para Resolucao X (numero simples) ou Resolucao nº X
_RESOLVI_RE = re.compile(
    r"\b(?:resolu[ção]ao|resolucao|resolução|resolucão)\s+(?:n[\u00ba\u00b0]\.?\s+|número\s+)?(\d+)\b",
    re.IGNORECASE,
)


def extract_entities(query: str) -> List[str]:
    """
    Extrai entidades potenciais da consulta do usuario.

    Usa heuristicas baseadas em padroes comuns do dominio legislativo.

    Args:
        query: Texto da consulta

    Returns:
        Lista de entidades extraidas
    """
    entities = []
    query_lower = query.lower()
    # Normaliza removendo acentos para matching de temas
    query_normalized = (
        unicodedata.normalize("NFKD", query_lower)
        .encode("ASCII", "ignore")
        .decode("utf-8")
    )

    # Padrao para artigos: artigo X, art. X, paragrafo X, par. X, alinea a, inciso I, § X
    for match in _ARTICLE_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"artigo:{match.group(1)}")

    # Padrao para numeros de normas: Lei X.Y/Z, Lei nº X.Y/Z, Decreto n. X.Y/Z
    for match in _NORM_RE.finditer(query_lower):
        if match.group(1):
            # Parse 10.261/1968 or 10.261
            parts = match.group(1).split("/")
            if len(parts) == 2:
                entities.append(f"norma:{parts[0]}/{parts[1]}")
            else:
                entities.append(f"norma:{parts[0]}")

    # Pattern alternativo para Portaria XYZ/2024
    for match in _ALT_NORM_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")

    # Pattern para Resolucao X (numero simples) ou Resolucao nº X
    for match in _RESOLVI_RE.finditer(query_lower):
        if match.group(1):
            entities.append(f"norma:{match.group(1)}")

    # Padrao para temas comuns
    common_themes = [
        "pos-graduacao",
        "graducao",
        "posgraduacao",
        "extensao",
        "estagi",
        "estagio",
        "pesquisa",
        "iniciativa",
        "ensino",
        "docencia",
        "diretoria",
        "centro",
        "licenciamento",
        "credenciamento",
        "funcionamento",
        "biblioteca",
        "acesso",
        "informacao",
        "transparencia",
        "acessibilidade",
        "inclusao",
        "sustentabilidade",
        "meio ambiente",
        "ambiental",
        "saude",
        "educacao",
        "tecnologia",
        "inovacao",
    ]

    for theme in common_themes:
        if theme in query_normalized:
            entities.append(f"tema:{theme}")

    # Remove duplicatas mantendo ordem
    seen = set()
    unique_entities = []
    for e in entities:
        if e not in seen:
            seen.add(e)
            unique_entities.append(e)

    logger.debug(f"Entidades extraidas: {unique_entities}")
    return unique_entities


def identify_entity_type(driver, entity: str) -> Optional[str]:
    """
    Identifica o tipo de uma entidade no grafo Neo4J.

    Args:
        driver: Driver do Neo4J
        entity: Entidade a identificar (formato "tipo:valor" ou apenas "valor")

    Returns:
        Tipo da entidade ou None se nao encontrada
    """
    # Parse do formato "tipo:valor"
    parts = entity.split(":", 1)
    if len(parts) == 2:
        suggested_type, value = parts
        value = value.strip()
    else:
        value = parts[0].strip()
        suggested_type = None

    if not value:
        return None

    # Tenta identificar pelo tipo sugerido primeiro
    if suggested_type:
        type_mapping = {
            "artigo": "Artigo",
            "norma": "Norma",
            "tema": "Tema",
            "orgao": "Orgao",
        }
        neo4j_type = type_mapping.get(suggested_type.lower())

        if neo4j_type:
            if neo4j_type == "Artigo":
                return verify_entity_type(driver, "Artigo", "numero", value)
            elif neo4j_type == "Norma":
                return verify_entity_type(driver, "Norma", "id_norma", value)
            elif neo4j_type == "Tema":
                return verify_entity_type(driver, "Tema", "nome", value)
            elif neo4j_type == "Orgao":
                return verify_entity_type(driver, "Orgao", "nome", value)

    # Tenta todos os tipos
    types_to_try = [
        ("Artigo", "numero"),
        ("Norma", "id_norma"),
        ("Tema", "nome"),
        ("Orgao", "nome"),
    ]

    for node_type, prop_name in types_to_try:
        result = verify_entity_type(driver, node_type, prop_name, value)
        if result:
            return result

    return None


def verify_entity_type(
    driver, node_type: str, prop_name: str, value: str
) -> Optional[str]:
    """Verifica se um no existe no grafo."""
    from src.constants import validate_neo4j_label, validate_neo4j_property

    safe_label = validate_neo4j_label(node_type)
    safe_prop = validate_neo4j_property(prop_name)

    try:
        with driver.session() as session:
            query = f"""
            MATCH (n:{safe_label})
            WHERE n.{safe_prop} = $value
            RETURN n LIMIT 1
            """
            result = session.run(query, value=value)
            record = result.single()
            if record:
                logger.debug(
                    f"Entidade '{prop_name}={value}' encontrada como {node_type}"
                )
                return node_type
    except Exception as e:
        logger.debug(f"Erro ao verificar entidade {node_type}: {e}")

    return None
