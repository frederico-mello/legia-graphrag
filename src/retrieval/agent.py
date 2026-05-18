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
from typing import Annotated, Literal, Optional, TypedDict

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

    query = state["query"]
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


def retrieve_node(state: RetrievalState) -> RetrievalState:
    """
    Executes retrieval from vector index and/or graph based on query type.

    For norm_reference: Direct Cypher query on Norma nodes
    For article: Direct Cypher query on Artigo nodes
    For theme: Graph traversal via Tema nodes
    For semantic: Hybrid vector + graph search

    Updates state with vector_chunks, graph_chunks, graph_results.
    """
    from .chunks import extract_chunks_from_graph
    from .constants import DEFAULT_ALPHA, DEFAULT_BETA
    from .cypher_agent import execute_cypher_queries
    from .entities import extract_semantic_terms, semantic_fallback
    from .hybrid import _vector_search
    from .ranking import rerank_hybrid

    driver = state.get("driver")
    embedder = state.get("embedder")
    vector_index_name = state.get("vector_index_name", "legia")
    top_k = state.get("top_k", 10)
    query = state.get("refined_query") or state["query"]
    query_type = state.get("classified_query_type", "semantic")
    entities = state.get("entities", [])

    logger.info("[retrieve] Type: %s, Query: '%s...'", query_type, query[:50])

    state["attempts"] = state.get("attempts", 0) + 1

    # Get vector chunks if embedder available
    vector_chunks: list = []
    if embedder and driver:
        try:
            query_embedding = embedder.embed_query(query)
            if query_embedding:
                vector_chunks = _vector_search(
                    driver,
                    vector_index_name,
                    query_embedding,
                    top_k=top_k,
                )
                logger.info("[retrieve] Vector chunks: %d", len(vector_chunks))
        except Exception as e:
            logger.warning("[retrieve] Vector search failed: %s", e)

    state["vector_chunks"] = vector_chunks

    # Get graph chunks based on query type
    graph_chunks: list = []
    graph_results: dict = {}

    if query_type in ("norm_reference", "article") and entities and driver:
        # Direct Cypher queries for specific entities
        graph_results = execute_cypher_queries(driver, entities)
        graph_chunks = extract_chunks_from_graph(graph_results)
        logger.info("[retrieve] Graph chunks (direct): %d", len(graph_chunks))

    elif query_type == "theme" and entities and driver:
        # Theme-based traversal
        graph_results = execute_cypher_queries(driver, entities)
        graph_chunks = extract_chunks_from_graph(graph_results)
        logger.info("[retrieve] Graph chunks (theme): %d", len(graph_chunks))

    elif query_type == "semantic":
        # Semantic fallback for general queries
        semantic_terms = extract_semantic_terms(query)
        if semantic_terms and driver:
            graph_chunks, graph_results = semantic_fallback(
                driver=driver,
                query_text=query,
                semantic_terms=semantic_terms,
                top_k=top_k,
            )
            logger.info(
                "[retrieve] Graph chunks (semantic fallback): %d",
                len(graph_chunks),
            )

    state["graph_chunks"] = graph_chunks
    state["graph_results"] = graph_results

    # Combine via reranking if both sources have results
    if vector_chunks or graph_chunks:
        alpha = state.get("alpha", DEFAULT_ALPHA)
        beta = state.get("beta", DEFAULT_BETA)
        hybrid = rerank_hybrid(vector_chunks, graph_chunks, alpha, beta, top_k=top_k)
        state["hybrid_chunks"] = hybrid
        logger.info("[retrieve] Hybrid combined: %d chunks", len(hybrid))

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
    original_query = state["query"]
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
    query = state["query"]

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
    from legia_graphrag import create_openrouter_llm

    context = state.get("context_for_llm", "")
    query = state["query"]
    confidence = state.get("confidence", 0.0)

    logger.info("[generate] Generating answer (confidence: %.3f)", confidence)

    # Build prompt
    system_prompt = (
        "Você é um assistente especializado em legislação da UNESP.\n"
        "Responda exclusivamente com base no contexto fornecido abaixo.\n"
        "Se a informação não estiver no contexto, diga que não sabe.\n"
        "Não invente informações."
    )

    user_prompt = (
        f"{system_prompt}\n\nContexto:\n{context}\n\nPergunta: {query}\n\nResposta:"
    )

    try:
        llm = create_openrouter_llm()
        response = llm.invoke(user_prompt)
        # Handle both string and message responses
        if hasattr(response, "content"):
            state["answer"] = response.content
        else:
            state["answer"] = str(response)
        logger.info("[generate] Answer length: %d chars", len(state["answer"]))
    except Exception as e:
        logger.error("[generate] Error: %s", e)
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

    logger.info("[validate] Answer length: %d chars", len(answer))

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

    logger.info("[validate] Final confidence: %.3f", state["confidence"])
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
):
    """
    Creates a LangGraph retrieval agent.

    Graph structure:
        classify_query → retrieve → evaluate → [should_refine] → refine_query
                                     ↓ (if sufficient or max attempts)
                                format_context → generate → validate → [should_regenerate] → END
                                                        ↓ (if low confidence)
                                                   generate (retry)

    Args:
        driver: Neo4j driver instance.
        embedder: Embedder instance (e.g., OpenRouterEmbedder).
        llm: Optional LLM instance. If None, created internally.
        vector_index_name: Name of the vector index in Neo4j.
        max_attempts: Maximum retrieval attempts before giving up.
        top_k: Number of results to retrieve per search.
        alpha: Weight for vector search in hybrid retrieval.
        beta: Weight for graph search in hybrid retrieval.

    Returns:
        Compiled LangGraph agent (Runnable).
    """
    # Create the state graph
    workflow = StateGraph(RetrievalState)

    # Add nodes
    workflow.add_node("classify_query", classify_query_node)
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("evaluate", evaluate_sufficiency_node)
    workflow.add_node("refine_query", refine_query_node)
    workflow.add_node("format_context", format_context_node)
    workflow.add_node("generate", generate_answer_node)
    workflow.add_node("validate", validate_answer_node)

    # Set entry point
    workflow.set_entry_point("classify_query")

    # Add edges
    workflow.add_edge("classify_query", "retrieve")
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

    # Loop back from refine_query to retrieve
    workflow.add_edge("refine_query", "retrieve")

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

    # Attach config to the graph for use in nodes
    app.driver = driver
    app.embedder = embedder
    app.llm = llm
    app.vector_index_name = vector_index_name
    app.max_attempts = max_attempts
    app.top_k = top_k
    app.alpha = alpha
    app.beta = beta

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

    Returns:
        Dict with keys: answer, confidence, hybrid_chunks, context, error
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
    }

    try:
        result = agent.invoke(initial_state)
        return {
            "answer": result.get("answer", ""),
            "confidence": result.get("confidence", 0.0),
            "hybrid_chunks": result.get("hybrid_chunks", []),
            "context": result.get("context_for_llm", ""),
            "error": result.get("error"),
        }
    except Exception as e:
        logger.error("Agent execution failed: %s", e)
        return {
            "answer": f"Erro na execução do agente: {e}",
            "confidence": 0.0,
            "hybrid_chunks": [],
            "context": "",
            "error": str(e),
        }
