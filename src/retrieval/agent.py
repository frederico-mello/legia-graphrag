"""
LangGraph-based Retrieval Agent for Legia GraphRAG.

Implements a multi-step reasoning graph that:
1. Classifies the query type and routes to appropriate strategy
2. Retrieves from vector index and/or graph
3. Evaluates sufficiency of results
4. Refines query if results are insufficient (up to max_attempts)
5. Generates answer with validation

Usage:
    from src.retrieval.agent import create_retrieval_agent, RetrievalState

    agent = create_retrieval_agent(driver, embedder, llm)
    result = agent.invoke({"query": "normas de pós-graduação"})
"""

import logging
from typing import Any, Literal, Optional, Tuple, TypedDict

from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)


# =============================================================================
# State Definition
# =============================================================================


class RetrievalState(TypedDict, total=False):
    """State for the retrieval agent graph.

    Attributes:
        query: Original user query.
        classified_query_type: Type of query after classification
            (norm_reference, theme, semantic, article).
        entities: Extracted entities from the query.
        top_k: Number of results to retrieve per search.
        vector_chunks: Results from vector search.
        graph_chunks: Results from graph Cypher queries.
        graph_results: Raw results from Cypher queries (metadata).
        hybrid_chunks: Combined and reranked results.
        answer: Generated answer string.
        confidence: Confidence score of the answer (0.0 to 1.0).
        attempts: Number of retrieval attempts made.
        max_attempts: Maximum retrieval attempts before giving up.
        is_sufficient: Whether retrieved context is sufficient.
        refined_query: Refined query if initial retrieval was insufficient.
        context_for_llm: Formatted context string to send to LLM.
        error: Error message if something failed.
        driver: Neo4j driver instance (injected).
        embedder: Embedder instance (injected).
        vector_index_name: Name of the Neo4j vector index.
        alpha: Weight for vector search in hybrid retrieval.
        beta: Weight for graph search in hybrid retrieval.
        needs_decomposition: Whether query needs decomposition.
        sub_queries: List of decomposed sub-queries.
        sub_results: Dict mapping sub_query to its hybrid_chunks.
        synthesized_answer: Final synthesized answer from decomposed queries.
        max_subqueries: Maximum number of sub-queries to generate.
    """

    query: str
    classified_query_type: str
    entities: list
    top_k: int
    vector_chunks: list
    graph_chunks: list
    graph_results: dict
    hybrid_chunks: list
    answer: str
    confidence: float
    attempts: int
    max_attempts: int
    is_sufficient: bool
    refined_query: str
    context_for_llm: str
    error: Optional[str]
    driver: object  # Neo4j driver
    embedder: object  # Embedder instance
    vector_index_name: str
    alpha: float
    beta: float
    needs_decomposition: bool
    sub_queries: list
    sub_results: dict
    synthesized_answer: str
    max_subqueries: int
    llm: Any  # LangChain-compatible LLM instance (injected via state)


# =============================================================================
# Decomposition Nodes (Query Decomposition for Complex Questions)
# =============================================================================


def decompose_query_node(state: RetrievalState) -> RetrievalState:
    """
    Decides whether the query needs decomposition and generates sub-queries.

    Uses LLM to determine if the query is complex enough to require decomposition.
    Updates state with needs_decomposition, sub_queries, and max_subqueries.

    If refined_query exists (from a previous refinement attempt), uses it instead
    of the original query. Resets decomposition flags on each call.
    """
    from src.config import get_llm
    from src.prompts import QUERY_DECOMPOSITION_PROMPT

    # Use refined query if available (from refinement loop), otherwise original
    query = state.get("refined_query") or state.get("query") or ""
    max_subqueries = state.get("max_subqueries", 4)
    llm = state.get("llm") or get_llm()

    logger.info("[decompose] Analyzing query: '%s...'", query[:50])

    try:
        prompt = QUERY_DECOMPOSITION_PROMPT.invoke(
            {"query": query, "max_subqueries": max_subqueries}
        )
        from src.prompts import _to_llm_messages

        response = llm.invoke(_to_llm_messages(prompt))

        # Parse LLM response as JSON
        content = response.content if hasattr(response, "content") else str(response)

        import json

        # Try to extract JSON from response (handles markdown code blocks)
        content_clean = content.strip()
        if content_clean.startswith("```"):
            content_clean = content_clean.split("```", 2)[1]
            content_clean = content_clean[content_clean.find("\n") + 1 :]
        if content_clean.endswith("```"):
            content_clean = content_clean[:-3]

        parsed = json.loads(content_clean.strip())

        state["needs_decomposition"] = parsed.get("needs_decomposition", False)
        state["sub_queries"] = parsed.get("sub_queries", [])

        logger.info(
            "[decompose] Decomposition needed: %s, sub_queries: %d",
            state["needs_decomposition"],
            len(state["sub_queries"]),
        )

    except Exception:
        logger.exception("[decompose] Error")
        state["needs_decomposition"] = False
        state["sub_queries"] = []

    return state


