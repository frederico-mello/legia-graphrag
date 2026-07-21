"""Visualizações da análise topológica: degree distribution, communities 2D, bridge norms."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

logger = logging.getLogger(__name__)

DEFAULT_FIGURES_DIR = "data/eval/figures"


def plot_degree_distribution(
    degree_data: dict[str, Any] | None = None,
    output_dir: str | Path = DEFAULT_FIGURES_DIR,
) -> str:
    """Gera degree_distribution.png: log-log histogram + power-law fit."""
    if degree_data is None:
        from src.graph_analysis.topology import degree_distribution_norma_subgraph
        degree_data = degree_distribution_norma_subgraph()

    hist = degree_data.get("total_degree_hist", {})
    if not hist:
        logger.warning("Sem dados de grau para plotar")
        return ""

    degrees = sorted(int(k) for k in hist)
    counts = [hist[str(d)] if isinstance(hist, dict) else 0 for d in degrees]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.loglog(degrees, counts, "o", markersize=4, alpha=0.7, label="Observado")

    pl = degree_data.get("power_law_fit", {})
    alpha = pl.get("alpha")
    r2 = pl.get("r_squared")
    if alpha is not None and r2 is not None and r2 > 0.3:
        xs_fit = np.logspace(np.log10(max(degrees[0], 1)), np.log10(degrees[-1]), 100)
        ys_fit = 10 ** (np.log10(counts[0]) - alpha * np.log10(xs_fit / max(degrees[0], 1)))
        ax.loglog(xs_fit, ys_fit, "--", label=f"Power law α={alpha:.2f}, R²={r2:.2f}")

    ax.set_xlabel("Grau total (log)")
    ax.set_ylabel("Frequência (log)")
    ax.set_title("Distribuição de Grau — Subgrafo Normativo")
    ax.legend()
    ax.grid(True, which="both", alpha=0.3)

    out = Path(output_dir) / "degree_distribution.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    logger.info("Degree distribution salva em %s", out)
    return str(out)


def plot_communities_2d(
    assignments: dict[str, int] | None = None,
    output_dir: str | Path = DEFAULT_FIGURES_DIR,
) -> str:
    """Gera communities_2d.png: layout 2D (spring) colorido por comunidade."""
    if assignments is None:
        from src.graph_analysis.communities import detect_communities_norma_subgraph
        result = detect_communities_norma_subgraph()
        assignments = result.get("assignments", {})

    if not assignments:
        logger.warning("Sem assignments de comunidade para plotar")
        return ""

    try:
        import networkx as nx
    except ImportError:
        logger.warning("networkx necessário para communities_2d")
        return ""

    from src.graph_analysis.export import export_norma_subgraph_to_networkx

    G = export_norma_subgraph_to_networkx()
    if G.number_of_nodes() == 0:
        logger.warning("Grafo vazio para communities_2d")
        return ""

    G_und = G.to_undirected()
    nodes_in_communities = [n for n in G_und.nodes() if n in assignments]
    if not nodes_in_communities:
        logger.warning("Nenhum nó com assignment de comunidade")
        return ""

    sub = G_und.subgraph(nodes_in_communities)
    logger.info("Layout spring para %d nós...", sub.number_of_nodes())
    pos = nx.spring_layout(sub, seed=42, k=0.3, iterations=50)

    communities = sorted(set(assignments[n] for n in sub.nodes()))
    cmap = plt.colormaps["tab20"]
    colors = {c: cmap(i % 20) for i, c in enumerate(communities)}

    fig, ax = plt.subplots(figsize=(12, 10))
    for cid in communities:
        nodes_c = [n for n in sub.nodes() if assignments.get(n) == cid]
        nx.draw_networkx_nodes(
            sub, pos, nodelist=nodes_c,
            node_size=15, node_color=[colors[cid]],
            label=f"Com. {cid} ({len(nodes_c)})", ax=ax,
        )
    nx.draw_networkx_edges(sub, pos, alpha=0.05, ax=ax)
    ax.legend(fontsize=7, loc="upper right", markerscale=2)
    ax.set_title("Comunidades Detectadas (Louvain) — Subgrafo Normativo")
    ax.axis("off")

    out = Path(output_dir) / "communities_2d.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    logger.info("Communities 2D salva em %s", out)
    return str(out)


def plot_bridge_norms(
    assignments: dict[str, int] | None = None,
    output_dir: str | Path = DEFAULT_FIGURES_DIR,
) -> str:
    """Gera bridge_norms.png: destaca normas-ponte (alto betweenness + cross-community)."""
    if assignments is None:
        from src.graph_analysis.communities import detect_communities_norma_subgraph
        result = detect_communities_norma_subgraph()
        assignments = result.get("assignments", {})

    try:
        import networkx as nx
    except ImportError:
        logger.warning("networkx necessário para bridge_norms")
        return ""

    from src.graph_analysis.export import export_norma_subgraph_to_networkx

    G = export_norma_subgraph_to_networkx()
    if G.number_of_nodes() == 0:
        logger.warning("Grafo vazio para bridge_norms")
        return ""

    G_und = G.to_undirected()
    nodes_in_communities = [n for n in G_und.nodes() if n in assignments]
    if not nodes_in_communities:
        logger.warning("Nenhum nó com assignment para bridge_norms")
        return ""

    sub = G_und.subgraph(nodes_in_communities)
    logger.info("Betweenness para bridge norms (%d nós)...", sub.number_of_nodes())
    bc = nx.betweenness_centrality(sub, k=min(500, sub.number_of_nodes()), seed=42)

    bridge_scores: list[tuple[str, float, int]] = []
    for n, score in bc.items():
        cid = assignments.get(n, -1)
        neighbors = set(sub.neighbors(n))
        other_communities = {assignments.get(nei, -1) for nei in neighbors if nei in assignments}
        other_communities.discard(cid)
        cross = len(other_communities)
        bridge_scores.append((n, score, cross))

    bridge_scores.sort(key=lambda x: (-x[1], -x[2]))
    top_bridges = bridge_scores[:10]

    pos = nx.spring_layout(sub, seed=42, k=0.3, iterations=50)

    fig, ax = plt.subplots(figsize=(12, 10))
    nx.draw_networkx_edges(sub, pos, alpha=0.03, ax=ax)
    nx.draw_networkx_nodes(
        sub, pos, node_size=10,
        node_color="lightgray", alpha=0.4, ax=ax,
    )

    bridge_nodes = [n for n, _, _ in top_bridges]
    bridge_sizes = [200 + int(500 * bc.get(n, 0) / max(bc.values())) for n in bridge_nodes]
    nx.draw_networkx_nodes(
        sub, pos, nodelist=bridge_nodes,
        node_size=bridge_sizes, node_color="red",
        alpha=0.8, ax=ax,
    )

    labels = {n: n for n in bridge_nodes}
    nx.draw_networkx_labels(sub, pos, labels=labels, font_size=7, ax=ax)

    ax.set_title("Normas-Ponte (Top-10 Betweenness + Cross-Community)")
    ax.axis("off")

    out = Path(output_dir) / "bridge_norms.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    logger.info("Bridge norms salva em %s", out)
    return str(out)


__all__ = [
    "plot_degree_distribution",
    "plot_communities_2d",
    "plot_bridge_norms",
]
