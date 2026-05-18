"""
Módulo Cypher para queries no Neo4j via LangGraph Agent.

Estrutura:
- queries.py: Definições das queries Cypher parametrizadas
- tools.py: LangChain Tools para cada query
- agent.py: CypherAgent (ReAct) que usa LLM para selecionar e executar queries

Uso:
    from src.retrieval.cypher import execute_cypher_queries_agent

    results = execute_cypher_queries_agent(driver, ["Lei 10.261/1968", "Art. 12"])
"""

from .agent import (
    CYPHER_AGENT_MODEL,
    CYPHER_AGENT_REASONING,
    CYPHER_AGENT_SYSTEM_PROMPT,
    CypherAgentState,
    create_cypher_agent,
    execute_cypher_queries_agent,
    run_cypher_agent,
)
from .queries import (
    ALL_QUERIES,
    # Queries individuais
    ARTIGO_BY_NUMERO,
    ARTIGO_IN_NORMA,
    CONCEITOS_RELACIONADOS,
    EXPANDED_ORGAO_GRAPH,
    FULLTEXT_NORMA,
    NORMAS_POR_TIPO_ANO,
    NORMAS_RELACIONADAS,
    NORMS_POR_TEMA,
    ORGAOS_APLICADORES,
    QUERIES_BY_ENTITY_TYPE,
    QUERIES_BY_NAME,
    CypherQuery,
)
from .tools import (
    ALL_TOOLS,
    TOOLS_BY_NAME,
    artigo_by_numero_tool,
    artigo_in_norma_tool,
    conceitos_relacionados_tool,
    expanded_orgao_graph_tool,
    fulltext_norma_tool,
    normas_por_tipo_ano_tool,
    normas_relacionadas_tool,
    norms_por_tema_tool,
    orgaos_aplicadores_tool,
)

# Alias de compatibilidade com hybrid.py
execute_cypher_queries = execute_cypher_queries_agent

__all__ = [
    # Queries
    "CypherQuery",
    "ALL_QUERIES",
    "QUERIES_BY_NAME",
    "QUERIES_BY_ENTITY_TYPE",
    "ARTIGO_BY_NUMERO",
    "ARTIGO_IN_NORMA",
    "NORMAS_RELACIONADAS",
    "ORGAOS_APLICADORES",
    "NORMAS_POR_TIPO_ANO",
    "NORMS_POR_TEMA",
    "EXPANDED_ORGAO_GRAPH",
    "FULLTEXT_NORMA",
    "CONCEITOS_RELACIONADOS",
    # Tools
    "ALL_TOOLS",
    "TOOLS_BY_NAME",
    "artigo_by_numero_tool",
    "artigo_in_norma_tool",
    "normas_relacionadas_tool",
    "orgaos_aplicadores_tool",
    "normas_por_tipo_ano_tool",
    "norms_por_tema_tool",
    "expanded_orgao_graph_tool",
    "fulltext_norma_tool",
    "conceitos_relacionados_tool",
    # Agent
    "CypherAgentState",
    "create_cypher_agent",
    "run_cypher_agent",
    "execute_cypher_queries_agent",
    "CYPHER_AGENT_SYSTEM_PROMPT",
    # Compatibilidade
    "execute_cypher_queries",
]
