"""
Funcao principal de recuperacao hibrida (vetorial + grafo).
Coordena extracoes, queries Cypher e reranking.
"""

import logging
import os
import threading
from typing import Any, Dict, List, Tuple, TYPE_CHECKING

from .chunks import extract_chunks_from_graph
from .constants import DEFAULT_ALPHA, DEFAULT_BETA, DEFAULT_TOP_K, MIN_VECTOR_SIMILARITY
from .cypher import execute_cypher_queries as execute_cypher_queries_direct
from .cypher_agent import execute_cypher_queries as execute_cypher_queries_agent
from .entities import extract_entities, extract_semantic_terms, semantic_fallback
from .ranking import NORMA_TIPO_BOOST, deduplicate_by_content, rerank_hybrid
from .reranker import get_reranker

if TYPE_CHECKING:
    from neo4j_graphrag.retrievers import (  # noqa: F401
        HybridCypherRetriever,
        VectorCypherRetriever,
    )

logger = logging.getLogger(__name__)

# =============================================================================
# Backend de candidatos da perna vetorial (design D1 / spec hybrid-retrieval)
# -----------------------------------------------------------------------------
# HYBRID_RETRIEVER_BACKEND=custom|graphrag (default 'custom' durante o trabalho;
# o cutover para 'graphrag' só ocorre se os gates D5 passarem). 'custom' é o
# caminho ad-hoc atual (Cypher db.index.vector.queryNodes); 'graphrag' usa o
# HybridCypherRetriever do pacote neo4j-graphrag 1.19.x (vetor + full-text +
# retrieval_query de metadata), com fusão α/β sempre via rerank_hybrid.
# =============================================================================
HYBRID_RETRIEVER_BACKEND = os.getenv("HYBRID_RETRIEVER_BACKEND", "custom").strip().lower()
# Índice full-text de chunks no server real (scripts/create_fulltext_indexes.py)
FULLTEXT_INDEX_NAME = os.getenv("FULLTEXT_INDEX_NAME", "chunk_content_fulltext")

_retriever_registry: Dict[Tuple[int, str], Any] = {}
_retriever_lock = threading.Lock()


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


def _resolve_use_graph(search_source: Any) -> bool:
    """Resolve se a busca por grafo esta habilitada conforme a fonte."""
    from src.retrieval.sources import SearchSource

    if search_source is None:
        return True
    source = (
        search_source
        if isinstance(search_source, SearchSource)
        else SearchSource.from_string(str(search_source))
    )
    return source.use_graph()


def _apply_graph_reranker(
    reranked: List[Dict], query_text: str, top_k: int
) -> List[Dict]:
    """Aplica reranking opcional (Zerank-2) nos resultados do grafo."""
    if not reranked:
        return reranked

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

    return reranked


