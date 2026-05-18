"""
Funcao principal de recuperacao hibrida (vetorial + grafo).
Coordena extracoes, queries Cypher e reranking.
"""

import logging
from typing import Any, Dict, List, Tuple

from .chunks import extract_chunks_from_graph
from .constants import DEFAULT_ALPHA, DEFAULT_BETA, DEFAULT_TOP_K, MIN_VECTOR_SIMILARITY
from .cypher_agent import execute_cypher_queries
from .entities import extract_entities, extract_semantic_terms, semantic_fallback
from .ranking import rerank_hybrid
from .reranker import get_reranker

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
                if r.get("score", 0.0) >= MIN_VECTOR_SIMILARITY
            ]
            logger.info(
                "Vector search: %d resultados (limiar >= %.2f)",
                len(chunks),
                MIN_VECTOR_SIMILARITY,
            )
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
    search_source: Any = None,
) -> Tuple[List[Dict], Dict]:
    """
    Realiza recuperacao hibrida (vector + graph) para uma consulta.

    Fluxo completo:
        1. Extrai entidades da consulta.
        2. Gera embedding da consulta e executa busca vetorial no Neo4j.
        3. Executa queries Cypher no grafo com base nas entidades.
        4. Verifica se ha resultados; retorna vazio se nenhuma fonte encontrou.
        5. Combina resultados vetoriais + grafo via rerank_hybrid (alpha/beta).
        6. Refina com ZeroEntropy Zerank 2 (se API key configurada).

    Args:
        driver: Driver do Neo4J
        vector_index_name: Nome do indice vetorial
        embedder: Embedder para a consulta
        query_text: Texto da consulta
        top_k: Numero de resultados finais
        alpha: Peso vetorial
        beta: Peso grafo
        search_source: SearchSource para determinar estratégia de busca

    Returns:
        Tuple de (chunks_rerankados, graph_results)
    """
    from src.retrieval.sources import SearchSource

    # Determina o índice a usar baseado na fonte
    if search_source is not None:
        source = (
            search_source
            if isinstance(search_source, SearchSource)
            else SearchSource.from_string(str(search_source))
        )
        effective_index = source.vector_index_name() or vector_index_name
        use_graph = source.use_graph()
    else:
        effective_index = vector_index_name
        use_graph = True

    logger.info(
        "Hybrid retrieve: query='%s...', top_k=%d, alpha=%.2f, beta=%.2f, index='%s', use_graph=%s",
        query_text[:50],
        top_k,
        alpha,
        beta,
        effective_index,
        use_graph,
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
                effective_index,
                query_embedding,
                top_k,
            )
        else:
            logger.warning("Embedding da query vazio, pulando busca vetorial")
    except Exception as e:
        logger.error("Falha ao gerar embedding da query: %s", e)

    logger.info("Chunks vetoriais: %d", len(vector_chunks))

    # 3. Busca por grafo (apenas se enabled pela fonte)
    graph_results: Dict = {}
    graph_chunks: List[Dict] = []
    if use_graph:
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
    else:
        logger.info("Busca por grafo desabilitada para esta fonte")

    logger.info("Chunks do grafo: %d", len(graph_chunks))

    # 4. Se nao ha resultados de nenhuma fonte, retorna vazio
    if not vector_chunks and not graph_chunks:
        logger.warning("Nenhum resultado (vetorial ou grafo) encontrado")
        return [], {}

    # 5. Reranking hibrido: combina scores vetoriais + grafo com pesos alpha/beta
    reranked = rerank_hybrid(vector_chunks, graph_chunks, alpha, beta, top_k)

    # 6. Refinamento com ZeroEntropy Zerank 2 (se disponivel)
    if reranked:
        zerank_reranker = get_reranker()
        if zerank_reranker.is_configured():
            reranked = zerank_reranker.rerank(
                query=query_text,
                chunks=reranked,
                top_k=top_k,
            )
            logger.info(
                "[hybrid] Zerank-2 reranking aplicado: %d chunks", len(reranked)
            )
        else:
            logger.debug("[hybrid] Zerank-2 nao configurado, pulando refinamento")

    return reranked, graph_results
