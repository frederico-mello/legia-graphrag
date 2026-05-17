"""
Reranking hibrido: normalizacao, score de grafo e combinacao ponderada.
"""

from typing import Dict, List

from src.constants import RELATION_WEIGHTS

from .constants import DEFAULT_ALPHA, DEFAULT_BETA, DEFAULT_TOP_K


def normalize_min_max(scores: Dict[str, float]) -> Dict[str, float]:
    """
    Normaliza scores usando Min-Max scaling para [0, 1].

    Args:
        scores: Dict de {id: score}

    Returns:
        Dict de {id: normalized_score}
    """
    if not scores:
        return {}

    values = list(scores.values())
    min_val, max_val = min(values), max(values)
    range_val = max_val - min_val if max_val != min_val else 1.0

    normalized = {}
    for key, score in scores.items():
        normalized[key] = (score - min_val) / range_val

    return normalized


def calculate_graph_score(node_id: str, graph_chunks: List[Dict]) -> float:
    """
    Calcula score combinado para um no baseado em todas as suas aparicoes no grafo.

    Args:
        node_id: ID do no
        graph_chunks: Lista de chunks do grafo

    Returns:
        Score normalizado [0, 1]
    """
    if not graph_chunks:
        return 0.0

    # Soma dos scores das relacoes
    total_score = sum(
        chunk.get("graph_score", 0.0)
        for chunk in graph_chunks
        if chunk.get("id") == node_id
    )

    # Normaliza pelo numero maximo de relacoes possiveis
    max_possible = sum(RELATION_WEIGHTS.values())
    return min(total_score / max_possible, 1.0) if max_possible > 0 else 0.0


def rerank_hybrid(
    vector_chunks: List[Dict],
    graph_chunks: List[Dict],
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    top_k: int = DEFAULT_TOP_K,
) -> List[Dict]:
    """
    Combina e reranking resultados vetoriais e do grafo.

    Args:
        vector_chunks: Lista de dicts com 'id', 'score', 'texto'
        graph_chunks: Lista de dicts com 'id', 'graph_score', 'texto'
        alpha: Peso vetorial (padrao: 0.6)
        beta: Peso grafo (padrao: 0.4)
        top_k: Numero final de resultados

    Returns:
        Lista de dicts ordenados por score hibrido
    """
    # Constroi dicts de scores
    vector_scores = {
        chunk["id"]: chunk["score"] for chunk in vector_chunks if "score" in chunk
    }
    graph_scores = {}

    for chunk in graph_chunks:
        chunk_id = chunk.get("id", "")
        if chunk_id:
            if chunk_id not in graph_scores:
                graph_scores[chunk_id] = []
            graph_scores[chunk_id].append(chunk.get("graph_score", 0.0))

    # Calcula score medio do grafo por chunk
    graph_avg_scores = {}
    for chunk_id, scores in graph_scores.items():
        graph_avg_scores[chunk_id] = sum(scores) / len(scores)

    # Normaliza ambos os sets de scores
    v_normalized = normalize_min_max(vector_scores)
    g_normalized = normalize_min_max(graph_avg_scores)

    # Combina e deduplica
    combined = {}

    # Processa resultados vetoriais
    for chunk in vector_chunks:
        chunk_id = chunk["id"]
        combined[chunk_id] = {
            "item": chunk,
            "vector_score": v_normalized.get(chunk_id, 0.0),
            "graph_score": g_normalized.get(chunk_id, 0.0),
            "source": "vector",
        }

    # Processa resultados do grafo
    for chunk in graph_chunks:
        chunk_id = chunk.get("id", "")
        if chunk_id in combined:
            combined[chunk_id]["graph_score"] = max(
                combined[chunk_id]["graph_score"], g_normalized.get(chunk_id, 0.0)
            )
            combined[chunk_id]["source"] = "both"
        else:
            combined[chunk_id] = {
                "item": chunk,
                "vector_score": v_normalized.get(chunk_id, 0.0),
                "graph_score": g_normalized.get(chunk_id, 0.0),
                "source": "graph",
            }

    # Calcula score hibrido
    for chunk_id, data in combined.items():
        data["hybrid_score"] = alpha * data["vector_score"] + beta * data["graph_score"]

    # Ordena e retorna top_k
    sorted_items = sorted(
        combined.values(), key=lambda x: x["hybrid_score"], reverse=True
    )

    # Retorna os itens com scores completos
    result = []
    for item in sorted_items[:top_k]:
        item_data = item["item"].copy()
        item_data["hybrid_score"] = round(item["hybrid_score"], 4)
        item_data["vector_score"] = round(item["vector_score"], 4)
        item_data["graph_score"] = round(item["graph_score"], 4)
        item_data["source"] = item["source"]
        result.append(item_data)

    return result
