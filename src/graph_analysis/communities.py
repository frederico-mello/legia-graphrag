"""Detecção de comunidades (Louvain) com caracterização semântica."""
from __future__ import annotations

import logging
from collections import Counter
from typing import Any

from src.graph_analysis import choose_backend

logger = logging.getLogger(__name__)


def detect_communities_norma_subgraph(
    backend: str | None = None,
) -> dict[str, Any]:
    """Detecta comunidades no subgrafo normativo (Louvain).

    Returns:
        {
            "n_communities": int,
            "modularity": float,
            "sizes": {community_id: size},
            "assignments": {id_norma: community_id},
            "backend": "gds" | "networkx",
        }
    """
    if backend is None:
        backend = choose_backend()
    if backend == "gds":
        try:
            return _louvain_gds()
        except Exception as e:
            logger.warning("GDS Louvain falhou (%s); usando networkx", e)
    return _louvain_networkx()


def _louvain_gds() -> dict[str, Any]:
    from src.graph_analysis import _get_driver

    driver = _get_driver()
    with driver.session() as session:
        session.run(
            """
            CALL gds.graph.project(
                'norma_louvain',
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
                CALL gds.louvain.stream('norma_louvain')
                YIELD nodeId, communityId
                RETURN gds.util.asNode(nodeId).id_norma AS id_norma, communityId
                """
            )
            assignments = {r["id_norma"]: r["communityId"] for r in result}
            sizes = dict(Counter(assignments.values()))
            # modularity
            mod = session.run(
                "CALL gds.louvain.stats('norma_louvain') YIELD modularity "
                "RETURN modularity"
            ).single()
            return {
                "n_communities": len(sizes),
                "modularity": mod["modularity"] if mod else None,
                "sizes": sizes,
                "assignments": assignments,
                "backend": "gds",
            }
        finally:
            try:
                session.run("CALL gds.graph.drop('norma_louvain')")
            except Exception:
                pass


def _louvain_networkx() -> dict[str, Any]:
    try:
        import networkx as nx
        from networkx.algorithms.community import louvain_communities
    except ImportError as e:
        raise ImportError("networkx >= 2.7 necessário para louvain_communities.") from e

    from src.graph_analysis.export import export_norma_subgraph_to_networkx

    G = export_norma_subgraph_to_networkx()
    if G.number_of_nodes() == 0:
        return {
            "n_communities": 0,
            "modularity": None,
            "sizes": {},
            "assignments": {},
            "backend": "networkx",
        }
    G_und = G.to_undirected()
    communities = louvain_communities(G_und, seed=42)
    assignments: dict[str, int] = {}
    sizes: dict[int, int] = {}
    for cid, com in enumerate(communities):
        sizes[cid] = len(com)
        for n in com:
            assignments[n] = cid
    modularity = nx.algorithms.community.modularity(G_und, communities)
    return {
        "n_communities": len(communities),
        "modularity": float(modularity),
        "sizes": sizes,
        "assignments": assignments,
        "backend": "networkx",
    }


def characterize_communities_semantically(
    assignments: dict[str, int],
    top_temas: int = 5,
    top_keywords: int = 5,
) -> dict[int, dict[str, Any]]:
    """Para cada comunidade, retorna top-N Temas conectados + top-N keywords."""
    if not assignments:
        return {}
    from src.graph_analysis import _get_driver

    # Aggregate: pegar todas as normas por comunidade
    by_community: dict[int, list[str]] = {}
    for nid, cid in assignments.items():
        by_community.setdefault(cid, []).append(nid)

    driver = _get_driver()
    characterized: dict[int, dict[str, Any]] = {}
    with driver.session() as session:
        for cid, normas in by_community.items():
            # Top Temas (via REGULAMENTA)
            tema_rows = session.run(
                """
                MATCH (n:Norma)-[:REGULAMENTA]->(t:Tema)
                WHERE n.id_norma IN $normas
                RETURN t.nome AS tema, count(*) AS freq
                ORDER BY freq DESC
                LIMIT $top_n
                """,
                normas=normas,
                top_n=top_temas,
            )
            temas = [{"tema": r["tema"], "freq": r["freq"]} for r in tema_rows]

            # Top keywords (via Chunk -> Keyword)
            kw_rows = session.run(
                """
                MATCH (n:Norma)<-[:BELONGS_TO]-(c:Chunk)-[:MENTIONS]->(k:Keyword)
                WHERE n.id_norma IN $normas
                RETURN k.termo AS keyword, count(*) AS freq
                ORDER BY freq DESC
                LIMIT $top_n
                """,
                normas=normas,
                top_n=top_keywords,
            )
            keywords = [{"keyword": r["keyword"], "freq": r["freq"]} for r in kw_rows]

            characterized[cid] = {
                "size": len(normas),
                "top_temas": temas,
                "top_keywords": keywords,
                "sugested_label": temas[0]["tema"] if temas else f"comunidade-{cid}",
            }
    return characterized


__all__ = [
    "characterize_communities_semantically",
    "detect_communities_norma_subgraph",
]
