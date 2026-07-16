"""Gera data/eval/graph_analysis_report.md a partir dos outputs JSON."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--stats", default="data/eval/graph_stats.json")
    p.add_argument("--centrality", default="data/eval/centrality.json")
    p.add_argument("--communities", default="data/eval/communities.json")
    p.add_argument("--output", default="data/eval/graph_analysis_report.md")
    args = p.parse_args()

    lines: list[str] = ["# Relatório de Análise Topológica do Grafo\n"]

    # Topologia
    if Path(args.stats).exists():
        stats = json.loads(Path(args.stats).read_text(encoding="utf-8"))
        basic = stats.get("basic", stats)
        lines.append("## 1. Estatísticas Globais\n")
        lines.append(f"- **Total de nós**: {basic.get('n_nodes', '?')}")
        lines.append(f"- **Total de relacionamentos**: {basic.get('n_rels', '?')}")
        lines.append(f"- **Densidade direcionada**: {basic.get('density', 0):.2e}")
        lines.append("")
        lines.append("### Distribuição por label\n")
        lines.append("| Label | Quantidade |")
        lines.append("|---|---|")
        for label, count in sorted(basic.get("node_counts", {}).items(), key=lambda kv: -kv[1]):
            lines.append(f"| {label} | {count:,} |")
        lines.append("")
        lines.append("### Distribuição por tipo de relacionamento\n")
        lines.append("| Tipo | Quantidade |")
        lines.append("|---|---|")
        for tipo, count in sorted(basic.get("rel_counts", {}).items(), key=lambda kv: -kv[1]):
            lines.append(f"| {tipo} | {count:,} |")
        lines.append("")

        wcc = basic.get("wcc_norma", {})
        lines.append("## 2. Componentes Fracamente Conectados (subgrafo normativo)\n")
        lines.append(f"- **Nº de componentes**: {wcc.get('n_components', '?')}")
        lines.append(f"- **Nº isolados**: {wcc.get('n_isolated', '?')}")
        lines.append(f"- **Maior componente**: {wcc.get('largest_size', '?')} nós")
        lines.append("")
        if wcc.get("n_components", 0) == wcc.get("total_nodes_in_components", 0) and wcc.get("n_components", 0) > 0:
            lines.append(
                "> ⚠️ **Diagnóstico**: Todos os nós Norma estão isolados no subgrafo normativo. "
                "Isso indica ausência de relacionamentos `REVOGA`/`ALTERA`/`SUPERSEEDS`/`REGULAMENTA`/`APLICA_A` — "
                "o que é esperado no estado pré-rebuild (vide `data/eval/graph_state_pre_apply.md`).\n"
            )

        deg = stats.get("degree", {})
        if deg:
            lines.append("## 3. Distribuição de Grau (subgrafo normativo)\n")
            lines.append(f"- **Mean degree**: {deg.get('mean_degree', 0):.2f}")
            lines.append(f"- **Median degree**: {deg.get('median_degree', 0):.2f}")
            lines.append(f"- **Max degree**: {deg.get('max_degree', 0)}")
            pl = deg.get("power_law_fit", {})
            if pl.get("alpha") is not None:
                lines.append(f"- **Power-law alpha (log-log fit)**: {pl['alpha']:.2f}")
                lines.append(f"- **R² do ajuste**: {pl['r_squared']:.3f}")
                lines.append("")
                if pl.get("r_squared", 0) > 0.8:
                    lines.append(
                        f"→ O grau segue aproximadamente uma lei de potência (α≈{pl['alpha']:.2f}), "
                        "indicando estrutura scale-free (típica de redes de citação).\n"
                    )
                else:
                    lines.append(
                        "→ O ajuste log-log tem R² baixo, indicando que a distribuição não é "
                        "puramente scale-free. Verificar após rebuild.\n"
                    )
            lines.append("")

    # Centralidade
    if Path(args.centrality).exists():
        cent = json.loads(Path(args.centrality).read_text(encoding="utf-8"))
        lines.append("## 4. Centralidade (subgrafo normativo)\n")
        pr = cent.get("pagerank", [])
        if pr:
            lines.append("### Top-20 PageRank (normas-autoridade)\n")
            lines.append("| Rank | id_norma | Score |")
            lines.append("|---|---|---|")
            for i, item in enumerate(pr[:20], 1):
                lines.append(f"| {i} | `{item.get('id_norma', '?')}` | {item.get('score', 0):.4f} |")
            lines.append("")
        bc = cent.get("betweenness", [])
        if bc:
            lines.append("### Top-20 Betweenness (normas-ponte)\n")
            lines.append("| Rank | id_norma | Score |")
            lines.append("|---|---|---|")
            for i, item in enumerate(bc[:20], 1):
                lines.append(f"| {i} | `{item.get('id_norma', '?')}` | {item.get('score', 0):.4f} |")
            lines.append("")
        lines.append(f"_Backend usado_: **{cent.get('backend', '?')}**\n")

    # Comunidades
    if Path(args.communities).exists():
        com = json.loads(Path(args.communities).read_text(encoding="utf-8"))
        lines.append("## 5. Comunidades (Louvain)\n")
        lines.append(f"- **Nº de comunidades**: {com.get('n_communities', '?')}")
        lines.append(f"- **Modularidade**: {com.get('modularity', '?')}")
        lines.append(f"- **Backend**: {com.get('backend', '?')}")
        lines.append("")
        char = com.get("characterized", {})
        if char:
            lines.append("### Caracterização (top-N comunidades por tamanho)\n")
            lines.append("| Comunidade | Tamanho | Temas dominantes | Label sugerido |")
            lines.append("|---|---|---|---|")
            sorted_coms = sorted(char.items(), key=lambda kv: -kv[1].get("size", 0))[:10]
            for cid, info in sorted_coms:
                temas = ", ".join(t["tema"] for t in info.get("top_temas", [])[:3])
                label = info.get("sugested_label", "?")
                lines.append(f"| {cid} | {info.get('size', '?')} | {temas or '—'} | {label} |")
            lines.append("")

    lines.append("## 6. Discussão e Comparação com Literatura\n")
    lines.append("Esta análise é feita sobre o grafo UNESP como uma rede complexa de citações jurídicas. ")
    lines.append("Em literatura de redes legais (Cross & Spriggs 2010), redes de citação de decisões judiciais ")
    lines.append("tendem a ser **scale-free** (algumas normas centrais) e **small-world** (atalhos entre áreas). ")
    lines.append("Resultados deste relatório devem ser interpretados após o rebuild (ver ADR-005 e `graph_state_pre_apply.md`).\n")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"✅ Relatório salvo em {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
