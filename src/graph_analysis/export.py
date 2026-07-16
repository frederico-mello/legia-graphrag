"""Exportação de subgrafos Neo4j → networkx (fallback para análise topológica)."""
from __future__ import annotations

import logging
from typing import Any

from src.graph_analysis import _get_driver

logger = logging.getLogger(__name__)


# Subgrafo normativo: Normas + relacionamentos estruturais entre elas
NORM_SUBGRAPH_QUERY = """
MATCH (n:Norma)
OPTIONAL MATCH (n)-[r:REVOGA|ALTERA|SUPERSEEDS|RELATED_TO|REGULAMENTA|APLICA_A]-(m:Norma)
WHERE m IS NOT NULL
RETURN n.id_norma AS source_id,
       labels(n) AS source_labels,
       properties(n) AS source_props,
       type(r) AS rel_type,
       m.id_norma AS target_id,
       labels(m) AS target_labels,
       properties(m) AS target_props
"""


def export_norma_subgraph_to_networkx() -> Any:
    """Exporta o subgrafo normativo para networkx.MultiDiGraph.

    Cada nó carrega:
        - labels (list[str])
        - props (dict)
    Cada aresta carrega:
        - type (str)
    """
    try:
        import networkx as nx
    except ImportError as e:
        raise ImportError(
            "networkx não instalado. pip install networkx"
        ) from e

    driver = _get_driver()
    G = nx.MultiDiGraph()
    with driver.session() as session:
        for r in session.run(NORM_SUBGRAPH_QUERY):
            sid = r["source_id"]
            tid = r["target_id"]
            if sid is None or tid is None:
                continue
            if not G.has_node(sid):
                G.add_node(
                    sid,
                    labels=r["source_labels"] or ["Norma"],
                    **(r["source_props"] or {}),
                )
            if not G.has_node(tid):
                G.add_node(
                    tid,
                    labels=r["target_labels"] or ["Norma"],
                    **(r["target_props"] or {}),
                )
            G.add_edge(sid, tid, type=r["rel_type"])

    logger.info(
        "Subgrafo exportado: %d nós, %d arestas",
        G.number_of_nodes(),
        G.number_of_edges(),
    )
    return G


def export_full_graph_sample(
    limit: int = 5000,
    rel_types: list[str] | None = None,
) -> Any:
    """Exporta uma amostra do grafo (todos os labels) para inspeção rápida."""
    try:
        import networkx as nx
    except ImportError as e:
        raise ImportError("networkx não instalado.") from e

    rel_filter = ""
    if rel_types:
        rel_filter = "WHERE type(r) IN $rel_types"
    query = f"""
    MATCH (n)-[r]->(m)
    {rel_filter}
    WITH n, r, m
    LIMIT $limit
    RETURN n, r, m
    """
    driver = _get_driver()
    G = nx.MultiDiGraph()
    with driver.session() as session:
        for r in session.run(query, rel_types=rel_types or [], limit=limit):
            n = r["n"]
            m = r["m"]
            rel = r["r"]
            for node, nid in ((n, "source"), (m, "target")):
                if not G.has_node(node.element_id):
                    G.add_node(
                        node.element_id,
                        labels=list(node.labels),
                        **dict(node.items()),
                    )
            G.add_edge(
                n.element_id,
                m.element_id,
                type=rel.type,
                **dict(rel.items()),
            )
    return G


__all__ = [
    "export_norma_subgraph_to_networkx",
    "export_full_graph_sample",
]
