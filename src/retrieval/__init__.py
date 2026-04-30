"""
Pacote retrieval - Recuperacao hibrida (vetorial + grafo) para GraphRAG.

Fornece todas as funcoes publicas do modulo original hybrid_retriever.py
organizadas em submodulos para melhor manutencao.
"""

# Constantes
from .constants import DEFAULT_ALPHA, DEFAULT_BETA

# Entidades
from .entities import extract_entities, identify_entity_type, verify_entity_type

# Cypher
from .cypher import execute_cypher_queries, execute_cypher

# Chunks
from .chunks import extract_chunks_from_graph

# Ranking
from .ranking import normalize_min_max, calculate_graph_score, rerank_hybrid

# Principal
from .hybrid import hybrid_retrieve

# Re-export RELATION_WEIGHTS do constants.py (top-level) para compatibilidade
from src.constants import RELATION_WEIGHTS  # noqa: F401

__all__ = [
    # Constantes
    "DEFAULT_ALPHA",
    "DEFAULT_BETA",
    "RELATION_WEIGHTS",
    # Entidades
    "extract_entities",
    "identify_entity_type",
    "verify_entity_type",
    # Cypher
    "execute_cypher_queries",
    "execute_cypher",
    # Chunks
    "extract_chunks_from_graph",
    # Ranking
    "normalize_min_max",
    "calculate_graph_score",
    "rerank_hybrid",
    # Principal
    "hybrid_retrieve",
]
