"""Topologia do grafo: contagens, densidade, componentes, distribuição de grau."""
from __future__ import annotations

import json
import logging
import math
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from src.graph_analysis import _get_driver

logger = logging.getLogger(__name__)

DEFAULT_OUTPUT = "data/eval/graph_stats.json"


NODE_COUNT_QUERY = """
MATCH (n)
RETURN labels(n) AS labels, count(n) AS count
ORDER BY count DESC
"""

REL_COUNT_QUERY = """
MATCH ()-[r]->()
RETURN type(r) AS type, count(r) AS count
ORDER BY count DESC
"""

DENSITY_QUERY = """
MATCH (n)
WITH count(n) AS n_nodes
MATCH ()-[r]->()
WITH n_nodes, count(r) AS n_rels
RETURN n_nodes,
       n_rels,
       CASE WHEN n_nodes > 1
            THEN toFloat(n_rels) / toFloat(n_nodes * (n_nodes - 1))
            ELSE 0.0 END AS density_directed
"""

WCC_QUERY = """
MATCH (n)
WITH collect(DISTINCT labels(n)[0]) AS labels_all
UNWIND labels_all AS label
MATCH (node:`%s`)
WITH label, node
CALL {
    WITH node
    MATCH (node)--(other)
    WHERE other:`%s` OR TRUE
    WITH node, collect(DISTINCT other) AS component
    RETURN node, size([x IN component WHERE x <> node]) + 1 AS comp_size
}
RETURN label, count(DISTINCT node) AS n_nodes,
       sum(comp_size) AS sum_sizes,
       collect(DISTINCT comp_size) AS sizes
"""


def collect_basic_stats(
    output_path: str | Path = DEFAULT_OUTPUT,
    node_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Coleta e persiste estatísticas topológicas básicas do grafo inteiro."""
    driver = _get_driver()
    stats: dict[str, Any] = {"node_counts": {}, "rel_counts": {}, "density": 0.0}

    with driver.session() as session:
        # Nós
        for r in session.run(NODE_COUNT_QUERY):
            labels = r["labels"] or ["?"]
            stats["node_counts"][labels[0]] = r["count"]
        # Relacionamentos
        for r in session.run(REL_COUNT_QUERY):
            stats["rel_counts"][r["type"]] = r["count"]
        # Densidade
        r = session.run(DENSITY_QUERY).single()
        if r:
            stats["density"] = r["density_directed"]
            stats["n_nodes"] = r["n_nodes"]
            stats["n_rels"] = r["n_rels"]

    # WCC
    wcc = weakly_connected_components_norma_subgraph()
    stats["wcc_norma"] = wcc

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Topologia básica salva em %s", out)
    return stats


def weakly_connected_components_norma_subgraph() -> dict[str, Any]:
    """Componentes fracamente conectados no subgrafo de Normas (REVOGA, ALTERA, SUPERSEEDS, RELATED_TO, REGULAMENTA, APLICA_A)."""
    driver = _get_driver()
    query = """
    MATCH (n:Norma)
    OPTIONAL MATCH (n)-[r:REVOGA|ALTERA|SUPERSEEDS|RELATED_TO|REGULAMENTA|APLICA_A]-(m:Norma)
    WITH n, collect(DISTINCT m) AS neighbors
    RETURN n.id_norma AS id_norma,
           [x IN neighbors WHERE x IS NOT NULL | x.id_norma] AS adj
    """
    with driver.session() as session:
        nodes: dict[str, set[str]] = {}
        for r in session.run(query):
            nodes[r["id_norma"]] = set(r["adj"])

    # Union-find para WCC (trata grafo como não-direcionado)
    parent: dict[str, str] = {n: n for n in nodes}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for a, neighbors in nodes.items():
        for b in neighbors:
            if b in parent:
                union(a, b)

    components: dict[str, list[str]] = {}
    for n in nodes:
        r = find(n)
        components.setdefault(r, []).append(n)

    sizes = sorted([len(c) for c in components.values()], reverse=True)
    return {
        "n_components": len(components),
        "n_isolated": sum(1 for s in sizes if s == 1),
        "largest_size": sizes[0] if sizes else 0,
        "size_distribution": dict(Counter(sizes)),
        "total_nodes_in_components": sum(sizes),
    }


def degree_distribution_norma_subgraph() -> dict[str, Any]:
    """Histograma de grau (in/out/total) para o subgrafo de Normas.

    Retorna:
        {
            "in_degree":  {degree: count},
            "out_degree": {degree: count},
            "total_degree":{degree: count},
            "mean_degree": float,
            "power_law_alpha": float | None,
            "power_law_r2": float | None,
        }
    """
    driver = _get_driver()
    query = """
    MATCH (n:Norma)
    OPTIONAL MATCH (n)-[r:REVOGA|ALTERA|SUPERSEEDS|RELATED_TO|REGULAMENTA|APLICA_A]-()
    WITH n,
         count(CASE WHEN startNode(r) = n THEN 1 END) AS out_d,
         count(CASE WHEN endNode(r) = n THEN 1 END) AS in_d
    RETURN n.id_norma AS id, in_d, out_d
    """
    in_deg: list[int] = []
    out_deg: list[int] = []
    total_deg: list[int] = []
    with driver.session() as session:
        for r in session.run(query):
            in_deg.append(r["in_d"])
            out_deg.append(r["out_d"])
            total_deg.append(r["in_d"] + r["out_d"])

    return {
        "in_degree_hist": dict(Counter(in_deg)),
        "out_degree_hist": dict(Counter(out_deg)),
        "total_degree_hist": dict(Counter(total_deg)),
        "mean_degree": float(np.mean(total_deg)) if total_deg else 0.0,
        "median_degree": float(np.median(total_deg)) if total_deg else 0.0,
        "max_degree": int(np.max(total_deg)) if total_deg else 0,
        "n_nodes": len(total_deg),
        "power_law_fit": _fit_power_law(total_deg),
    }


def _fit_power_law(degrees: list[int]) -> dict[str, Any]:
    """Ajusta lei de potência via regressão log-log (polyfit grau ≥ 1)."""
    arr = [d for d in degrees if d > 0]
    if len(arr) < 5:
        return {"alpha": None, "r_squared": None, "n": len(arr)}
    hist: dict[int, int] = Counter(arr)
    xs = np.array(sorted(hist.keys()), dtype=float)
    ys = np.array([hist[int(x)] for x in xs], dtype=float)
    if len(xs) < 2:
        return {"alpha": None, "r_squared": None, "n": len(arr)}
    logx = np.log10(xs)
    logy = np.log10(ys)
    if np.std(logx) == 0:
        return {"alpha": None, "r_squared": None, "n": len(arr)}
    # y = a*x + b
    a, b = np.polyfit(logx, logy, 1)
    predicted = a * logx + b
    ss_res = float(np.sum((logy - predicted) ** 2))
    ss_tot = float(np.sum((logy - np.mean(logy)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else None
    return {
        "alpha": float(-a),  # expoente da power law é -a
        "r_squared": r2,
        "n": len(arr),
    }


__all__ = [
    "collect_basic_stats",
    "degree_distribution_norma_subgraph",
    "weakly_connected_components_norma_subgraph",
]
