"""
LangChain Tools para queries Cypher do Legia GraphRAG.

Cada tool encapsula uma query Cypher do queries.py e a executa
diretamente contra o Neo4j, retornando dados reais para o LLM.

Padrão: Factory function `create_cypher_tools(driver)` injeta o driver
em cada tool, permitindo que o ReAct agent as invoque com parâmetros
extraídos pelo LLM das entidades da consulta.
"""

import json
import logging
from typing import Any, Dict

from langchain_core.tools import tool

from .queries import (
    ARTIGO_BY_NUMERO,
    ARTIGO_IN_NORMA,
    CONCEITOS_RELACIONADOS,
    EXPANDED_ORGAO_GRAPH,
    FULLTEXT_NORMA,
    NORMAS_POR_TIPO_ANO,
    NORMAS_RELACIONADAS,
    NORMS_POR_TEMA,
    ORGAO_BY_SIGLA,
    ORGAOS_APLICADORES,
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
        result_key: Chave para indexar no resultado

    Returns:
        Dict com os resultados indexados por result_key
    """
    try:
        with driver.session() as session:
            result = session.run(query, **params)
            records = []
            for record in result:
                record_dict = {}
                for k, v in record.items():
                    # Converte nodes/relationships Neo4j para dict se necessário
                    if hasattr(v, "_properties"):
                        record_dict[k] = dict(v)
                    else:
                        record_dict[k] = v
                records.append(record_dict)
            return {result_key: records}
    except Exception as e:
        logger.exception("Erro ao executar query Cypher []")
        return {result_key: [], "_error": str(e)}


# =============================================================================
# Factory: cria tools com driver injetado
# =============================================================================


def create_cypher_tools(driver):
    """
    Cria a lista de tools Cypher com o driver Neo4j injetado.

    Cada tool executa sua query e retorna os registros como JSON string
    (formato esperado pelo ReAct agent do LangGraph).

    Args:
        driver: Driver do Neo4j

    Returns:
        Lista de tools prontas para uso com create_react_agent
    """

    # -------------------------------------------------------------------------
    # Tools para Artigo
    # -------------------------------------------------------------------------

    @tool
    def artigo_by_numero_tool(artigo: str) -> str:
        """Busca norma relacionada a um artigo pelo número.

        Use quando o usuário mencionar:
        - "Artigo 12" ou "Art. 12"
        - "artigo sobre matrícula"

        Args:
            artigo: Número do artigo (ex: '12', '234', '57-A')
        """
        result = _execute_query(
            driver,
            ARTIGO_BY_NUMERO.query,
            {"artigo": artigo},
            ARTIGO_BY_NUMERO.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    @tool
    def artigo_in_norma_tool(artigo: str, norma_id: str) -> str:
        """Busca um artigo dentro de uma norma específica.

        Use quando mencionarem artigo E norma:
        - "artigo 12 da Lei 10.261/1968"
        - "artigo 234 do Decreto 14.276"

        Args:
            artigo: Número do artigo
            norma_id: ID da norma (ex: '10.261/1968')
        """
        result = _execute_query(
            driver,
            ARTIGO_IN_NORMA.query,
            {"artigo": artigo, "norma_id": norma_id},
            ARTIGO_IN_NORMA.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    # -------------------------------------------------------------------------
    # Tools para Norma
    # -------------------------------------------------------------------------

    @tool
    def normas_relacionadas_tool(norma_id: str) -> str:
        """Busca normas que alteram, revogam ou são relacionadas a uma norma.

        Use quando o usuário mencionar:
        - "normas relacionadas à Lei 10.261/1968"
        - "que leis alteram essa norma"
        - "legislação que altera/revoga a Lei X"

        Args:
            norma_id: ID da norma (ex: '10.261/1968', '14.276/1965')
        """
        result = _execute_query(
            driver,
            NORMAS_RELACIONADAS.query,
            {"norma_id": norma_id},
            NORMAS_RELACIONADAS.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    @tool
    def orgaos_aplicadores_tool(norma_id: str) -> str:
        """Busca os órgãos aos quais uma norma se aplica.

        Use quando o usuário mencionar:
        - "a quem se aplica a Lei 10.261/1968"
        - "quais órgãos seguem essa norma"

        Args:
            norma_id: ID da norma
        """
        result = _execute_query(
            driver,
            ORGAOS_APLICADORES.query,
            {"norma_id": norma_id},
            ORGAOS_APLICADORES.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    @tool
    def normas_por_tipo_ano_tool(tipo: str, ano: int, limit: int = 20) -> str:
        """Busca normas por tipo e ano.

        Use quando o usuário mencionar:
        - "leis de 1968"
        - "decretos de 2020"
        - "todas as leis do ano X"

        Args:
            tipo: Tipo de norma (ex: 'Lei', 'Decreto', 'Resolução')
            ano: Ano da norma
            limit: Limite de resultados (default: 20)
        """
        result = _execute_query(
            driver,
            NORMAS_POR_TIPO_ANO.query,
            {"tipo": tipo, "ano": ano, "limit": limit},
            NORMAS_POR_TIPO_ANO.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    # -------------------------------------------------------------------------
    # Tools para Tema
    # -------------------------------------------------------------------------

    @tool
    def norms_por_tema_tool(tema: str, limit: int = 20) -> str:
        """Busca normas que regulamentam um tema.

        Use quando o usuário mencionar:
        - "normas sobre pós-graduação"
        - "regulamentação de matrícula"
        - "temas de ensino"

        Args:
            tema: Nome ou descrição do tema (ex: 'pós-graduação', 'matrícula')
            limit: Limite de resultados (default: 20)
        """
        result = _execute_query(
            driver,
            NORMS_POR_TEMA.query,
            {"tema": tema, "limit": limit},
            NORMS_POR_TEMA.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    # -------------------------------------------------------------------------
    # Tools para Órgão
    # -------------------------------------------------------------------------

    @tool
    def expanded_orgao_graph_tool(orgao: str, limit: int = 50) -> str:
        """Expande o contexto a partir de um orgao (2 hops).

        Use quando o usuario mencionar:
        - "normas da UNESP"
        - "regulamentacao da Faculdade de Ciencias"
        - "quais normas se aplicam ao orgao X"

        Args:
            orgao: Nome do orgao
            limit: Limite de resultados (default: 50)
        """
        result = _execute_query(
            driver,
            EXPANDED_ORGAO_GRAPH.query,
            {"orgao": orgao, "limit": limit},
            EXPANDED_ORGAO_GRAPH.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    @tool
    def orgao_by_sigla_tool(sigla: str) -> str:
        """Busca um orgao, comite ou programa pela sigla.

        Use quando o usuario mencionar uma SIGLA:
        - "O que e PROFNIT?"
        - "Quem e o coordenador do EGD?"
        - "Quem e responsavel pelo NDSI?"

        Args:
            sigla: Sigla do orgao/comite (ex: 'PROFNIT', 'EGD', 'NDSI')
        """
        result = _execute_query(
            driver,
            ORGAO_BY_SIGLA.query,
            {"sigla": sigla},
            ORGAO_BY_SIGLA.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    # -------------------------------------------------------------------------
    # Tools Genéricas
    # -------------------------------------------------------------------------

    @tool
    def fulltext_norma_tool(query: str, limit: int = 20) -> str:
        """Busca por palavras-chave em ementas de normas (fulltext).

        Use para busca textual livre:
        - "sanções penais administrativas"
        - "estudante matriculado"
        - termos que não são entidades estruturadas

        Args:
            query: Texto de busca livre
            limit: Limite de resultados (default: 20)
        """
        result = _execute_query(
            driver,
            FULLTEXT_NORMA.query,
            {"query": query, "limit": limit},
            FULLTEXT_NORMA.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    @tool
    def conceitos_relacionados_tool(conceito: str, limit: int = 10) -> str:
        """Busca definições de conceitos no grafo de conhecimento.

        Use quando o usuário mencionar:
        - "o que é matrícula"
        - "definição de pós-graduação"

        Args:
            conceito: Termo do conceito
            limit: Limite de resultados (default: 10)
        """
        result = _execute_query(
            driver,
            CONCEITOS_RELACIONADOS.query,
            {"conceito": conceito, "limit": limit},
            CONCEITOS_RELACIONADOS.result_key,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    return [
        artigo_by_numero_tool,
        artigo_in_norma_tool,
        normas_relacionadas_tool,
        orgaos_aplicadores_tool,
        normas_por_tipo_ano_tool,
        norms_por_tema_tool,
        expanded_orgao_graph_tool,
        orgao_by_sigla_tool,
        fulltext_norma_tool,
        conceitos_relacionados_tool,
    ]


# =============================================================================
# Alias para compatibilidade com código existente
# =============================================================================

# Tools sem driver (apenas para referência de schema - NÃO use para execução)
ALL_TOOLS_REF = create_cypher_tools(None)  # Será recriado com driver real
TOOLS_BY_NAME_REF = {t.name: t for t in ALL_TOOLS_REF}
