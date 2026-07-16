"""Relatórios: agregação tabular e visualizações dos resultados.

Gera:
    data/eval/results/results.csv          (1 linha por run)
    data/eval/results/results.md            (tabela primária por modo)
    data/eval/figures/f1_vs_alpha.png       (curva F1 vs α)
    data/eval/figures/recall_vs_precision.png
    data/eval/figures/heatmap_f1.png        (F1 por categoria × modo)
    data/eval/case_studies.md               (seleciona 3 casos qualitativos)
"""
from __future__ import annotations

import csv
import json
import logging
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_RESULTS_DIR = "data/eval/results"
DEFAULT_FIGURES_DIR = "data/eval/figures"


def _to_float(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def aggregate_by(
    rows: list[dict[str, Any]],
    key: str,
) -> list[dict[str, Any]]:
    """Agraga linhas por `key` calculando média ± desvio de métricas."""
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        k = str(r.get(key, "?") or "?")
        buckets[k].append(r)

    out: list[dict[str, Any]] = []
    for k, items in buckets.items():
        agg: dict[str, Any] = {key: k, "n": len(items)}
        for metric in ("precision", "recall", "f1", "latency_total_s"):
            values = [_to_float(it.get(metric)) for it in items]
            values = [v for v in values if v is not None]
            if values:
                agg[f"{metric}_mean"] = statistics.fmean(values)
                agg[f"{metric}_std"] = statistics.pstdev(values) if len(values) > 1 else 0.0
                agg[f"{metric}_p50"] = _percentile(values, 50)
                agg[f"{metric}_p95"] = _percentile(values, 95)
        # Coverage: % de runs com F1 > 0
        f1s = [_to_float(it.get("f1")) for it in items]
        f1s = [v for v in f1s if v is not None]
        agg["coverage"] = sum(1 for v in f1s if v > 0) / len(f1s) if f1s else 0.0
        # Error rate
        agg["error_rate"] = sum(1 for it in items if it.get("error")) / len(items)
        out.append(agg)
    return out


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    k = (len(values) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(values) - 1)
    if f == c:
        return values[f]
    return values[f] + (values[c] - values[f]) * (k - f)


def write_results_csv(
    rows: list[dict[str, Any]],
    output_path: str | Path = DEFAULT_RESULTS_DIR + "/results.csv",
) -> Path:
    """Persiste lista de runs (do harness.to_dataframe) em CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return path
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    return path


def render_primary_table(
    rows: list[dict[str, Any]],
    output_path: str | Path = DEFAULT_RESULTS_DIR + "/results.md",
) -> Path:
    """Gera tabela markdown primária: métricas por modo (3 canônicos)."""
    by_mode = aggregate_by(rows, "mode")
    by_mode.sort(key=lambda r: r.get("mode", ""))

    lines: list[str] = []
    lines.append("# Tabela Primária — Métricas por Modo de Retrieval\n")
    lines.append(
        "Cada linha agrega todas as perguntas (com réplicas) sob um modo. "
        "Métricas: precision/recall/F1 (citações) + latência (s) + coverage.\n"
    )
    lines.append("| Modo | n | Precision (μ ± σ) | Recall (μ ± σ) | F1 (μ ± σ) | Latência p50 (s) | Latência p95 (s) | Coverage | Error rate |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for r in by_mode:
        lines.append(
            f"| {r.get('mode', '?')} | {r.get('n', 0)} | "
            f"{r.get('precision_mean', 0):.3f} ± {r.get('precision_std', 0):.3f} | "
            f"{r.get('recall_mean', 0):.3f} ± {r.get('recall_std', 0):.3f} | "
            f"{r.get('f1_mean', 0):.3f} ± {r.get('f1_std', 0):.3f} | "
            f"{r.get('latency_total_s_p50', 0):.2f} | "
            f"{r.get('latency_total_s_p95', 0):.2f} | "
            f"{r.get('coverage', 0):.1%} | "
            f"{r.get('error_rate', 0):.1%} |"
        )

    # Por categoria
    by_cat = aggregate_by(rows, "categoria")
    if by_cat and any(r.get("categoria", "?") != "outros" for r in by_cat):
        lines.append("\n## Tabela por Categoria de Pergunta\n")
        lines.append("| Categoria | Modo | n | F1 (μ) | Precision (μ) | Recall (μ) |")
        lines.append("|---|---|---|---|---|---|")
        # recriar agregação composta (categoria, modo)
        buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            buckets[(str(r.get("categoria", "?")), str(r.get("mode", "?")))].append(r)
        for (cat, mode), items in sorted(buckets.items()):
            f1s = [_to_float(it.get("f1")) for it in items]
            f1s = [v for v in f1s if v is not None]
            ps = [_to_float(it.get("precision")) for it in items]
            ps = [v for v in ps if v is not None]
            rs = [_to_float(it.get("recall")) for it in items]
            rs = [v for v in rs if v is not None]
            if not f1s:
                continue
            lines.append(
                f"| {cat} | {mode} | {len(items)} | "
                f"{statistics.fmean(f1s):.3f} | "
                f"{statistics.fmean(ps):.3f} | "
                f"{statistics.fmean(rs):.3f} |"
            )

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def plot_f1_vs_alpha(
    rows: list[dict[str, Any]],
    output_path: str | Path = DEFAULT_FIGURES_DIR + "/f1_vs_alpha.png",
) -> Path | None:
    """Plota F1 (médio ± desvio) vs α para runs do tipo 'ablation' ou 'retrieval_only'.

    Aceita tanto o modo antigo "ablation" quanto o novo "retrieval_only" (que
    varre alphas diretamente).
    """
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        logger.warning("matplotlib não instalado; pulando plot_f1_vs_alpha")
        return None

    ab = [r for r in rows if r.get("mode") in ("ablation", "retrieval_only")]
    if not ab:
        logger.info("Sem runs de ablação; pulando f1_vs_alpha")
        return None

    by_alpha: dict[float, list[float]] = defaultdict(list)
    for r in ab:
        a = _to_float(r.get("alpha"))
        f1 = _to_float(r.get("f1"))
        if a is not None and f1 is not None:
            by_alpha[round(a, 4)].append(f1)

    if not by_alpha:
        return None

    alphas = sorted(by_alpha.keys())
    means = [statistics.fmean(by_alpha[a]) for a in alphas]
    stds = [
        statistics.pstdev(by_alpha[a]) if len(by_alpha[a]) > 1 else 0.0
        for a in alphas
    ]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.errorbar(alphas, means, yerr=stds, marker="o", capsize=3, color="#1f77b4")
    ax.set_xlabel("α (peso vetorial)")
    ax.set_ylabel("F1 (citações)")
    ax.set_title("Curva F1 vs α (β = 1 − α)")
    ax.set_ylim(0, 1)
    ax.grid(True, alpha=0.3)
    ax.set_xticks(alphas)
    fig.tight_layout()

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_recall_vs_precision(
    rows: list[dict[str, Any]],
    output_path: str | Path = DEFAULT_FIGURES_DIR + "/recall_vs_precision.png",
) -> Path | None:
    """Scatter recall × precision colorido por modo (3 canônicos)."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        logger.warning("matplotlib não instalado; pulando plot_recall_vs_precision")
        return None

    by_mode: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for r in rows:
        if r.get("mode") not in ("vector", "hybrid", "graph"):
            continue
        p = _to_float(r.get("precision"))
        rc = _to_float(r.get("recall"))
        if p is not None and rc is not None:
            by_mode[str(r["mode"])].append((p, rc))

    if not by_mode:
        return None

    fig, ax = plt.subplots(figsize=(7, 6))
    colors = {"vector": "#1f77b4", "hybrid": "#2ca02c", "graph": "#d62728"}
    for mode, pts in by_mode.items():
        xs = [p for p, _ in pts]
        ys = [r for _, r in pts]
        ax.scatter(xs, ys, label=mode, alpha=0.5, color=colors.get(mode, "gray"), s=18)
    ax.set_xlabel("Precision")
    ax.set_ylabel("Recall")
    ax.set_title("Recall × Precision por modo (cada ponto = uma pergunta)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_heatmap_f1(
    rows: list[dict[str, Any]],
    output_path: str | Path = DEFAULT_FIGURES_DIR + "/heatmap_f1.png",
) -> Path | None:
    """Heatmap F1 por (categoria, modo)."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        logger.warning("matplotlib não instalado; pulando plot_heatmap_f1")
        return None

    buckets: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in rows:
        if r.get("mode") not in ("vector", "hybrid", "graph"):
            continue
        f1 = _to_float(r.get("f1"))
        if f1 is not None:
            buckets[(str(r.get("categoria", "outros")), str(r["mode"]))].append(f1)

    if not buckets:
        return None

    categories = sorted({k[0] for k in buckets})
    modes = ("vector", "hybrid", "graph")
    matrix = np.zeros((len(categories), len(modes)))
    for i, cat in enumerate(categories):
        for j, mode in enumerate(modes):
            vals = buckets.get((cat, mode), [])
            matrix[i, j] = statistics.fmean(vals) if vals else 0.0

    fig, ax = plt.subplots(figsize=(6, max(3, 0.5 * len(categories))))
    im = ax.imshow(matrix, aspect="auto", cmap="viridis", vmin=0, vmax=1)
    ax.set_xticks(range(len(modes)))
    ax.set_xticklabels(modes)
    ax.set_yticks(range(len(categories)))
    ax.set_yticklabels(categories)
    ax.set_title("F1 médio por categoria × modo")
    for i in range(len(categories)):
        for j in range(len(modes)):
            ax.text(
                j, i, f"{matrix[i, j]:.2f}",
                ha="center", va="center",
                color="white" if matrix[i, j] < 0.5 else "black",
            )
    fig.colorbar(im, ax=ax, label="F1")
    fig.tight_layout()

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def select_case_studies(
    rows: list[dict[str, Any]],
    top_n: int = 1,
) -> dict[str, list[dict[str, Any]]]:
    """Seleciona exemplos que exibem o ponto: 1 onde vetor > grafo, 1 vice-versa, 1 onde híbrido ótimo."""
    # Agrupa por pergunta: para cada pergunta, calcula F1 médio por modo canônico.
    by_question: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    question_text: dict[str, str] = {}
    for r in rows:
        mode = r.get("mode")
        if mode not in ("vector", "hybrid", "graph"):
            continue
        f1 = _to_float(r.get("f1"))
        if f1 is not None:
            by_question[r.get("question", "")][mode].append(f1)
            question_text[r.get("question", "")] = r.get("question", "")

    # Calcula médias
    deltas: list[dict[str, Any]] = []
    for q, mods in by_question.items():
        v = statistics.fmean(mods.get("vector", [0.0])) if mods.get("vector") else 0.0
        g = statistics.fmean(mods.get("graph", [0.0])) if mods.get("graph") else 0.0
        h = statistics.fmean(mods.get("hybrid", [0.0])) if mods.get("hybrid") else 0.0
        deltas.append(
            {
                "question": q,
                "vector_f1": v,
                "graph_f1": g,
                "hybrid_f1": h,
                "delta_vector_minus_graph": v - g,
                "delta_hybrid_minus_max": h - max(v, g),
            }
        )

    case_vector_wins = sorted(
        deltas, key=lambda x: -x["delta_vector_minus_graph"]
    )[:top_n]
    case_graph_wins = sorted(
        deltas, key=lambda x: x["delta_vector_minus_graph"]
    )[:top_n]
    case_hybrid_optimal = sorted(
        deltas, key=lambda x: -x["delta_hybrid_minus_max"]
    )[:top_n]
    return {
        "vector_wins": case_vector_wins,
        "graph_wins": case_graph_wins,
        "hybrid_optimal": case_hybrid_optimal,
    }


def render_case_studies(
    rows: list[dict[str, Any]],
    runs_by_question: dict[str, dict[str, dict[str, Any]]] | None = None,
    output_path: str | Path = "data/eval/case_studies.md",
) -> Path:
    """Renderiza markdown com 3 casos qualitativos representativos."""
    cases = select_case_studies(rows, top_n=1)
    lines: list[str] = ["# Casos Qualitativos\n"]
    lines.append("Três perguntas que exibem o contraste entre os modos de retrieval.\n")

    sections = [
        ("vector_wins", "Caso 1 — Busca vetorial vence"),
        ("graph_wins", "Caso 2 — Busca por grafo vence"),
        ("hybrid_optimal", "Caso 3 — Modo híbrido é ótimo"),
    ]
    for key, title in sections:
        for c in cases.get(key, []):
            lines.append(f"## {title}\n")
            lines.append(f"**Pergunta**: {c['question']}\n")
            lines.append("| Modo | F1 |")
            lines.append("|---|---|")
            lines.append(f"| Vetorial (α=1.0) | {c['vector_f1']:.3f} |")
            lines.append(f"| Híbrido (α=0.6) | {c['hybrid_f1']:.3f} |")
            lines.append(f"| Grafo (α=0.0) | {c['graph_f1']:.3f} |")
            lines.append("")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def generate_all_reports(
    rows: list[dict[str, Any]] | None = None,
    results_dir: str | Path = DEFAULT_RESULTS_DIR,
    figures_dir: str | Path = DEFAULT_FIGURES_DIR,
) -> dict[str, Path]:
    """Atalho: gera CSV + tabela + 3 figuras + case_studies.

    Se `rows` for None, lê do cache.
    """
    if rows is None:
        from src.evaluation.cache import CacheStore

        cache = CacheStore(results_dir)
        runs = cache.iter_runs()
        # Converte para formato DataFrame-like (re-usa harness.to_dataframe se possível)
        rows = _runs_to_dataframe(runs)

    paths: dict[str, Path] = {}
    paths["results_csv"] = write_results_csv(rows)
    paths["results_md"] = render_primary_table(rows)
    p = plot_f1_vs_alpha(rows)
    if p:
        paths["f1_vs_alpha"] = p
    p = plot_recall_vs_precision(rows)
    if p:
        paths["recall_vs_precision"] = p
    p = plot_heatmap_f1(rows)
    if p:
        paths["heatmap_f1"] = p
    paths["case_studies"] = render_case_studies(rows)
    return paths


def _runs_to_dataframe(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Converte lista de runs (do cache) para formato DataFrame-like."""
    rows: list[dict[str, Any]] = []
    for r in runs:
        cfg = r.get("config", {})
        out = r.get("output", {})
        metrics = (
            out.get("metrics_from_union", {})
            if not out.get("error")
            else {}
        )
        rows.append(
            {
                "question": cfg.get("question", ""),
                "mode": cfg.get("mode", ""),
                "alpha": cfg.get("alpha"),
                "beta": cfg.get("beta"),
                "top_k": cfg.get("top_k"),
                "llm_model": cfg.get("llm_model"),
                "replica": cfg.get("replica"),
                "categoria": out.get("categoria", ""),
                "answer_chars": len(out.get("answer", "") or ""),
                "error": out.get("error"),
                "latency_retrieval_s": out.get("latency_retrieval_s", 0.0),
                "latency_total_s": out.get("latency_total_s", 0.0),
                "precision": metrics.get("precision"),
                "recall": metrics.get("recall"),
                "f1": metrics.get("f1"),
                "tp": metrics.get("tp"),
                "fp": metrics.get("fp"),
                "fn": metrics.get("fn"),
                "n_gt_citations": len(out.get("ground_truth_citations", []) or []),
                "n_answer_citations": len(out.get("cited_norms_answer", []) or []),
                "n_context_citations": len(out.get("cited_norms_context", []) or []),
                "timestamp": r.get("meta", {}).get("timestamp", ""),
            }
        )
    return rows


__all__ = [
    "aggregate_by",
    "generate_all_reports",
    "plot_f1_vs_alpha",
    "plot_recall_vs_precision",
    "plot_heatmap_f1",
    "render_primary_table",
    "render_case_studies",
    "write_results_csv",
]