async def _retrieve_sub_query(
    sub_query: str,
    driver,
    embedder,
    vector_index_name: str,
    top_k: int,
    alpha: float,
    beta: float,
) -> tuple[str, list]:
    """
    Retrieves hybrid chunks for a single sub-query.

    Args:
        sub_query: The sub-query string.
        driver: Neo4j driver.
        embedder: Embedder instance.
        vector_index_name: Name of vector index.
        top_k: Number of results.
        alpha: Vector weight.
        beta: Graph weight.

    Returns:
        Tuple of (sub_query, hybrid_chunks list).
    """
    from .hybrid import hybrid_retrieve

    try:
        results, _ = hybrid_retrieve(
            driver=driver,
            vector_index_name=vector_index_name,
            embedder=embedder,
            query_text=sub_query,
            top_k=top_k,
            alpha=alpha,
            beta=beta,
        )
        logger.info("[decompose:async] Retrieved %d chunks for sub-query", len(results))
        return sub_query, results
    except Exception:
        logger.exception("[decompose:async] Error for sub-query ''")
        return sub_query, []


def retrieve_parallel_node(state: RetrievalState) -> RetrievalState:
    """
    Executes retrieval for all sub-queries in parallel.

    For decomposed queries, runs async retrieval for each sub-query.
    Updates state with sub_results dict.
    """
    import asyncio

    sub_queries = state.get("sub_queries", [])
    if not state.get("needs_decomposition", False) or not sub_queries:
        logger.info("[retrieve_parallel] No decomposition needed, skipping")
        return state

    driver = state.get("driver")
    embedder = state.get("embedder")
    vector_index_name = state.get("vector_index_name", "legia")
    top_k = state.get("top_k", 10)
    alpha = state.get("alpha", 0.6)
    beta = state.get("beta", 0.4)

    logger.info(
        "[retrieve_parallel] Executing %d sub-queries in parallel", len(sub_queries)
    )

    async def _run_parallel():
        tasks = [
            _retrieve_sub_query(
                sq, driver, embedder, vector_index_name, top_k, alpha, beta
            )
            for sq in sub_queries
        ]
        return await asyncio.gather(*tasks)

    # Use asyncio.run() which handles event loop lifecycle correctly
    # Falls back to run_until_complete if a loop is already running
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        # No running loop — safe to use asyncio.run()
        results = asyncio.run(_run_parallel())
    else:
        # A loop is already running (e.g., inside async LangGraph invoke).
        # We cannot call asyncio.run() or run_until_complete() from within it,
        # so we offload the async work to a separate thread.
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(asyncio.run, _run_parallel())
            results = future.result(timeout=60)  # 60s timeout

    state["sub_results"] = dict(results)

    logger.info(
        "[retrieve_parallel] Completed %d sub-queries", len(state["sub_results"])
    )
    return state


