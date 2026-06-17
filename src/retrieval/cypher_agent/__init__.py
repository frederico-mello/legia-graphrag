"""
Módulo Cypher para queries no Neo4j via LangGraph Agent.

Estrutura:
- queries.py: Definições das queries Cypher parametrizadas (9 queries)
- tools.py: LangChain Tools com factory create_cypher_tools(driver)
- agent.py: Seleção de queries por LLM + execução contra Neo4j

Fluxo:
    execute_cypher_queries_agent(driver, entities)
        → LLM seleciona tools (deepseek-v4-flash + reasoning xhigh)
        → Tools executam queries Cypher
        → Resultado no formato compatível com hybrid.py

Uso:
    from src.retrieval.cypher_agent import execute_cypher_queries_agent

    results = execute_cypher_queries_agent(driver, ["Lei 10.261/1968", "Art. 12"])
"""

from .agent import (
    CYPHER_AGENT_MODEL,
    CYPHER_AGENT_REASONING,
    CYPHER_AGENT_SYSTEM_PROMPT,
    execute_cypher_queries_agent,
)
from .queries import (
    ALL_QUERIES,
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
from .tools import create_cypher_tools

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
    # Tools (factory)
    "create_cypher_tools",
    # Agent
    "execute_cypher_queries_agent",
    "CYPHER_AGENT_SYSTEM_PROMPT",
    "CYPHER_AGENT_MODEL",
    "CYPHER_AGENT_REASONING",
    # Compatibilidade
    "execute_cypher_queries",
]
