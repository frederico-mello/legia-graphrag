"""
Wrapper de compatibilidade reversa para o pacote retrieval/.

Mantem 100% de compatibilidade com codigo existente que importa de hybrid_retriever.
Todo o codigo foi movido para o pacote retrieval/ - este arquivo apenas re-exporta.
"""

from retrieval import (
    # Constantes
    DEFAULT_ALPHA,
    DEFAULT_BETA,
    RELATION_WEIGHTS,
    # Entidades
    extract_entities,
    identify_entity_type,
    verify_entity_type,
    # Cypher
    execute_cypher_queries,
    execute_cypher,
    # Chunks
    extract_chunks_from_graph,
    # Ranking
    normalize_min_max,
    calculate_graph_score,
    rerank_hybrid,
    # Principal
    hybrid_retrieve,
)

__all__ = [
    "DEFAULT_ALPHA",
    "DEFAULT_BETA",
    "RELATION_WEIGHTS",
    "extract_entities",
    "identify_entity_type",
    "verify_entity_type",
    "execute_cypher_queries",
    "execute_cypher",
    "extract_chunks_from_graph",
    "normalize_min_max",
    "calculate_graph_score",
    "rerank_hybrid",
    "hybrid_retrieve",
]