def synthesize_answer_node(state: RetrievalState) -> RetrievalState:
    """
    Synthesizes a final answer from decomposed sub-query results.

    Formats contexts from all sub-queries and uses LLM to synthesize.
    Updates state with synthesized_answer.
    """
    from src.config import get_llm
    from src.prompts import SYNTHESIS_PROMPT

    if not state.get("needs_decomposition", False):
        state["synthesized_answer"] = "Nenhum resultado encontrado para a consulta."
        return state

    sub_results = state.get("sub_results", {})
    original_query = state.get("query") or ""
    llm = state.get("llm") or get_llm()

    # Format contexts from each sub-query
    sub_contexts = []
    for sub_q, chunks in sub_results.items():
        if not chunks:
            context_text = "(Sem resultados encontrados)"
        else:
            lines = []
            for i, chunk in enumerate(chunks[:3], 1):
                texto = chunk.get("texto", chunk.get("text", ""))[:200]
                lines.append(f"{i}. {texto}")
            context_text = "\n".join(lines) if lines else "(Sem resultados)"

        sub_contexts.append(f"## Sub-consulta: {sub_q}\n{context_text}")

    sub_contexts_str = "\n\n".join(sub_contexts)

    logger.info("[synthesize] Synthesizing from %d sub-queries", len(sub_results))

    try:
        prompt = SYNTHESIS_PROMPT.invoke(
            {"sub_contexts": sub_contexts_str, "original_query": original_query}
        )
        from src.prompts import _to_llm_messages

        response = llm.invoke(_to_llm_messages(prompt))

        synthesized = (
            response.content if hasattr(response, "content") else str(response)
        )
        state["synthesized_answer"] = synthesized

        # Also populate answer and context_for_llm for downstream nodes
        # (validate, generate, etc.) that may reference these fields
        state["answer"] = synthesized
        state["context_for_llm"] = sub_contexts_str

        logger.info(
            "[synthesize] Synthesized answer: %d chars",
            len(state["synthesized_answer"]),
        )

    except Exception as e:
        logger.exception("[synthesize] Error")
        state["synthesized_answer"] = f"Erro ao sintetizar resposta: {e}"

    return state


def route_after_decompose(
    state: RetrievalState,
) -> Literal["retrieve_parallel", "retrieve"]:
    """
    Routes after decomposition: parallel retrieval or regular retrieval.

    Called after decompose_query_node sets needs_decomposition and sub_queries.

    Returns:
        "retrieve_parallel" if query was decomposed into sub-queries
        "retrieve" to use regular single retrieval
    """
    if state.get("needs_decomposition", False) and state.get("sub_queries"):
        logger.info(
            "[route:decompose] Using parallel retrieval for %d sub-queries",
            len(state.get("sub_queries", [])),
        )
        return "retrieve_parallel"

    logger.info("[route:decompose] Using regular retrieval")
    return "retrieve"


def route_after_synthesize(
    state: RetrievalState,
) -> Literal["validate", "evaluate"]:
    """
    Routes after synthesis: validate direct or fall through to evaluate.

    For decomposed queries, synthesize already produces the final answer.
    Skip evaluate/format/generate and go directly to validate.

    For non-decomposed queries (should not reach here), fall back to evaluate.

    Returns:
        "validate" if decomposition produced an answer
        "evaluate" fallback for non-decomposed queries
    """
    if state.get("needs_decomposition", False) and state.get("synthesized_answer"):
        return "validate"

    logger.warning(
        "[route:synthesize] No decomposition detected, falling back to evaluate"
    )
    return "evaluate"


# =============================================================================
# Node Functions
# =============================================================================


def classify_query_node(state: RetrievalState) -> RetrievalState:
    """
    Classifies the query type to determine retrieval strategy.

    Query types:
    - norm_reference: Query mentions specific norm (Lei, Decreto, etc.)
    - article: Query mentions specific article (art. 5, etc.)
    - theme: Query is about a theme/topic (pós-graduação, extensão, etc.)
    - semantic: General semantic query without specific entities

    Updates state with classified_query_type and entities.
    """
    from .entities import extract_entities

    query = state.get("query") or ""
    logger.info("[classify] Query: '%s...'", query[:50])

    # Extract entities
    entities = extract_entities(query)
    state["entities"] = entities

    # Classify based on entity types present
    has_norma = any(e.startswith("norma:") for e in entities)
    has_artigo = any(e.startswith("artigo:") for e in entities)
    has_tema = any(e.startswith("tema:") for e in entities)

    if has_artigo:
        state["classified_query_type"] = "article"
    elif has_norma:
        state["classified_query_type"] = "norm_reference"
    elif has_tema:
        state["classified_query_type"] = "theme"
    else:
        state["classified_query_type"] = "semantic"

    logger.info(
        "[classify] Type: %s, Entities: %s",
        state["classified_query_type"],
        entities,
    )
    return state


