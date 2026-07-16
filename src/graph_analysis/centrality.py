"""Centralidade: PageRank e Betweenness.

Estratégia D6: usa GDS se disponível, senão networkx (exportando o subgrafo).
"""
from __future__ import annotations

import logging
from typing import Any

from src.graph_analysis import choose_backend

logger = logging.getLogger(__name__)


def pagerank_norma_subgraph(
    top_n: int = 20,
    damping: float = 0.85,
    max_iterations: int = 1000,
    backend: str | None = None,
) -> list[dict[str, Any]]:
    """PageRank no subgrafo normativo (Normas + REVOGA, ALTERA, SUPERSEEDS, RELATED_TO, REGULAMENTA, APLICA_A).

    Retorna top-N nós com score: [{"id_norma": ..., "score": ...}, ...]
    """
    if backend is None:
        backend = choose_backend()

    if backend == "gds":
        try:
            return _pagerank_gds(top_n, damping, max_iterations)
        except Exception as e:
            logger.warning("GDS PageRank falhou (%s); usando networkx", e)

    return _pagerank_networkx(top_n, damping, max_iterations)


def _pagerank_gds(top_n: int, damping: float, max_iterations: int) -> list[dict[str, Any]]:
    from src.graph_analysis import _get_driver

    driver = _get_driver()
    with driver.session() as session:
        # Project subgraph
        session.run(
            """
            CALL gds.graph.project(
                'norma_pagerank',
                'Norma',
                {REVOGA: {orientation: 'NATURAL'},
                 ALTERA: {orientation: 'NATURAL'},
                 SUPERSEEDS: {orientation: 'NATURAL'},
                 RELATED_TO: {orientation: 'NATURAL'},
                 REGULAMENTA: {orientation: 'NATURAL'},
                 APLICA_A: {orientation: 'NATURAL'}}
            )
            """
        )
        try:
            result = session.run(
                """
                CALL gds.pageRank.stream('norma_pagerank', {
                    maxIterations: $max_iter,
                    dampingFactor: $damping
                })
                YIELD nodeId, score
                RETURN gds.util.asNode(nodeId).id_norma AS id_norma, score
                ORDER BY score DESC
                LIMIT $top_n
                """,
                max_iter=max_iterations,
                damping=damping,
                top_n=top_n,
            )
            return [{"id_norma": r["id_norma"], "score": r["score"]} for r in result]
        finally:
            try:
                session.run("CALL gds.graph.drop('norma_pagerank')")
            except Exception:
                pass


def _pagerank_networkx(
    top_n: int, damping: float, max_iterations: int
) -> list[dict[str, Any]]:
    from src.graph_analysis.export import export_norma_subgraph_to_networkx

    G = export_norma_subgraph_to_networkx()
    if G.number_of_nodes() == 0:
        return []
    try:
        import networkx as nx
    except ImportError as e:
        raise ImportError("networkx não instalado.") from e

    pr = nx.pagerank(G, alpha=damping, max_iter=max_iterations)
    top = sorted(pr.items(), key=lambda kv: -kv[1])[:top_n]
    return [{"id_norma": k, "score": v} for k, v in top]


def betweenness_norma_subgraph(
    top_n: int = 20,
    backend: str | None = None,
    k: int | None = 500,
) -> list[dict[str, Any]]:
    """Betweenness Centrality (não-direcionado) no subgrafo normativo.

    `k` limita o número de amostras para o algoritmo aproximado (apenas networkx).
    Se k=None, usa o algoritmo exato (pode ser lento em grafos grandes).
    """
    if backend is None:
        backend = choose_backend()
    if backend == "gds":
        try:
            return _betweenness_gds(top_n)
        except Exception as e:
            logger.warning("GDS Betweenness falhou (%s); usando networkx", e)
    return _betweenness_networkx(top_n, k=k)


def _betweenness_gds(top_n: int) -> list[dict[str, Any]]:
    from src.graph_analysis import _get_driver

    driver = _get_driver()
    with driver.session() as session:
        session.run(
            """
            CALL gds.graph.project(
                'norma_betweenness',
                'Norma',
                {REVOGA: {orientation: 'UNDIRECTED'},
                 ALTERA: {orientation: 'UNDIRECTED'},
                 SUPERSEEDS: {orientation: 'UNDIRECTED'},
                 RELATED_TO: {orientation: 'UNDIRECTED'},
                 REGULAMENTA: {orientation: 'UNDIRECTED'},
                 APLICA_A: {orientation: 'UNDIRECTED'}}
            )
            """
        )
        try:
            result = session.run(
                """
                CALL gds.betweenness.stream('norma_betweenness')
                YIELD nodeId, score
                RETURN gds.util.asNode(nodeId).id_norma AS id_norma, score
                ORDER BY score DESC
                LIMIT $top_n
                """,
                top_n=top_n,
            )
            return [{"id_norma": r["id_norma"], "score": r["score"]} for r in result]
        finally:
            try:
                session.run("CALL gds.graph.drop('norma_betweenness')")
            except Exception:
                pass


def _betweenness_networkx(top_n: int, k: int | None) -> list[dict[str, Any]]:
    from src.graph_analysis.export import export_norma_subgraph_to_networkx

    G = export_norma_subgraph_to_networkx()
    if G.number_of_nodes() == 0:
        return []
    try:
        import networkx as nx
    except ImportError as e:
        raise ImportError("networkx não instalado.") from e
    # converter para não-direcionado para betweenness
    G_und = G.to_undirected()
    if k is not None and k < G_und.number_of_nodes():
        bc = nx.betweenness_centrality(G_und, k=k, seed=42)
    else:
        bc = nx.betweenness_centrality(G_und)
    top = sorted(bc.items(), key=lambda kv: -kv[1])[:top_n]
    return [{"id_norma": k, "score": v} for k, v in top]


__all__ = ["pagerank_norma_subgraph", "betweenness_norma_subgraph"]
