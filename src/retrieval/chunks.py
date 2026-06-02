"""
Extracao de chunks de texto a partir de resultados do grafo Neo4j.
"""

from typing import Any, Dict, List

from src.constants import RELATION_WEIGHTS


def _extract_chunks_from_items(
    items: List[Dict[str, Any]], weight_key: str, default_weight: float
) -> List[Dict[str, Any]]:
    """Extrai chunks de uma lista de itens com peso baseado na relacao."""
    chunks = []
    weight = RELATION_WEIGHTS.get(weight_key, default_weight)
    for item in items:
        for value in item.values():
            if not hasattr(value, "keys"):
                continue
            props = dict(value)
            if "id_norma" not in props:
                continue
            chunks.append(
                {
                    "id": props.get("id_norma", str(hash(str(props)))),
                    "texto": props.get("full_text", props.get("text", "")),
                    "graph_score": weight,
                    "source": "graph",
                    "metadata": props,
                }
            )
    return chunks


# Mapping: result_key -> (weight_key, default_weight)
_CHUNK_EXTRACTION_MAP = {
    "article_connections": ("HAS_ARTIGO", 1.0),
    "article_in_norma": ("HAS_ARTIGO", 1.0),
    "theme_norms": ("REGULAMENTA", 0.8),
    "related_norms": ("ALTERA", 0.6),
    "applying_organs": ("APLICA_A", 0.7),
    "orgao_by_sigla": ("APLICA_A", 0.7),
    "expanded_graph": ("APLICA_A", 0.7),
}


def extract_chunks_from_graph(graph_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extrai chunks de texto dos resultados do grafo.

    Args:
        graph_results: Resultados das queries Cypher

    Returns:
        Lista de dicts com chunk_id, texto, e score do grafo
    """
    chunks = []
    for result_key, (weight_key, default_weight) in _CHUNK_EXTRACTION_MAP.items():
        items = graph_results.get(result_key, [])
        if items:
            chunks.extend(_extract_chunks_from_items(items, weight_key, default_weight))
    return chunks