def graph_retrieve(
    driver,
    query_text: str,
    top_k: int = DEFAULT_TOP_K,
    search_source: Any = None,
    keywords: List[str] | None = None,
) -> Tuple[List[Dict], Dict, Dict]:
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
        Tuple de (chunks_rerankados, graph_results, graph_metadata)
    """
    use_graph = _resolve_use_graph(search_source)

    logger.info(
        "Graph retrieve: query='%s...', top_k=%d, use_graph=%s",
        query_text[:50],
        top_k,
        use_graph,
    )

    graph_metadata: Dict = {
        "entities_detected": [],
        "use_agent_path": False,
        "tools_executed": [],
        "chunks_returned": 0,
        "norms_returned": 0,
        "subgraph_density": 0.0,
        "fallback_used": None,
        "vector_results": 0,
    }

    if not use_graph:
        logger.info("Busca por grafo desabilitada para esta fonte")
        return [], {}, graph_metadata

    entities = extract_entities(query_text)
    logger.info("Entidades extraidas: %s", entities)
    graph_metadata["entities_detected"] = entities or []

    graph_chunks, graph_results, graph_metadata = _do_graph_search_for_hybrid(
        driver, query_text, entities, top_k, keywords
    )
    graph_metadata["vector_results"] = 0

    logger.info("Chunks do grafo: %d", len(graph_chunks))

    if not graph_chunks:
        logger.warning("Nenhum resultado do grafo encontrado")
        return [], {}, graph_metadata

    reranked = _rank_graph_only(graph_chunks, top_k)
    reranked = _apply_graph_reranker(reranked, query_text, top_k)

    graph_metadata["chunks_returned"] = len(reranked)
    graph_metadata["norms_returned"] = len(
        set(c.get("id", c.get("norma_id", "")) for c in reranked)
    )

    return reranked, graph_results, graph_metadata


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


def _fulltext_index_exists(driver, index_name: str) -> bool:
    """True se o índice full-text existe no server (FULLTEXT)."""
    try:
        with driver.session() as session:
            row = session.run(
                "SHOW INDEXES YIELD name, type WHERE name = $name RETURN type",
                name=index_name,
            ).single()
        return bool(row and row.get("type") == "FULLTEXT")
    except Exception:
        logger.exception("Falha ao verificar índice full-text '%s'", index_name)
        return False


_CHUNK_RETRIEVAL_QUERY = (
    "OPTIONAL MATCH (node)-[:BELONGS_TO]->(n:Norma) "
    "RETURN node.id AS chunk_id, node.content AS texto, score, "
    "n.id_norma AS norma_id, n.tipo AS norma_tipo"
)


def _graphrag_result_formatter(record):
    """Converte um neo4j.Record do retriever em RetrieverResultItem.

    Mantém o formato `(content/texto, metadata)` consumido pelo pipeline;
    usado pelo método `.search()` do pacote (o wrapper usa get_search_results).
    """
    from neo4j_graphrag.types import RetrieverResultItem

    return RetrieverResultItem(
        content=record.get("texto") or "",
        metadata={
            "id": str(record.get("chunk_id") or ""),
            "score": record.get("score") or 0.0,
            "norma_id": str(record.get("norma_id") or ""),
            "norma_tipo": record.get("norma_tipo") or "",
        },
    )


def _get_graphrag_retriever(driver, vector_index_name: str):
    """Retorna (lazy, singleton) o retriever do pacote oficial para o backend graphrag.

    - HybridCypherRetriever (vetor + full-text) se o índice full-text existir;
    - VectorCypherRetriever (vetor puro) com warning se o full-text faltar
      (espec hybrid-retrieval: degrada, não interrompe a consulta).

    O embedder é envolvido pelo adapter PackageEmbedderAdapter (interface do
    pacote; vetores idênticos ao caminho atual — spec/task 3.1).
    """
    key = (id(driver), vector_index_name)
    with _retriever_lock:
        if key in _retriever_registry:
            return _retriever_registry[key]

        from src.embedder import PackageEmbedderAdapter, get_embedder

        from neo4j_graphrag.retrievers import (
            HybridCypherRetriever,
            VectorCypherRetriever,
        )

        embedder_adapter = PackageEmbedderAdapter(get_embedder())
        fulltext_ok = _fulltext_index_exists(driver, FULLTEXT_INDEX_NAME)

        if fulltext_ok:
            retriever = HybridCypherRetriever(
                driver=driver,
                vector_index_name=vector_index_name,
                fulltext_index_name=FULLTEXT_INDEX_NAME,
                retrieval_query=_CHUNK_RETRIEVAL_QUERY,
                embedder=embedder_adapter,
                result_formatter=_graphrag_result_formatter,
            )
            logger.info(
                "[graphrag] HybridCypherRetriever criado (index='%s', fulltext='%s')",
                vector_index_name,
                FULLTEXT_INDEX_NAME,
            )
        else:
            logger.warning(
                "[graphrag] Índice full-text '%s' ausente; "
                "degradando para busca vetorial pura (VectorCypherRetriever)",
                FULLTEXT_INDEX_NAME,
            )
            retriever = VectorCypherRetriever(
                driver=driver,
                index_name=vector_index_name,
                retrieval_query=_CHUNK_RETRIEVAL_QUERY,
                embedder=embedder_adapter,
                result_formatter=_graphrag_result_formatter,
            )

        _retriever_registry[key] = retriever
        return retriever


def _graphrag_vector_candidates(
    driver,
    embedder,
    query_text: str,
    effective_index: str,
    top_k: int,
) -> List[Dict]:
    """Candidatos da perna vetorial via pacote oficial (HybridCypherRetriever).

    Retorna List[Dict] no mesmo contrato do caminho custom (_vector_search):
    chaves `id`, `texto`, `score`, `source`, `norma_tipo`, `norma_id` —
    consumidas por rerank_hybrid sem alterar a fusão α/β (design D1).

    Score: no server >= 2026.01 o pacote usa cláusula SEARCH com scores
    normalizados pelo máximo do batch; o limiar MIN_VECTOR_SIMILARITY é
    aplicado nessa escala (registrado em design.md para os gates D5).
    """
    try:
        query_embedding = embedder.embed_query(query_text)
        if not query_embedding:
            logger.warning("Embedding da query vazio, pulando backend graphrag")
            return []

        retriever = _get_graphrag_retriever(driver, effective_index)
        raw = retriever.get_search_results(
            query_text=query_text,
            query_vector=query_embedding,
            top_k=top_k * 2,
            effective_search_ratio=2,
            ranker="naive",
        )
        chunks: List[Dict] = []
        for r in (raw.records or []):
            score = r.get("score") or 0.0
            try:
                score = float(score)
            except (TypeError, ValueError):
                score = 0.0
            if score < MIN_VECTOR_SIMILARITY:
                continue
            chunks.append(
                {
                    "id": str(r.get("chunk_id") or ""),
                    "texto": r.get("texto") or "",
                    "score": round(score, 6),
                    "source": "vector",
                    "norma_tipo": r.get("norma_tipo") or "",
                    "norma_id": str(r.get("norma_id") or ""),
                }
            )
        logger.info(
            "[graphrag] Candidatos do pacote: %d (top_k=%d, limiar>=%.2f)",
            len(chunks),
            top_k,
            MIN_VECTOR_SIMILARITY,
        )
        return chunks
    except Exception:
        logger.exception(
            "[graphrag] Falha no backend de candidatos do pacote — retornando vazio"
        )
        return []


def _do_vector_search_for_hybrid(
    driver, embedder, query_text: str, effective_index: str, top_k: int
) -> List[Dict]:
    """Gera embedding e executa busca vetorial (switch de backend).

    HYBRID_RETRIEVER_BACKEND=custom (default durante o work): caminho ad-hoc
    atual (_vector_search). HYBRID_RETRIEVER_BACKEND=graphrag: pacote oficial
    (_graphrag_vector_candidates). Rollback instantâneo via env var, sem
    rebuild de índice (design D1 / spec hybrid-retrieval).
    """
    backend = HYBRID_RETRIEVER_BACKEND
    if backend == "graphrag":
        return _graphrag_vector_candidates(
            driver, embedder, query_text, effective_index, top_k
        )
    if backend != "custom":
        logger.warning(
            "HYBRID_RETRIEVER_BACKEND='%s' desconhecido; usando backend custom",
            backend,
        )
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
) -> Tuple[List[Dict], Dict, Dict]:
    """Executa busca no grafo com entidades extraidas.

    Returns:
        Tuple de (chunks, graph_results, graph_metadata)
        graph_metadata inclui contagens, tools usadas, entidades detectadas.
    """
    graph_chunks: List[Dict] = []
    graph_results: Dict = {}
    graph_metadata: Dict = {
        "entities_detected": entities or [],
        "use_agent_path": False,
        "tools_executed": [],
        "chunks_returned": 0,
        "norms_returned": 0,
        "subgraph_density": 0.0,
        "fallback_used": None,
    }

    if entities:
        use_agent = _should_use_agent(entities)

        if not use_agent:
            logger.info(
                "Usando path direto (sem LLM) para %d entidades estruturadas",
                len(entities),
            )
            graph_results = execute_cypher_queries_direct(driver, entities)
            graph_chunks = extract_chunks_from_graph(graph_results)
            graph_metadata["use_agent_path"] = False

            if not graph_chunks:
                logger.info(
                    "Path direto nao retornou resultados, tentando agente Cypher"
                )
                graph_results = execute_cypher_queries_agent(driver, entities)
                graph_chunks = extract_chunks_from_graph(graph_results)
                graph_metadata["use_agent_path"] = True
                graph_metadata["tools_executed"] = list(
                    graph_results.get("_tools_executed", [])
                )
        else:
            logger.info("Usando agente Cypher (LLM) para %d entidades", len(entities))
            graph_results = execute_cypher_queries_agent(driver, entities)
            graph_chunks = extract_chunks_from_graph(graph_results)
            graph_metadata["use_agent_path"] = True
            graph_metadata["tools_executed"] = list(
                graph_results.get("_tools_executed", [])
            )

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
            graph_metadata["fallback_used"] = "semantic"

    graph_metadata["chunks_returned"] = len(graph_chunks)
    graph_metadata["norms_returned"] = len(
        set(c.get("id", c.get("norma_id", "")) for c in graph_chunks)
    )

    return graph_chunks, graph_results, graph_metadata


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
) -> Tuple[List[Dict], Dict, Dict]:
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
        Tuple de (chunks_rerankados, graph_results, graph_metadata)
        graph_metadata inclui contagens, tools usadas, entidades detectadas,
        densidade do subgrafo tocado.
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
    graph_metadata: Dict = {
        "entities_detected": entities or [],
        "use_agent_path": False,
        "tools_executed": [],
        "chunks_returned": 0,
        "norms_returned": 0,
        "subgraph_density": 0.0,
        "fallback_used": None,
        "vector_results": len(vector_chunks),
        "retriever_backend": HYBRID_RETRIEVER_BACKEND,
    }
    if use_graph:
        graph_chunks, graph_results, graph_metadata = _do_graph_search_for_hybrid(
            driver, query_text, entities, top_k, keywords
        )
    else:
        logger.info("Busca por grafo desabilitada para esta fonte")
    graph_metadata["vector_results"] = len(vector_chunks)
    graph_metadata["retriever_backend"] = HYBRID_RETRIEVER_BACKEND

    logger.info("Chunks do grafo: %d", len(graph_chunks))

    if not vector_chunks and not graph_chunks:
        logger.warning("Nenhum resultado (vetorial ou grafo) encontrado")
        return [], {}, graph_metadata

    reranked = _apply_hybrid_reranking(
        query_text, vector_chunks, graph_chunks, alpha, beta, top_k
    )

    return reranked, graph_results, graph_metadata