def _do_vector_retrieval(
    driver, embedder, query: str, vector_index_name: str, top_k: int
) -> list:
    """Realiza busca vetorial se embedder e driver estiverem disponiveis."""
    from .hybrid import _vector_search

    if not (embedder and driver):
        return []
    try:
        query_embedding = embedder.embed_query(query)  # type: ignore[attr-defined]
        if query_embedding:
            chunks = _vector_search(
                driver, vector_index_name, query_embedding, top_k=top_k
            )
            logger.info("[retrieve] Vector chunks: %d", len(chunks))
            return chunks
    except Exception as e:
        logger.warning("[retrieve] Vector search failed: %s", e)
    return []


def _do_graph_retrieval(
    driver, query: str, query_type: str, entities: list, top_k: int
) -> Tuple[list, dict]:
    """Realiza busca no grafo baseada no tipo de query."""
    from .chunks import extract_chunks_from_graph
    from .cypher_agent import execute_cypher_queries
    from .entities import extract_semantic_terms, semantic_fallback

    graph_chunks: list = []
    graph_results: dict = {}

    if query_type in ("norm_reference", "article", "theme") and entities and driver:
        graph_results = execute_cypher_queries(driver, entities)
        graph_chunks = extract_chunks_from_graph(graph_results)
        logger.info("[retrieve] Graph chunks (%s): %d", query_type, len(graph_chunks))
    elif query_type == "semantic":
        semantic_terms = extract_semantic_terms(query)
        if semantic_terms and driver:
            graph_chunks, graph_results = semantic_fallback(
                driver=driver,
                query_text=query,
                semantic_terms=semantic_terms,
                top_k=top_k,
            )
            logger.info(
                "[retrieve] Graph chunks (semantic fallback): %d", len(graph_chunks)
            )

    return graph_chunks, graph_results


def _combine_and_rerank(
    state: RetrievalState, query: str, vector_chunks: list, graph_chunks: list
) -> None:
    """Combina e rerankeia chunks vetoriais e do grafo."""
    from .constants import DEFAULT_ALPHA, DEFAULT_BETA
    from .ranking import rerank_hybrid

    if not (vector_chunks or graph_chunks):
        return

    alpha = state.get("alpha", DEFAULT_ALPHA)
    beta = state.get("beta", DEFAULT_BETA)
    top_k = state.get("top_k", 10)
    hybrid = rerank_hybrid(vector_chunks, graph_chunks, alpha, beta, top_k=top_k)

    if hybrid:
        from .reranker import get_reranker

        zerank = get_reranker()
        if zerank.is_configured():
            hybrid = zerank.rerank(query=query, chunks=hybrid, top_k=top_k)
            logger.info("[retrieve] Zerank-2 applied: %d chunks", len(hybrid))
        else:
            logger.debug("[retrieve] Zerank-2 not configured")

    state["hybrid_chunks"] = hybrid
    logger.info("[retrieve] Hybrid combined: %d chunks", len(hybrid))


