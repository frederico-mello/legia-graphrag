"""
Funcao principal de recuperacao hibrida (vetorial + grafo).
Coordena extracoes, queries Cypher e reranking.
"""

import logging
from typing import List, Dict, Tuple

from .constants import DEFAULT_ALPHA, DEFAULT_BETA
from .entities import extract_entities
from .cypher import execute_cypher_queries
from .chunks import extract_chunks_from_graph
from .ranking import rerank_hybrid

logger = logging.getLogger(__name__)


def hybrid_retrieve(
    driver,
    vector_index_name: str,
    embedder,
    query_text: str,
    top_k: int = 5,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA
) -> Tuple[List[Dict], Dict]:
    """
    Realiza recuperacao hibrida (vector + graph) para uma consulta.

    Args:
        driver: Driver do Neo4J
        vector_index_name: Nome do indice vetorial
        embedder: Embedder para a consulta
        query_text: Texto da consulta
        top_k: Numero de resultados finais
        alpha: Peso vetorial
        beta: Peso grafo

    Returns:
        Tuple de (chunks_rerankados, graph_results)
    """
    logger.info(f"Hybrid retrieve: query='{query_text[:50]}...', top_k={top_k}, alpha={alpha}, beta={beta}")

    # 1. Extracao de entidades
    entities = extract_entities(query_text)
    logger.info(f"Entidades extraidas: {entities}")

    # 2. Busca por grafo
    graph_results = execute_cypher_queries(driver, query_text, entities)
    graph_chunks = extract_chunks_from_graph(graph_results)
    logger.info(f"Chunks do grafo: {len(graph_chunks)}")

    # 3. Se nao ha chunks do grafo, retorna apenas vetorial
    if not graph_chunks and not entities:
        logger.warning("Nenhuma entidade encontrada, retornando apenas vetorial")
        return [], {}

    # 4. Reranking hibrido
    reranked = rerank_hybrid([], graph_chunks, alpha, beta, top_k)

    return reranked, graph_results
