"""CLI: roda análise topológica do grafo Neo4j (com fallback networkx)."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# Adiciona a raiz do projeto ao sys.path para permitir `from src...`
# quando o script e chamado diretamente.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


def cmd_topology(args) -> int:
    from src.graph_analysis.topology import (
        collect_basic_stats,
        degree_distribution_norma_subgraph,
    )
    from src.graph_analysis import choose_backend

    print(f"🔧 Backend selecionado: {choose_backend()}")
    stats = collect_basic_stats(output_path=args.output)
    degree = degree_distribution_norma_subgraph()
    combined = {"basic": stats, "degree": degree, "backend": choose_backend()}

    out = Path(args.output)
    out.write_text(json.dumps(combined, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✅ Estatísticas salvas em {out}")
    return 0


def cmd_centrality(args) -> int:
    from src.graph_analysis.centrality import (
        betweenness_norma_subgraph,
        pagerank_norma_subgraph,
    )
    from src.graph_analysis import choose_backend

    backend = choose_backend()
    print(f"🔧 Backend selecionado: {backend}")
    pr = pagerank_norma_subgraph(top_n=args.top_n, backend=backend)
    bc = betweenness_norma_subgraph(top_n=args.top_n, backend=backend)

    out = Path(args.output)
    out.write_text(
        json.dumps({"pagerank": pr, "betweenness": bc, "backend": backend}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✅ Centralidade salva em {out}")
    return 0


def cmd_communities(args) -> int:
    from src.graph_analysis.communities import (
        characterize_communities_semantically,
        detect_communities_norma_subgraph,
    )
    from src.graph_analysis import choose_backend

    backend = choose_backend()
    print(f"🔧 Backend selecionado: {backend}")
    result = detect_communities_norma_subgraph(backend=backend)
    char = characterize_communities_semantically(result["assignments"])

    out = {
        "n_communities": result["n_communities"],
        "modularity": result["modularity"],
        "sizes": result["sizes"],
        "characterized": char,
        "backend": result["backend"],
    }
    p = Path(args.output)
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"✅ {result['n_communities']} comunidades detectadas "
        f"(modularidade={result['modularity']:.3f}) → {p}"
    )
    return 0


def cmd_figures(args) -> int:
    from src.graph_analysis.visualize import (
        plot_bridge_norms,
        plot_communities_2d,
        plot_degree_distribution,
    )
    from src.graph_analysis.communities import detect_communities_norma_subgraph
    from src.graph_analysis.topology import degree_distribution_norma_subgraph

    print("🔧 Gerando visualizações topológicas...")
    degree_data = degree_distribution_norma_subgraph()
    p1 = plot_degree_distribution(degree_data, output_dir=args.figures_dir)
    print(f"  ✅ {p1}")

    comm = detect_communities_norma_subgraph()
    p2 = plot_communities_2d(comm["assignments"], output_dir=args.figures_dir)
    print(f"  ✅ {p2}")

    p3 = plot_bridge_norms(comm["assignments"], output_dir=args.figures_dir)
    print(f"  ✅ {p3}")
    return 0


def cmd_full(args) -> int:
    rc = 0
    rc |= cmd_topology(args)
    rc |= cmd_centrality(args)
    rc |= cmd_communities(args)
    if args.figures:
        rc |= cmd_figures(args)
    return rc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="analyze_graph",
        description="Análise topológica do grafo Neo4j (com fallback networkx).",
    )
    p.add_argument("--output", default="data/eval/graph_stats.json")
    p.add_argument("--top-n", type=int, default=20)
    p.add_argument("--figures", action="store_true", help="Gerar figuras (degree_distribution, communities_2d, bridge_norms)")
    p.add_argument("--figures-dir", default="data/eval/figures")
    sub = p.add_subparsers(dest="command")
    sub.add_parser("topology").set_defaults(func=cmd_topology)
    sub.add_parser("centrality").set_defaults(func=cmd_centrality)
    sub.add_parser("communities").set_defaults(func=cmd_communities)
    sub.add_parser("figures").set_defaults(func=cmd_figures)
    sub.add_parser("full").set_defaults(func=cmd_full)
    p.set_defaults(func=cmd_full)
    return p


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
