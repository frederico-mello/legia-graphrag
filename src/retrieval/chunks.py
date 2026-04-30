"""
Extracao de chunks de texto a partir de resultados do grafo Neo4j.
"""

from typing import List, Dict, Any

from src.constants import RELATION_WEIGHTS


def extract_chunks_from_graph(graph_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extrai chunks de texto dos resultados do grafo.

    Args:
        graph_results: Resultados das queries Cypher

    Returns:
        Lista de dicts com chunk_id, texto, e score do grafo
    """
    chunks = []

    # Processa conexoes de artigos
    for item in graph_results.get("article_connections", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("HAS_ARTIGO", 1.0),
                        "source": "graph",
                        "metadata": props
                    })

    # Processa normas por tema
    for item in graph_results.get("theme_norms", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("REGULAMENTA", 0.8),
                        "source": "graph",
                        "metadata": props
                    })

    # Processa normas relacionadas
    for item in graph_results.get("related_norms", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("ALTERA", 0.6),
                        "source": "graph",
                        "metadata": props
                    })

    # Processa orgaos aplicadores
    for item in graph_results.get("applying_organs", []):
        for key, value in item.items():
            if hasattr(value, 'keys'):
                props = dict(value)
                if 'id_norma' in props:
                    chunks.append({
                        "id": props.get("id_norma", str(hash(str(props)))),
                        "texto": props.get("full_text", props.get("text", "")),
                        "graph_score": RELATION_WEIGHTS.get("APLICA_A", 0.7),
                        "source": "graph",
                        "metadata": props
                    })

    return chunks