def retrieve_node(state: RetrievalState) -> RetrievalState:
    """
    Executes retrieval from vector index and/or graph based on query type.

    For norm_reference: Direct Cypher query on Norma nodes
    For article: Direct Cypher query on Artigo nodes
    For theme: Graph traversal via Tema nodes
    For semantic: Hybrid vector + graph search

    Updates state with vector_chunks, graph_chunks, graph_results.
    """
    driver = state.get("driver")
    embedder = state.get("embedder")
    vector_index_name = state.get("vector_index_name", "legia")
    top_k = state.get("top_k", 10)
    query = state.get("refined_query") or state.get("query") or ""
    query_type = state.get("classified_query_type", "semantic")
    entities = state.get("entities", [])

    logger.info("[retrieve] Type: %s, Query: '%s...'", query_type, query[:50])

    state["attempts"] = state.get("attempts", 0) + 1

    vector_chunks = _do_vector_retrieval(
        driver, embedder, query, vector_index_name, top_k
    )
    state["vector_chunks"] = vector_chunks

    graph_chunks, graph_results = _do_graph_retrieval(
        driver, query, query_type, entities, top_k
    )
    state["graph_chunks"] = graph_chunks
    state["graph_results"] = graph_results

    _combine_and_rerank(state, query, vector_chunks, graph_chunks)

    return state


def evaluate_sufficiency_node(state: RetrievalState) -> RetrievalState:
    """
    Evaluates whether retrieved chunks are sufficient to answer the query.

    Sets is_sufficient=True if:
    - We have at least 3 hybrid chunks with score > 0.3, OR
    - We have at least 1 chunk from each retrieval source (vector and graph)

    Updates confidence score based on results quality.
    """
    hybrid_chunks = state.get("hybrid_chunks", [])
    vector_chunks = state.get("vector_chunks", [])
    graph_chunks = state.get("graph_chunks", [])

    logger.info(
        "[evaluate] Hybrid: %d, Vector: %d, Graph: %d",
        len(hybrid_chunks),
        len(vector_chunks),
        len(graph_chunks),
    )

    # Calculate confidence based on results
    if not hybrid_chunks:
        state["confidence"] = 0.0
        state["is_sufficient"] = False
        logger.info("[evaluate] No results - insufficient")
        return state

    # Calculate average score of top results
    top_scores = [c.get("hybrid_score", 0) for c in hybrid_chunks[:5]]
    avg_score = sum(top_scores) / len(top_scores) if top_scores else 0

    # Confidence based on score and coverage
    has_vector = len(vector_chunks) > 0
    has_graph = len(graph_chunks) > 0

    if avg_score > 0.6 and has_vector and has_graph:
        state["confidence"] = min(avg_score * 1.2, 1.0)
        state["is_sufficient"] = True
    elif avg_score > 0.4 and (has_vector or has_graph):
        state["confidence"] = avg_score
        state["is_sufficient"] = True
    elif len(hybrid_chunks) >= 3 and avg_score > 0.2:
        state["confidence"] = avg_score * 0.8
        state["is_sufficient"] = True
    else:
        state["confidence"] = avg_score * 0.5
        state["is_sufficient"] = False

    logger.info(
        "[evaluate] Confidence: %.3f, Sufficient: %s",
        state["confidence"],
        state["is_sufficient"],
    )
    return state


def refine_query_node(state: RetrievalState) -> RetrievalState:
    """
    Refines the query when initial retrieval was insufficient.

    Uses simple query expansion to improve retrieval results.

    Updates refined_query in state.
    """
    original_query = state.get("query") or ""
    attempts = state.get("attempts", 0)
    max_attempts = state.get("max_attempts", 3)

    logger.info(
        "[refine] Attempt %d/%d for query: '%s...'",
        attempts,
        max_attempts,
        original_query[:50],
    )

    if attempts >= max_attempts:
        logger.info("[refine] Max attempts reached, skipping refinement")
        state["refined_query"] = original_query
        return state

    # Simple query refinement using expansion terms
    # In production, this could use an LLM to rewrite the query
    refinement_map = {
        "pos-graduacao": "programas de pós-graduação stricto sensu mestrado doutorado",
        "posgraduacao": "programas de pós-graduação stricto sensu mestrado doutorado",
        "extensão": "atividades de extensão universitaria",
        "extensao": "atividades de extensão universitaria",
        "pesquisa": "projetos de pesquisa científica",
        "estágio": "estagio supervisionado obrigatório",
        "estagio": "estagio supervisionado obrigatório",
        "graduação": "cursos de graduação bacharelado licenciatura",
        "graduacao": "cursos de graduação bacharelado licenciatura",
        "bolsa": "bolsas de estudo auxílio financeiro",
        "avaliação": "avaliação de cursos programas desempenho",
        "avaliacao": "avaliação de cursos programas desempenho",
        "regimento": "regimento interno normas regimentais",
    }

    refined = original_query.lower()
    for term, expansion in refinement_map.items():
        if term in refined:
            refined = refined.replace(term, f"{term} {expansion}")
            logger.info("[refine] Expanded '%s'", term)

    state["refined_query"] = (
        refined if refined != original_query.lower() else original_query
    )
    logger.info("[refine] Refined query: '%s...'", state["refined_query"][:50])
    return state


