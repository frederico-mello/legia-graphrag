"""
Funcao principal de recuperacao hibrida (vetorial + grafo).
Coordena extracoes, queries Cypher e reranking.
"""

import logging
from typing import Any, Dict, List, Tuple

from .chunks import extract_chunks_from_graph
from .constants import DEFAULT_ALPHA, DEFAULT_BETA, DEFAULT_TOP_K, MIN_VECTOR_SIMILARITY
from .cypher import execute_cypher_queries as execute_cypher_queries_direct
from .cypher_agent import execute_cypher_queries as execute_cypher_queries_agent
from .entities import extract_entities, extract_semantic_terms, semantic_fallback
from .ranking import NORMA_TIPO_BOOST, deduplicate_by_content, rerank_hybrid
from .reranker import get_reranker

logger = logging.getLogger(__name__)


def _entities_are_structured(entities: List[str]) -> bool:
    """Returns True if all entities have a type prefix (artigo:, norma:, tema:, orgao:)."""
    if not entities:
        return False
    for e in entities:
        if ":" not in e:
            return False
        prefix = e.split(":", 1)[0].lower()
        if prefix not in ("artigo", "norma", "tema", "orgao"):
            return False
    return True


def _should_use_agent(entities: List[str]) -> bool:
    """Decide se deve usar o agente LLM em vez do path direto.

    O path direto faz queries Cypher fixas com match exato, o que
    funciona bem para Artigo e Norma (IDs precisos). Para Tema e Orgao,
    o agente LLM com ferramentas flexiveis (CONTAINS, fulltext) e mais eficaz.

    Tambem usa o agente quando ha entidades de multiplos tipos (query complexa).
    """
    if not entities:
        return False

    entity_types = set()
    for e in entities:
        if ":" in e:
            entity_types.add(e.split(":", 1)[0].lower())

    # Se tem apenas artigo e/ou norma, path direto funciona bem
    if entity_types <= {"artigo", "norma"}:
        return False

    # Tema ou Orgao: agente LLM (matching flexivel)
    return True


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
                OPTIONAL MATCH (node)-[:BELONGS_TO]->(n:Norma)
                RETURN node.id AS id,
                       node.content AS text,
                       score,
                       n.tipo AS norma_tipo,
                       n.id_norma AS norma_id
                ORDER BY score DESC
                """,
                index_name=vector_index_name,
                k=top_k * 2,
                embedding=query_embedding,
            )
            records = result.data()
            chunks = [
                {
                    "id": r.get("id", ""),
                    "texto": r.get("text", ""),
                    "score": r.get("score", 0.0),
                    "source": "vector",
                    "norma_tipo": r.get("norma_tipo") or "",
                    "norma_id": r.get("norma_id") or "",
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
    except Exception:
        logger.exception("Erro na busca vetorial")
        return []


def graph_retrieve(
    driver,
    query_text: str,
    top_k: int = DEFAULT_TOP_K,
    search_source: Any = None,
    keywords: List[str] | None = None,
) -> Tuple[List[Dict], Dict]:
    """
    Realiza recuperacao puramente por grafo (sem busca vetorial).

    Fluxo:
        1. Extrai entidades da consulta.
        2. Executa queries Cypher no grafo com base nas entidades.
        3. Se nao ha entidades, usa fallback semantico (fulltext, temas, keywords).
        4. Ordena resultados apenas por graph_score.

    Args:
        driver: Driver do Neo4J
        query_text: Texto da consulta
        top_k: Numero de resultados finais
        search_source: SearchSource para determinar estrategia de busca

    Returns:
        Tuple de (chunks_rerankados, graph_results)
    """
    from src.retrieval.sources import SearchSource

    if search_source is not None:
        source = (
            search_source
            if isinstance(search_source, SearchSource)
            else SearchSource.from_string(str(search_source))
        )
        use_graph = source.use_graph()
    else:
        use_graph = True

    logger.info(
        "Graph retrieve: query='%s...', top_k=%d, use_graph=%s",
        query_text[:50],
        top_k,
        use_graph,
    )

    if not use_graph:
        logger.info("Busca por grafo desabilitada para esta fonte")
        return [], {}

    entities = extract_entities(query_text)
    logger.info("Entidades extraidas: %s", entities)

    graph_results: Dict = {}
    graph_chunks: List[Dict] = []

    if entities:
        use_agent = _should_use_agent(entities)

        if not use_agent:
            logger.info(
                "Usando path direto (sem LLM) para %d entidades",
                len(entities),
            )
            graph_results = execute_cypher_queries_direct(driver, entities)
            graph_chunks = extract_chunks_from_graph(graph_results)

            # Fallback: path direto -> agente
            if not graph_chunks:
                logger.info("Path direto vazio, tentando agente Cypher")
                graph_results = execute_cypher_queries_agent(driver, entities)
                graph_chunks = extract_chunks_from_graph(graph_results)
        else:
            logger.info("Usando agente Cypher (LLM) para %d entidades", len(entities))
            graph_results = execute_cypher_queries_agent(driver, entities)
            graph_chunks = extract_chunks_from_graph(graph_results)
    elif semantic_terms := extract_semantic_terms(query_text):
        logger.info(
            "Nenhuma entidade encontrada, executando fallback semantico com termos: %s",
            semantic_terms,
        )
        graph_chunks, graph_results = semantic_fallback(
            driver=driver,
            query_text=query_text,
            semantic_terms=semantic_terms,
            top_k=top_k,
            keywords=keywords,
        )

    logger.info("Chunks do grafo: %d", len(graph_chunks))

    if not graph_chunks:
        logger.warning("Nenhum resultado do grafo encontrado")
        return [], {}

    reranked = _rank_graph_only(graph_chunks, top_k)

    if reranked:
        zerank_reranker = get_reranker()
        if zerank_reranker.is_configured():
            reranked = zerank_reranker.rerank(
                query=query_text,
                chunks=reranked,
                top_k=top_k,
            )
            logger.info("[graph] Zerank-2 reranking aplicado: %d chunks", len(reranked))
        else:
            logger.debug("[graph] Zerank-2 nao configurado, pulando refinamento")

    return reranked, graph_results


def _rank_graph_only(graph_chunks: List[Dict], top_k: int) -> List[Dict]:
    """
    Ranking apenas por graph_score (sem combinacao com vector).

    Args:
        graph_chunks: Lista de chunks do grafo
        top_k: Numero de resultados

    Returns:
        Lista de chunks ordenados por graph_score, deduplicados por conteudo
    """
    scored = []
    for chunk in graph_chunks:
        graph_score = chunk.get("graph_score", 0.0)
        if graph_score <= 0:
            continue
        norma_tipo = (
            chunk.get("norma_tipo")
            or chunk.get("tipo")
            or chunk.get("metadata", {}).get("norma_tipo")
            or ""
        )
        authority_boost = NORMA_TIPO_BOOST.get(norma_tipo, 1.0)
        final_score = graph_score * authority_boost

        scored.append(
            {
                **chunk,
                "graph_score": round(graph_score, 4),
                "vector_score": 0.0,
                "hybrid_score": round(final_score, 4),
                "source": "graph",
            }
        )

    scored.sort(key=lambda x: x["hybrid_score"], reverse=True)

    # Deduplica por conteudo textual antes de retornar.
    # Garante diversidade nos resultados mesmo quando multiplos
    # chunks/normas diferentes possuem texto identico.
    return deduplicate_by_content(scored, top_k)


def _resolve_search_config(
    search_source: Any, vector_index_name: str
) -> Tuple[str, bool]:
    """Resolve configuracao de busca baseada na fonte.

    Returns:
        Tuple de (effective_index, use_graph)
    """
    from src.retrieval.sources import SearchSource

    if search_source is None:
        return vector_index_name, True

    source = (
        search_source
        if isinstance(search_source, SearchSource)
        else SearchSource.from_string(str(search_source))
    )
    effective_index = source.vector_index_name() or vector_index_name
    use_graph = source.use_graph()
    return effective_index, use_graph


def _do_vector_search_for_hybrid(
    driver, embedder, query_text: str, effective_index: str, top_k: int
) -> List[Dict]:
    """Gera embedding e executa busca vetorial."""
    try:
        query_embedding = embedder.embed_query(query_text)
        if query_embedding:
            chunks = _vector_search(driver, effective_index, query_embedding, top_k)
            logger.info("Chunks vetoriais: %d", len(chunks))
            return chunks
        logger.warning("Embedding da query vazio, pulando busca vetorial")
    except Exception:
        logger.exception("Falha ao gerar embedding da query")
    return []


def _do_graph_search_for_hybrid(
    driver,
    query_text: str,
    entities: list,
    top_k: int,
    keywords: List[str] | None = None,
) -> Tuple[List[Dict], Dict]:
    """Executa busca no grafo com entidades extraidas."""
    graph_chunks: List[Dict] = []
    graph_results: Dict = {}

    if entities:
        use_agent = _should_use_agent(entities)

        if not use_agent:
            logger.info(
                "Usando path direto (sem LLM) para %d entidades estruturadas",
                len(entities),
            )
            graph_results = execute_cypher_queries_direct(driver, entities)
            graph_chunks = extract_chunks_from_graph(graph_results)

            if not graph_chunks:
                logger.info(
                    "Path direto nao retornou resultados, tentando agente Cypher"
                )
                graph_results = execute_cypher_queries_agent(driver, entities)
                graph_chunks = extract_chunks_from_graph(graph_results)
        else:
            logger.info("Usando agente Cypher (LLM) para %d entidades", len(entities))
            graph_results = execute_cypher_queries_agent(driver, entities)
            graph_chunks = extract_chunks_from_graph(graph_results)

    # Fallback semantico quando Cypher nao retorna resultados
    if not graph_chunks:
        semantic_terms = extract_semantic_terms(query_text)
        if semantic_terms:
            logger.info(
                "Cypher nao retornou resultados, executando fallback semantico com termos: %s",
                semantic_terms,
            )
            graph_chunks, graph_results = semantic_fallback(
                driver=driver,
                query_text=query_text,
                semantic_terms=semantic_terms,
                top_k=top_k,
                keywords=keywords,
            )

    return graph_chunks, graph_results


def _apply_hybrid_reranking(
    query_text: str,
    vector_chunks: List[Dict],
    graph_chunks: List[Dict],
    alpha: float,
    beta: float,
    top_k: int,
) -> List[Dict]:
    """Combina e rerankeia resultados com Zerank-2 opcional."""
    reranked = rerank_hybrid(vector_chunks, graph_chunks, alpha, beta, top_k)
    if not reranked:
        return reranked

    zerank_reranker = get_reranker()
    if zerank_reranker.is_configured():
        reranked = zerank_reranker.rerank(
            query=query_text,
            chunks=reranked,
            top_k=top_k,
        )
        logger.info("[hybrid] Zerank-2 reranking aplicado: %d chunks", len(reranked))
    else:
        logger.debug("[hybrid] Zerank-2 nao configurado, pulando refinamento")

    return reranked


def hybrid_retrieve(
    driver,
    vector_index_name: str,
    embedder,
    query_text: str,
    top_k: int = DEFAULT_TOP_K,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    search_source: Any = None,
    keywords: List[str] | None = None,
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
        search_source: SearchSource para determinar estrategia de busca

    Returns:
        Tuple de (chunks_rerankados, graph_results)
    """
    effective_index, use_graph = _resolve_search_config(
        search_source, vector_index_name
    )

    logger.info(
        "Hybrid retrieve: query='%s...', top_k=%d, alpha=%.2f, beta=%.2f, index='%s', use_graph=%s",
        query_text[:50],
        top_k,
        alpha,
        beta,
        effective_index,
        use_graph,
    )

    entities = extract_entities(query_text)
    logger.info("Entidades extraidas: %s", entities)

    vector_chunks = _do_vector_search_for_hybrid(
        driver, embedder, query_text, effective_index, top_k
    )

    graph_chunks: List[Dict] = []
    graph_results: Dict = {}
    if use_graph:
        graph_chunks, graph_results = _do_graph_search_for_hybrid(
            driver, query_text, entities, top_k, keywords
        )
    else:
        logger.info("Busca por grafo desabilitada para esta fonte")

    logger.info("Chunks do grafo: %d", len(graph_chunks))

    if not vector_chunks and not graph_chunks:
        logger.warning("Nenhum resultado (vetorial ou grafo) encontrado")
        return [], {}

    reranked = _apply_hybrid_reranking(
        query_text, vector_chunks, graph_chunks, alpha, beta, top_k
    )

    return reranked, graph_results
