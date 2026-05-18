"""
LangChain Tools para queries Cypher do Legia GraphRAG.

Cada tool encapsula uma query Cypher do queries.py e pode ser
usada pelo CypherAgent (ReAct) para decidir qual query executar.
"""

import logging
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool
from langchain_core.tools.base import ArgsSchema

from .queries import (
    ARTIGO_BY_NUMERO,
    ARTIGO_IN_NORMA,
    CONCEITOS_RELACIONADOS,
    EXPANDED_ORGAO_GRAPH,
    FULLTEXT_NORMA,
    NORMAS_POR_TIPO_ANO,
    NORMAS_RELACIONADAS,
    NORMS_POR_TEMA,
    ORGAOS_APLICADORES,
    CypherQuery,
)

logger = logging.getLogger(__name__)


def _execute_query(
    driver,
    query: str,
    params: dict,
    result_key: str,
) -> Dict[str, Any]:
    """
    Executa uma query Cypher no Neo4j e formata o resultado.

    Args:
        driver: Driver do Neo4J
        query: Query Cypher parametrizada
        params: Parâmetros da query
        result_key: Chave paraicionar no resultado

    Returns:
        Dict com os resultados indexados por result_key
    """
    try:
        with driver.session() as session:
            result = session.run(query, **params)
            records = []
            for record in result:
                record_dict = dict(record)
                # Extrair valores de node se necessário
                for k, v in record_dict.items():
                    if hasattr(v, "_nodes"):  # Neo4j Node
                        record_dict[k] = dict(v)
                records.append(record_dict)
            return {result_key: records}
    except Exception as e:
        logger.error(f"Erro ao executar query: {e}")
        return {result_key: []}


# =============================================================================
# Tools para Artigo
# =============================================================================


@tool
def artigo_by_numero_tool(
    artigo: str,
) -> List[Dict[str, Any]]:
    """Busca norma relacionada a um artigo específico pelo número do artigo.

    Use esta tool quando o usuário mencionar:
    - "Artigo 12" ou "Art. 12"
    - "artigo sobre matrícula"
    - "artigo 57-A"

    Args:
        artigo: Número do artigo (ex: '12', '234', '57-A')

    Returns:
        Lista de normas e artigos relacionados
    """
    return {
        "tool": "artigo_by_numero",
        "params": {"artigo": artigo},
        "query": ARTIGO_BY_NUMERO.query,
    }


@tool
def artigo_in_norma_tool(
    artigo: str,
    norma_id: str,
) -> List[Dict[str, Any]]:
    """Busca artigo específico dentro de uma norma específica.

    Use quando o usuário mencionar artigo E norma juntos:
    - "artigo 12 da Lei 10.261/1968"
    - "artigo 234 do Decreto 14.276"

    Args:
        artigo: Número do artigo
        norma_id: ID da norma (ex: '10.261/1968')

    Returns:
        Detalhes do artigo e norma
    """
    return {
        "tool": "artigo_in_norma",
        "params": {"artigo": artigo, "norma_id": norma_id},
        "query": ARTIGO_IN_NORMA.query,
    }


# =============================================================================
# Tools para Norma
# =============================================================================


@tool
def normas_relacionadas_tool(
    norma_id: str,
) -> List[Dict[str, Any]]:
    """Busca normas relacionadas (que alteram, revogam ou são relacionadas).

    Use quando o usuário mencionar:
    - "normas relacionadas à Lei 10.261/1968"
    - "que leisalteram a Lei de Diretrizes"
    - "legislação que altera/revoga"

    Args:
        norma_id: ID da norma (ex: '10.261/1968', '14.276/1965')

    Returns:
        Lista de normas relacionadas
    """
    return {
        "tool": "normas_relacionadas",
        "params": {"norma_id": norma_id},
        "query": NORMAS_RELACIONADAS.query,
    }


@tool
def orgaos_aplicadores_tool(
    norma_id: str,
) -> List[Dict[str, Any]]:
    """Busca os órgãos aos quais uma norma se aplica.

    Use quando o usuário mencionar:
    - "a quem se aplica a Lei 10.261/1968"
    - "quais órgãos seguem essa norma"
    - "órgãos regulamentados por essa lei"

    Args:
        norma_id: ID da norma

    Returns:
        Lista de órgãos aplicadores
    """
    return {
        "tool": "orgaos_aplicadores",
        "params": {"norma_id": norma_id},
        "query": ORGAOS_APLICADORES.query,
    }


