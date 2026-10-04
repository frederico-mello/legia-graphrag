"""
Pacote retrieval - Recuperacao hibrida (vetorial + grafo) para GraphRAG.

Fornece todas as funcoes publicas do modulo original hybrid_retriever.py
organizadas em submodulos para melhor manutencao.
"""

# Constantes
# Re-export RELATION_WEIGHTS do constants.py (top-level) para compatibilidade
from src.constants import RELATION_WEIGHTS  # noqa: F401

# Agent (LangGraph)
from .agent import RetrievalState, create_retrieval_agent, run_retrieval_agent

# Chunks
from .chunks import extract_chunks_from_graph
from .constants import DEFAULT_ALPHA, DEFAULT_BETA

# Cypher
from .cypher import execute_cypher
from .cypher_agent import execute_cypher_queries

# Entidades
from .entities import (
    extract_entities,
    extract_semantic_terms,
    identify_entity_type,
    verify_entity_type,
)

# Principal
from .hybrid import graph_retrieve, hybrid_retrieve

# Ranking
from .ranking import (
    calculate_graph_score,
    deduplicate_by_content,
    normalize_min_max,
    rerank_hybrid,
)

# Reranker (cascata ZeroEntropy -> Cohere)
from .reranker import RerankResult, get_reranker

# Sources (fontes de busca)
from .sources import SearchSource

__all__ = [
    # Constantes
    "DEFAULT_ALPHA",
    "DEFAULT_BETA",
    "RELATION_WEIGHTS",
    # Entidades
    "extract_entities",
    "extract_semantic_terms",
    "identify_entity_type",
    "verify_entity_type",
    # Cypher
    "execute_cypher",
    "execute_cypher_queries",
    # Chunks
    "extract_chunks_from_graph",
    # Ranking
    "normalize_min_max",
    "calculate_graph_score",
    "rerank_hybrid",
    "deduplicate_by_content",
    # Reranker (cascata)
    "RerankResult",
    "get_reranker",
    # Principal
    "graph_retrieve",
    "hybrid_retrieve",
    # Agent (LangGraph)
    "create_retrieval_agent",
    "run_retrieval_agent",
    "RetrievalState",
    # Sources
    "SearchSource",
]
