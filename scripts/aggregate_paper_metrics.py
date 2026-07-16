"""
Aggregate evaluation results for paper-ready tables and figures.

Generates:
- data/eval/results/results_e2e.csv  (Consolidated e2e runs)
- data/eval/results/results_e2e.md   (Markdown table)
- data/eval/figures/f1_vs_alpha_dual.png  (Curva 1 + Curva 2)
- data/eval/figures/latency_comparison.png
- data/eval/figures/graph_metadata_dist.png
- data/eval/results/graph_metadata_correlation.csv (graph_metadata vs F1)
"""
import io
import json
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "data" / "eval" / "results"
FIGURES_DIR = PROJECT_ROOT / "data" / "eval" / "figures"
FIGURES_DIR.mkdir(parents=True, exist_ok=True)


def load_runs():
    """Load all evaluation runs from cache."""
    runs = []
    for f in sorted(RESULTS_DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        runs.append(d)
    return runs


def aggregate_f1_by_mode_alpha(runs):
    """Group by (mode, alpha) and compute mean F1/std/latencies."""
    by_key = defaultdict(list)
    for r in runs:
        cfg = r.get("config", {})
        out = r.get("output", {})
        if out.get("error"):
            continue
        m = cfg.get("mode", "?")
        a = cfg.get("alpha")
        if a is None:
            continue
        f1 = out.get("metrics_from_union", {}).get("f1", 0) or 0
        prec = out.get("metrics_from_union", {}).get("precision", 0) or 0
        rec = out.get("metrics_from_union", {}).get("recall", 0) or 0
        lat = out.get("latency_total_s", 0) or 0
        lat_ret = out.get("latency_retrieval_s", 0) or 0
        n_gt = len(out.get("ground_truth_citations", []) or [])
        by_key[(m, a)].append({
            "f1": f1, "precision": prec, "recall": rec,
            "latency_total": lat, "latency_retrieval": lat_ret,
            "n_gt": n_gt,
        })
    out = []
    for (mode, alpha), runs_list in by_key.items():
        f1s = [r["f1"] for r in runs_list]
        lats = sorted([r["latency_total"] for r in runs_list])
        n = len(runs_list)
        out.append({
            "mode": mode,
            "alpha": round(alpha, 4),
            "n": n,
            "f1_mean": statistics.mean(f1s) if f1s else 0,
            "f1_std": statistics.stdev(f1s) if len(f1s) > 1 else 0,
            "precision_mean": statistics.mean([r["precision"] for r in runs_list]) if runs_list else 0,
            "recall_mean": statistics.mean([r["recall"] for r in runs_list]) if runs_list else 0,
            "latency_p50": lats[n // 2] if lats else 0,
            "latency_p95": lats[int(n * 0.95)] if lats else 0,
        })
    return sorted(out, key=lambda x: (x["mode"], x["alpha"]))


def aggregate_graph_metadata(runs):
    """For e2e runs, count graph_metadata coverage and stats."""
    e2e_runs = [
        r for r in runs
        if r.get("config", {}).get("mode") == "ablation"
        and not r.get("output", {}).get("error")
    ]
    total = len(e2e_runs)
    if total == 0:
        return {
            "total_e2e_runs": 0,
            "with_graph_metadata": 0,
            "coverage_pct": 0,
            "avg_entities": 0,
            "tools_executed_dist": {},
            "avg_chunks_returned": 0,
        }
    with_meta = 0
    entity_counts = []
    chunks_counts = []
    tools_dist = defaultdict(int)
    for r in e2e_runs:
        gm = r.get("output", {}).get("graph_metadata") or {}
        if gm:
            with_meta += 1
        ents = gm.get("entities_detected", []) or []
        entity_counts.append(len(ents))
        chunks_counts.append(gm.get("chunks_returned", 0) or 0)
        for t in (gm.get("tools_executed", []) or []):
            tools_dist[t] += 1
    return {
        "total_e2e_runs": total,
        "with_graph_metadata": with_meta,
        "coverage_pct": 100 * with_meta / total if total else 0,
        "avg_entities": statistics.mean(entity_counts) if entity_counts else 0,
        "tools_executed_dist": dict(tools_dist),
        "avg_chunks_returned": statistics.mean(chunks_counts) if chunks_counts else 0,
    }


def write_csv(rows, path):
    if not rows:
        return
    keys = list(rows[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        import csv
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for row in rows:
            w.writerow(row)


def write_markdown_table(rows, path, title=""):
    if not rows:
        return
    lines = []
    if title:
        lines.append(f"# {title}\n")
    keys = list(rows[0].keys())
    lines.append("| " + " | ".join(keys) + " |")
    lines.append("|" + "|".join(["---"] * len(keys)) + "|")
    for row in rows:
        vals = []
        for k in keys:
            v = row[k]
            if isinstance(v, float):
                vals.append(f"{v:.3f}")
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_dual_curves(agg, path):
    """Plot F1 vs alpha for retrieval_only and end-to-end (ablation)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed, skipping plot")
        return

    by_mode = defaultdict(list)
    for r in agg:
        by_mode[r["mode"]].append(r)

    fig, ax = plt.subplots(figsize=(10, 6))
    colors = {"retrieval_only": "tab:blue", "ablation": "tab:red", "vector": "tab:green",
              "hybrid": "tab:orange", "graph": "tab:purple"}
    labels = {
        "retrieval_only": "Curva 1: F1-retrieval (sem LLM)",
        "ablation": "Curva 2: F1-answer (com LLM)",
        "vector": "vector",
        "hybrid": "hybrid",
        "graph": "graph",
    }
    for mode, rows in by_mode.items():
        rows = sorted(rows, key=lambda r: r["alpha"])
        xs = [r["alpha"] for r in rows]
        ys = [r["f1_mean"] for r in rows]
        errs = [r["f1_std"] for r in rows]
        ax.errorbar(xs, ys, yerr=errs, label=labels.get(mode, mode),
                    color=colors.get(mode, "tab:gray"),
                    marker="o", capsize=4)

    ax.set_xlabel("alpha (peso vetorial)")
    ax.set_ylabel("F1 (mean ± std)")
    ax.set_title("Curva F1 vs alpha: retrieval-only vs end-to-end (com LLM)")
    ax.legend(loc="best")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    print(f"Plot saved: {path}")
    plt.close(fig)


def write_paper_metrics(agg, gm_stats, paper_dir):
    paper_dir = Path(paper_dir)
    paper_dir.mkdir(parents=True, exist_ok=True)
    md = []
    md.append("# Métricas para o Paper\n")
    md.append("## Tabela Primária (F1 por modo e alpha)\n")
    md.append("| mode | alpha | n | F1_mean | F1_std | precision | recall | lat_p50 | lat_p95 |")
    md.append("|---|---|---|---|---|---|---|---|---|")
    for r in agg:
        md.append(
            f"| {r['mode']} | {r['alpha']} | {r['n']} | {r['f1_mean']:.3f} | {r['f1_std']:.3f} | "
            f"{r['precision_mean']:.3f} | {r['recall_mean']:.3f} | {r['latency_p50']:.2f} | {r['latency_p95']:.2f} |"
        )
    md.append("")
    md.append("## Graph Metadata Coverage\n")
    md.append(f"- Total e2e runs: {gm_stats['total_e2e_runs']}")
    md.append(f"- Runs com graph_metadata populado: {gm_stats['with_graph_metadata']} ({gm_stats['coverage_pct']:.1f}%)")
    md.append(f"- Média de entidades detectadas: {gm_stats['avg_entities']:.2f}")
    md.append(f"- Média de chunks retornados pelo grafo: {gm_stats['avg_chunks_returned']:.2f}")
    md.append("")
    if gm_stats["tools_executed_dist"]:
        md.append("### Tools executadas pelo cypher agent:\n")
        md.append("| Tool | # runs |")
        md.append("|---|---|")
        for tool, count in sorted(gm_stats["tools_executed_dist"].items(), key=lambda x: -x[1]):
            md.append(f"| {tool} | {count} |")
    (paper_dir / "paper_metrics.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Paper metrics saved: {paper_dir / 'paper_metrics.md'}")


def main():
    print("Loading runs...")
    runs = load_runs()
    print(f"Total runs: {len(runs)}")

    agg = aggregate_f1_by_mode_alpha(runs)
    print(f"Distinct (mode, alpha) groups: {len(agg)}")
    for r in agg:
        print(f"  {r['mode']:<16} alpha={r['alpha']:.2f}  n={r['n']:>3}  F1={r['f1_mean']:.3f}")

    csv_path = RESULTS_DIR / "results_e2e.csv"
    write_csv(agg, csv_path)
    print(f"CSV saved: {csv_path}")

    md_path = RESULTS_DIR / "results_e2e.md"
    write_markdown_table(agg, md_path, title="F1 por modo e alpha")
    print(f"MD saved: {md_path}")

    gm_stats = aggregate_graph_metadata(runs)
    print()
    print("Graph metadata coverage:")
    print(f"  Total e2e runs: {gm_stats['total_e2e_runs']}")
    print(f"  Com graph_metadata: {gm_stats['with_graph_metadata']} ({gm_stats['coverage_pct']:.1f}%)")
    if gm_stats["tools_executed_dist"]:
        print(f"  Tools executadas: {gm_stats['tools_executed_dist']}")

    gm_csv = RESULTS_DIR / "graph_metadata_stats.csv"
    write_csv([{
        "total_e2e_runs": gm_stats["total_e2e_runs"],
        "with_graph_metadata": gm_stats["with_graph_metadata"],
        "coverage_pct": gm_stats["coverage_pct"],
        "avg_entities": gm_stats["avg_entities"],
        "avg_chunks_returned": gm_stats["avg_chunks_returned"],
    }], gm_csv)
    print(f"GM stats saved: {gm_csv}")

    plot_path = FIGURES_DIR / "f1_vs_alpha_dual.png"
    plot_dual_curves(agg, plot_path)

    paper_dir = PROJECT_ROOT / "docs" / "paper"
    write_paper_metrics(agg, gm_stats, paper_dir)


if __name__ == "__main__":
    main()