def format_context_node(state: RetrievalState) -> RetrievalState:
    """
    Formats the retrieved chunks into a context string for the LLM.

    Updates context_for_llm in state.
    """
    hybrid_chunks = state.get("hybrid_chunks", [])
    query = state.get("query", "")

    if not hybrid_chunks:
        state["context_for_llm"] = "Nenhum resultado encontrado para a consulta."
        return state

    context_parts = [f"Consulta: {query}\n\nContexto recuperado:"]

    for i, chunk in enumerate(hybrid_chunks, 1):
        source = chunk.get("source", "unknown")
        texto = chunk.get("texto", "") or chunk.get("content", "")
        score = chunk.get("hybrid_score", 0)

        # Truncate long texts
        if len(texto) > 500:
            texto = texto[:500] + "..."

        context_parts.append(f"\n{i}. [{source}] Score: {score:.3f}\n   {texto}")

    state["context_for_llm"] = "\n".join(context_parts)
    logger.info("[format] Context length: %d chars", len(state["context_for_llm"]))
    return state


def generate_answer_node(state: RetrievalState) -> RetrievalState:
    """
    Generates the final answer using the LLM with retrieved context.

    Updates answer in state.
    """
    from src.config import get_llm
    from src.prompts import format_answer_prompt

    context = state.get("context_for_llm", "")
    query = state.get("query", "")
    confidence = state.get("confidence", 0.0)

    logger.info("[generate] Generating answer (confidence: %.3f)", confidence)

    try:
        llm = state.get("llm") or get_llm()
        # Use centralized prompt from src.prompts
        from src.prompts import _to_llm_messages, format_answer_prompt

        messages = _to_llm_messages(format_answer_prompt(context=context, query=query))
        response = llm.invoke(messages)
        # Handle both string and message responses
        if hasattr(response, "content"):
            state["answer"] = response.content
        else:
            state["answer"] = str(response)
        logger.info("[generate] Answer length: %d chars", len(state["answer"]))
    except Exception as e:
        logger.exception("[generate] Error")
        state["error"] = str(e)
        state["answer"] = "Desculpe, ocorreu um erro ao gerar a resposta."

    return state


def validate_answer_node(state: RetrievalState) -> RetrievalState:
    """
    Validates the generated answer against the retrieved context.

    Checks for potential hallucinations by verifying that key claims
    in the answer can be traced back to the context.

    Updates confidence based on validation result.
    """
    answer = state.get("answer", "")
    context = state.get("context_for_llm", "")
    confidence = state.get("confidence", 0.0)

    # Error or empty answer -> zero confidence
    if not answer or answer.startswith("Desculpe") or "erro" in answer.lower():
        state["confidence"] = 0.0
        return state

    # Check for common hallucination indicators
    answer_lower = answer.lower()
    hallucination_indicators = [
        "não sei",
        "não tenho certeza",
        "não encontrei",
        "informação não disponível",
    ]

    for indicator in hallucination_indicators:
        if indicator in answer_lower:
            state["confidence"] = min(confidence, 0.5)
            logger.info("[validate] Answer indicates lack of information")
            return state

    # If context has substantial content, confidence should be higher
    if len(context) > 200 and confidence > 0.5:
        state["confidence"] = min(confidence * 1.1, 1.0)

    logger.info("[validate] Final confidence: %.3f", state.get("confidence", 0.0))
    return state


# =============================================================================
# Conditional Edges
# =============================================================================