@tool
def normas_por_tipo_ano_tool(
    tipo: str,
    ano: int,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """Busca normas por tipo (Lei, Decreto, etc) e ano.

    Use quando o usuário mencionar:
    - "leis de 1968"
    - "decretos de 2020"
    - "normas do ano X"

    Args:
        tipo: Tipo de norma (ex: 'Lei', 'Decreto', 'Resolução')
        ano: Ano da norma
        limit: Limite de resultados

    Returns:
        Lista de normas do tipo/ano especificado
    """
    return {
        "tool": "normas_por_tipo_ano",
        "params": {"tipo": tipo, "ano": ano, "limit": limit},
        "query": NORMAS_POR_TIPO_ANO.query,
    }


# =============================================================================
# Tools para Tema
# =============================================================================


@tool
def norms_por_tema_tool(
    tema: str,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """Busca normas que regulamentam um tema específico.

    Use quando o usuário mencionar:
    - "normas sobre pós-graduação"
    - "regulamentação de matrícula"
    - "temas relacionados a ensino"

    Args:
        tema: Nome ou descrição do tema (ex: 'pós-graduação', 'matrícula')
        limit: Limite de resultados

    Returns:
        Lista de normas relacionadas ao tema
    """
    return {
        "tool": "norms_por_tema",
        "params": {"tema": tema, "limit": limit},
        "query": NORMS_POR_TEMA.query,
    }


# =============================================================================
# Tools para Órgão
# =============================================================================


@tool
def expanded_orgao_graph_tool(
    orgao: str,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Expande contexto a partir de um órgão, mostrando normas e suas relações.

    Use quando o usuário mencionar:
    - "normas da UNESP"
    - "regulamentação da Faculdade de Ciências"
    - "órgão X e suas normas"

    Args:
        orgao: Nome do órgão
        limit: Limite de resultados

    Returns:
        Órgão e suas normas relacionadas (2 hops)
    """
    return {
        "tool": "expanded_orgao_graph",
        "params": {"orgao": orgao, "limit": limit},
        "query": EXPANDED_ORGAO_GRAPH.query,
    }


# =============================================================================
# Tools Genéricas
# =============================================================================


@tool
def fulltext_norma_tool(
    query: str,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """Busca por palavras-chave em normas usando fulltext index.

    Use para busca livre em texto de ementas:
    - "sanções penais administrativas"
    - "estudante matriculado"
    - "dispõe sobre"

    Args:
        query: Query de busca em texto livre
        limit: Limite de resultados

    Returns:
        Lista de normas ordenadas por relevância
    """
    return {
        "tool": "fulltext_norma",
        "params": {"query": query, "limit": limit},
        "query": FULLTEXT_NORMA.query,
    }


@tool
def conceitos_relacionados_tool(
    conceito: str,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """Busca conceitos relacionados a um termo no grafo de conhecimento.

    Use quando o usuário mencionar:
    - "o que é matrícula"
    - "definição de pós-graduação"
    - "conceito de conceito X"

    Args:
        conceito: Termo de busca do conceito
        limit: Limite de resultados

    Returns:
        Lista de conceitos relacionados
    """
    return {
        "tool": "conceitos_relacionados",
        "params": {"conceito": conceito, "limit": limit},
        "query": CONCEITOS_RELACIONADOS.query,
    }


# =============================================================================
# Registry de Tools
# =============================================================================

# Lista de todas as tools para passar ao agente
ALL_TOOLS = [
    # Artigo
    artigo_by_numero_tool,
    artigo_in_norma_tool,
    # Norma
    normas_relacionadas_tool,
    orgaos_aplicadores_tool,
    normas_por_tipo_ano_tool,
    # Tema
    norms_por_tema_tool,
    # Órgão
    expanded_orgao_graph_tool,
    # Genéricas
    fulltext_norma_tool,
    conceitos_relacionados_tool,
]

# Mapa de tools por nome
TOOLS_BY_NAME = {t.name: t for t in ALL_TOOLS}
