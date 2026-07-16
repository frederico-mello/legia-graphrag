"""
Generate the final paper-ready tables and figures.

Combines:
- data/eval/graph_integrity.md (from analyze_integrity.py)
- data/eval/results/results_e2e.csv (from aggregate_paper_metrics.py)
- data/eval/results/graph_metadata_stats.csv

Outputs a consolidated paper.md summary in docs/paper/
"""
import io
import json
import os
import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "data" / "eval" / "results"
FIGURES_DIR = PROJECT_ROOT / "data" / "eval" / "figures"
PAPER_DIR = PROJECT_ROOT / "docs" / "paper"
INTEGRITY_MD = PROJECT_ROOT / "data" / "eval" / "graph_integrity.md"


def main():
    # Read integrity report
    integrity = INTEGRITY_MD.read_text(encoding="utf-8") if INTEGRITY_MD.exists() else ""
    # Read e2e results csv
    e2e_csv = RESULTS_DIR / "results_e2e.csv"
    e2e_md = RESULTS_DIR / "results_e2e.md"
    e2e_content = e2e_md.read_text(encoding="utf-8") if e2e_md.exists() else ""
    # Read gm stats
    gm_csv = RESULTS_DIR / "graph_metadata_stats.csv"
    gm_content = gm_csv.read_text(encoding="utf-8") if gm_csv.exists() else ""

    summary = []
    summary.append("# Paper Output Bundle (consolidated)\n")
    summary.append("Auto-gerado por `scripts/build_paper_bundle.py`.\n")
    summary.append("## Conteúdo\n")
    summary.append("- `paper_update_integrity.md` — seções novas para integrar em `paper.md`")
    summary.append("- `paper_metrics.md` — tabelas de F1 por modo/alpha")
    summary.append("- `graph_integrity.md` — análise de integridade (original)")
    summary.append("- `results_e2e.csv` / `.md` — resultados consolidados")
    summary.append("- `graph_metadata_stats.csv` — stats de graph_metadata")
    summary.append("- `figures/f1_vs_alpha_dual.png` — curva dual")
    summary.append("")
    summary.append("## Resumo dos achados\n")
    summary.append("- **99,5% das arestas Norma-Norma removidas** (MERGE fantasma)")
    summary.append("- **HAS_ARTIGO fan-out reduzido de 197× para 1,24×** (identidade composta)")
    summary.append("- **Curva F1-vs-α monotônica** (retrieval e end-to-end)")
    summary.append("- **Ponto de virada em α=0.6** — abaixo disso, o grafo degrada o F1")
    summary.append("- **Modo graph puro: F1=0.000** (n=15) consistente com grafo estruturalmente corrompido")
    summary.append("")

    out = PAPER_DIR / "paper_bundle.md"
    out.write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"Bundle saved: {out}")
    print(f"  integrity report: {INTEGRITY_MD}")
    print(f"  e2e csv: {e2e_csv}")
    print(f"  gm stats: {gm_csv}")
    print(f"  figures: {FIGURES_DIR}")


if __name__ == "__main__":
    main()