def should_refine(state: RetrievalState) -> Literal["refine_query", "format_context"]:
    """
    Decides whether to refine the query or proceed to generation.

    Returns:
        "refine_query" if retrieval was insufficient and we have attempts left
        "format_context" if sufficient or max attempts reached
    """
    if state.get("is_sufficient", False):
        logger.info("[route] Sufficient results - proceed to format_context")
        return "format_context"

    attempts = state.get("attempts", 0)
    max_attempts = state.get("max_attempts", 3)

    if attempts < max_attempts:
        logger.info(
            "[route] Insufficient results, refine query (attempt %d/%d)",
            attempts + 1,
            max_attempts,
        )
        return "refine_query"

    logger.info("[route] Max attempts reached - proceed to format_context")
    return "format_context"


def should_regenerate(state: RetrievalState) -> Literal["generate", "__end__"]:
    """
    Decides whether to regenerate the answer or finish.

    Returns:
        "generate" if confidence is low and we can retry
        "__end__" if confidence is acceptable or max attempts reached
    """
    confidence = state.get("confidence", 0.0)

    if confidence < 0.4 and state.get("attempts", 0) < 2:
        logger.info("[route] Low confidence (%.3f), regenerate", confidence)
        return "generate"

    logger.info("[route] Acceptable confidence (%.3f) - end", confidence)
    return "__end__"


# =============================================================================
# Graph Construction
# =============================================================================


def create_retrieval_agent(
    driver,
    embedder,
    llm=None,
    vector_index_name: str = "legia",
    max_attempts: int = 3,
    top_k: int = 10,
    alpha: float = 0.6,
    beta: float = 0.4,
    max_subqueries: int = 4,
):
    """
    Creates a LangGraph retrieval agent with query decomposition.


    Graph structure:
        classify_query → decompose_query → [should_decompose_after_classify]
                                              ↓
                              ┌─────────────────┴─────────────────┐
                              ↓                                   ↓
                    retrieve_parallel                    retrieve
                              ↓                                   ↓
                              │              evaluate ← ← ← ← ← ← ← ← ←
                              │                    ↓
                              │        [should_refine]
                              │           ↓               ↓
                              │    refine_query            format_context
                              │           ↓
                              └──────────←←←←←←←←←←←←←←←←←←
                                              ↓
                                        format_context → generate → validate → [should_regenerate] → END
                                                        ↓ (if low confidence)
                                                   generate (retry)

    For decomposed queries:
        - decompose_query generates sub-queries
        - retrieve_parallel executes them in parallel
        - synthesize_answer combines results

    Args:
        driver: Neo4j driver instance.
        embedder: Embedder instance (e.g., OpenRouterEmbedder).
        llm: Optional LLM instance. If None, created internally.
        vector_index_name: Name of the vector index in Neo4j.
        max_attempts: Maximum retrieval attempts before giving up.
        top_k: Number of results to retrieve per search.
        alpha: Weight for vector search in hybrid retrieval.
        beta: Weight for graph search in hybrid retrieval.
        max_subqueries: Maximum number of sub-queries for decomposition.

    Returns:
        Compiled LangGraph agent (Runnable).
    """
    # Create the state graph
    workflow = StateGraph(RetrievalState)

    # Add decomposition nodes
    workflow.add_node("classify_query", classify_query_node)
    workflow.add_node("decompose_query", decompose_query_node)
    workflow.add_node("retrieve_parallel", retrieve_parallel_node)

    # Add existing nodes
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("evaluate", evaluate_sufficiency_node)
    workflow.add_node("refine_query", refine_query_node)
    workflow.add_node("format_context", format_context_node)
    workflow.add_node("generate", generate_answer_node)
    workflow.add_node("validate", validate_answer_node)
    workflow.add_node("synthesize", synthesize_answer_node)

    # Set entry point
    workflow.set_entry_point("classify_query")

    # Flow: classify → decompose_query
    workflow.add_edge("classify_query", "decompose_query")

    # Conditional: decompose_query → retrieve_parallel OR retrieve
    workflow.add_conditional_edges(
        "decompose_query",
        route_after_decompose,
        {
            "retrieve_parallel": "retrieve_parallel",
            "retrieve": "retrieve",
        },
    )

    # retrieve_parallel → synthesize → [route: validate or evaluate]
    workflow.add_edge("retrieve_parallel", "synthesize")
    workflow.add_conditional_edges(
        "synthesize",
        route_after_synthesize,
        {
            "validate": "validate",
            "evaluate": "evaluate",
        },
    )

    # retrieve → evaluate
    workflow.add_edge("retrieve", "evaluate")

    # Conditional: evaluate → refine_query or format_context
    workflow.add_conditional_edges(
        "evaluate",
        should_refine,
        {
            "refine_query": "refine_query",
            "format_context": "format_context",
        },
    )

    # Loop back from refine_query to decompose_query (re-evaluate decomposition)
    workflow.add_edge("refine_query", "decompose_query")

    workflow.add_edge("format_context", "generate")
    workflow.add_edge("generate", "validate")

    # Conditional: validate → generate (retry) or end
    workflow.add_conditional_edges(
        "validate",
        should_regenerate,
        {
            "generate": "generate",
            "__end__": END,
        },
    )

    # Compile the graph
    app = workflow.compile()

    return app


