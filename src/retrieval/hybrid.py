"""
Funcao principal de recuperacao hibrida (vetorial + grafo).
Coordena extracoes, queries Cypher e reranking.
"""

import logging
from typing import Dict, List, Tuple

from .chunks import extract_chunks_from_graph
from .constants import DEFAULT_ALPHA, DEFAULT_BETA, DEFAULT_TOP_K
from .cypher_agent import execute_cypher_queries
from .entities import extract_entities, extract_semantic_terms, semantic_fallback
from .ranking import rerank_hybrid

logger = logging.getLogger(__name__)


def _vector_search(
    driver, vector_index_name: str, query_embedding: List[float], top_k: int
) -> List[Dict]:
    """
    Executa busca vetorial no indice do Neo4j.

    Args:
        driver: Driver do Neo4J.
        vector_index_name: Nome do indice vetorial.
        query_embedding: Embedding da consulta (lista de floats).
        top_k: Numero de resultados a retornar.

    Returns:
        Lista de dicts com 'id', 'texto', 'score' de cada chunk encontrado.
    """
    try:
        with driver.session() as session:
            result = session.run(
                """
                CALL db.index.vector.queryNodes($index_name, $k, $embedding)
                YIELD node, score
                RETURN node.id AS id,
                       node.content AS text,
                       score
                ORDER BY score DESC
                """,
                index_name=vector_index_name,
                k=top_k * 2,  # Busca mais para combinar com grafo depois
                embedding=query_embedding,
            )
            records = result.data()
            chunks = [
                {
                    "id": r.get("id", ""),
                    "texto": r.get("text", ""),
                    "score": r.get("score", 0.0),
                    "source": "vector",
                }
                for r in records
            ]
            logger.info("Vector search: %d resultados", len(chunks))
            return chunks
    except Exception as e:
        logger.error("Erro na busca vetorial: %s", e)
        return []


def hybrid_retrieve(
    driver,
    vector_index_name: str,
    embedder,
    query_text: str,
    top_k: int = DEFAULT_TOP_K,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
) -> Tuple[List[Dict], Dict]:
    """
    Realiza recuperacao hibrida (vector + graph) para uma consulta.

    Fluxo completo:
        1. Extrai entidades da consulta.
        2. Gera embedding da consulta e executa busca vetorial no Neo4j.
        3. Executa queries Cypher no grafo com base nas entidades.
        4. Combina resultados vetoriais + grafo via rerank_hybrid.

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
    logger.info(
        "Hybrid retrieve: query='%s...', top_k=%d, alpha=%.2f, beta=%.2f",
        query_text[:50],
        top_k,
        alpha,
        beta,
    )

    # 1. Extracao de entidades
    entities = extract_entities(query_text)
    logger.info("Entidades extraidas: %s", entities)

    # 2. Busca vetorial: gera embedding da query e consulta indice
    vector_chunks: List[Dict] = []
    try:
        query_embedding = embedder.embed_query(query_text)
        if query_embedding:
            vector_chunks = _vector_search(
                driver,
                vector_index_name,
                query_embedding,
                top_k,
            )
        else:
            logger.warning("Embedding da query vazio, pulando busca vetorial")
    except Exception as e:
        logger.error("Falha ao gerar embedding da query: %s", e)

    logger.info("Chunks vetoriais: %d", len(vector_chunks))

    # 3. Busca por grafo
    graph_results: Dict = {}
    graph_chunks: List[Dict] = []
    if entities:
        graph_results = execute_cypher_queries(driver, entities)
        graph_chunks = extract_chunks_from_graph(graph_results)
    elif semantic_terms := extract_semantic_terms(query_text):
        # FALLBACK SEMANTICO: quando nao ha entidades estruturais,
        # usa termos semanticos para buscar no grafo via fulltext/temas/keywords
        logger.info(
            "Nenhuma entidade encontrada, executando fallback semantico com termos: %s",
            semantic_terms,
        )
        graph_chunks, graph_results = semantic_fallback(
            driver=driver,
            query_text=query_text,
            semantic_terms=semantic_terms,
            top_k=top_k,
        )
    logger.info("Chunks do grafo: %d", len(graph_chunks))

    # 4. Se nao ha resultados de nenhuma fonte, retorna vazio
    if not vector_chunks and not graph_chunks:
        logger.warning("Nenhum resultado (vetorial ou grafo) encontrado")
        return [], {}

    # 5. Reranking hibrido: combina scores vetoriais + grafo com pesos alpha/beta
    reranked = rerank_hybrid(vector_chunks, graph_chunks, alpha, beta, top_k)

    return reranked, graph_results