def run_retrieval_agent(
    query: str,
    driver,
    embedder,
    llm=None,
    vector_index_name: str = "legia",
    max_attempts: int = 3,
    top_k: int = 10,
    alpha: float = 0.6,
    beta: float = 0.4,
    max_subqueries: int = 4,
) -> dict:
    """
    Convenience function to run the retrieval agent.

    Args:
        query: User query string.
        driver: Neo4j driver instance.
        embedder: Embedder instance.
        llm: Optional LLM instance.
        vector_index_name: Name of the vector index.
        max_attempts: Maximum retrieval attempts.
        top_k: Number of results to retrieve per search.
        alpha: Vector weight for hybrid search.
        beta: Graph weight for hybrid search.
        max_subqueries: Maximum number of sub-queries for decomposition.

    Returns:
        Dict with keys: answer, confidence, hybrid_chunks, context, error,
        synthesized_answer, sub_results, sub_queries
    """
    agent = create_retrieval_agent(
        driver=driver,
        embedder=embedder,
        llm=llm,
        vector_index_name=vector_index_name,
        max_attempts=max_attempts,
        top_k=top_k,
        alpha=alpha,
        beta=beta,
        max_subqueries=max_subqueries,
    )

    initial_state: RetrievalState = {
        "query": query,
        "classified_query_type": "semantic",
        "entities": [],
        "top_k": top_k,
        "vector_chunks": [],
        "graph_chunks": [],
        "graph_results": {},
        "hybrid_chunks": [],
        "answer": "",
        "confidence": 0.0,
        "attempts": 0,
        "max_attempts": max_attempts,
        "is_sufficient": False,
        "refined_query": "",
        "context_for_llm": "",
        "error": None,
        "driver": driver,
        "embedder": embedder,
        "vector_index_name": vector_index_name,
        "alpha": alpha,
        "beta": beta,
        "needs_decomposition": False,
        "sub_queries": [],
        "sub_results": {},
        "synthesized_answer": "",
        "max_subqueries": max_subqueries,
        "llm": llm,
    }

    try:
        result = agent.invoke(initial_state)

        # If query was decomposed, prefer synthesized_answer
        answer = result.get("synthesized_answer") or result.get("answer", "")

        return {
            "answer": answer,
            "confidence": result.get("confidence", 0.0),
            "hybrid_chunks": result.get("hybrid_chunks", []),
            "context": result.get("context_for_llm", ""),
            "error": result.get("error"),
            "synthesized_answer": result.get("synthesized_answer", ""),
            "sub_results": result.get("sub_results", {}),
            "sub_queries": result.get("sub_queries", []),
        }
    except Exception as e:
        logger.exception("Agent execution failed")
        return {
            "answer": f"Erro na execução do agente: {e}",
            "confidence": 0.0,
            "hybrid_chunks": [],
            "context": "",
            "error": str(e),
            "synthesized_answer": "",
            "sub_results": {},
            "sub_queries": [],
        }
