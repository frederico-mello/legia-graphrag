"""Avaliacao retrieval-only (sem LLM) do Legia GraphRAG.

Para cada (pergunta, alpha), executa o retrieval pipeline sem
keyword generation nem answer generation (apenas embedding + vector/graph
search). Mapeia cada chunk recuperado para sua norma via
`data/eval/norma_lookup.json` e compara as normas recuperadas com
o ground truth do CSV.

Vantagem: 0 chamadas de LLM, ~0,5s/run, sem variancia.
Permite varredura completa de 6 alphas em ~5 minutos.

Uso:
    python scripts/run_retrieval_eval.py              # 6 alphas x 54 perguntas
    python scripts/run_retrieval_eval.py --smoke     # 3 alphas x 3 perguntas
    python scripts/run_retrieval_eval.py --alphas 0.0,0.5,1.0
    python scripts/run_retrieval_eval.py --report     # gera relatorio sem rodar
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.legia_graphrag import get_neo4j_driver
from src.evaluation.metrics import (
    Citation, citation_sets_match, compute_metrics, parse_ground_truth,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_DATASET = "data/raw/testes-rag.csv"
DEFAULT_RESULTS_DIR = "data/eval/results"
DEFAULT_LOOKUP = "data/eval/norma_lookup.json"
DEFAULT_FIGURES_DIR = "data/eval/figures"

DEFAULT_ALPHAS = "0.0,0.2,0.4,0.6,0.8,1.0"
DEFAULT_TOP_K = 5


def _safe_repo_path(path: str) -> Path:
    """Resolve `path` e garante que fica dentro da raiz do repositório (S8707).

    O harness é CLI local, mas os caminhos vêm de argv; fixa a raiz e
    rejeita traversal (`..`) para fora do repo.
    """
    repo_root = Path(__file__).resolve().parents[1]
    p = Path(path)
    resolved = p.resolve() if p.is_absolute() else (repo_root / p).resolve()
    if repo_root != resolved and repo_root not in resolved.parents:
        raise ValueError(f"Caminho fora do repositório: {path}")
    return resolved


def load_lookup(path: str = DEFAULT_LOOKUP) -> dict[str, list[dict]]:
    p = _safe_repo_path(path)
    if not p.exists():
        raise FileNotFoundError(f"Lookup nao encontrado: {path}. Rode build_norma_lookup.py primeiro.")
    data = json.loads(p.read_text(encoding="utf-8"))
    # Remove _stats se existir
    return {k: v for k, v in data.items() if k != "_stats"}


def load_dataset(path: str = DEFAULT_DATASET) -> list[dict[str, str]]:
    path = str(_safe_repo_path(path))
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            emb = (r.get("Embasamento") or "").strip()
            if not emb or emb in {"-", "n/a"}:
                continue  # fora do escopo
            rows.append({
                "pergunta": (r.get("Pergunta") or "").strip(),
                "resposta_certa": (r.get("Resposta Certa") or "").strip(),
                "embasamento": emb,
            })
    return rows


def run_retrieval_one(
    question: str,
    alpha: float,
    top_k: int,
    driver,
) -> dict[str, Any]:
    """Executa retrieval puro (sem LLM) para uma pergunta + alpha.

    Returns:
        {
            "chunks": [{"norma_id": ..., "score": ..., "rank": ...}, ...],
            "latency_s": float,
        }
    """
    from src.embedder import get_embedder
    from src.retrieval.hybrid import hybrid_retrieve

    embedder = get_embedder()

    t0 = time.perf_counter()
    # Busca hibrida (alpha=1.0 = puro vetorial, alpha=0.0 = puro grafo)
    results, _metadata, _graph_metadata = hybrid_retrieve(
        driver=driver,
        vector_index_name="legia",
        embedder=embedder,
        query_text=question,
        top_k=top_k,
        alpha=alpha,
        beta=1.0 - alpha,
        search_source=None,
        keywords=[],  # sem keywords (sem LLM)
    )
    latency = time.perf_counter() - t0

    chunks = []
    for i, r in enumerate(results, 1):
        chunks.append({
            "norma_id": r.get("norma_id", ""),
            "score": r.get("score", 0.0),
            "rank": i,
        })
    return {"chunks": chunks, "latency_s": latency}


def evaluate_retrieval(
    _question: str,
    ground_truth: str,
    chunks: list[dict],
    lookup: dict[str, list[dict]],
) -> dict[str, Any]:
    """Mapeia chunks -> citacoes via lookup, compara com ground truth."""
    # Citacoes recuperadas (dedup por chave)
    retrieved_cits: list[Citation] = []
    seen: set[tuple] = set()
    for c in chunks:
        nid = c["norma_id"]
        cits = lookup.get(nid, [])
        for cit in cits:
            obj = Citation(tipo=cit["tipo"], numero=cit["numero"], ano=cit["ano"])
            k = obj.key()
            if k not in seen:
                seen.add(k)
                retrieved_cits.append(obj)

    # Ground truth
    gt_cits = parse_ground_truth(ground_truth)

    matches = citation_sets_match(retrieved_cits, gt_cits)
    metrics = compute_metrics(matches)

    return {
        "retrieved_count": len(retrieved_cits),
        "ground_truth_count": len(gt_cits),
        "retrieved_citations": [c.display() for c in retrieved_cits],
        "ground_truth_citations": [c.display() for c in gt_cits],
        "metrics": metrics,
    }


def hash_key(question: str, alpha: float, top_k: int) -> str:
    import hashlib
    payload = f"{question}|{alpha}|{top_k}|retrieval_only"
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def save_run(
    question: str,
    alpha: float,
    top_k: int,
    chunks: list[dict],
    latency_s: float,
    eval_result: dict,
    results_dir: str,
) -> Path:
    h = hash_key(question, alpha, top_k)
    out = _safe_repo_path(results_dir) / f"retrieval_{h}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "cache_key": h,
        "config": {
            "question": question,
            "alpha": alpha,
            "beta": 1.0 - alpha,
            "top_k": top_k,
            "mode": "retrieval_only",
            # Spec retrieval-evaluation (cmp backend): registra o backend
            # de candidatos usado (custom|graphrag) em cada execução.
            "backend": os.getenv("HYBRID_RETRIEVER_BACKEND", "custom"),
        },
        "output": {
            "answer": "",
            "context_raw": "",
            "cited_norms_answer": [],
            "cited_norms_context": eval_result["retrieved_citations"],
            "ground_truth_citations": eval_result["ground_truth_citations"],
            "metrics_from_union": eval_result["metrics"],
            "latency_retrieval_s": latency_s,
            "latency_total_s": latency_s,
            "categoria": "legislacao",
        },
        "meta": {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "chunks": chunks,
        },
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def cmd_run(args) -> int:
    alphas = [float(a) for a in args.alphas.split(",")]
    rows = load_dataset(args.dataset)
    if args.smoke:
        rows = rows[:3]
    logger.info("Dataset: %d perguntas in-scope, %d alphas = %d runs",
                len(rows), len(alphas), len(rows) * len(alphas))

    lookup = load_lookup(args.lookup)
    logger.info("Lookup: %d normas", len(lookup))

    driver = get_neo4j_driver()
    results_dir = str(_safe_repo_path(args.results_dir))

    new_runs = 0
    t_start = time.perf_counter()
    for row in rows:
        for alpha in alphas:
            h = hash_key(row["pergunta"], alpha, args.top_k)
            cache_path = Path(results_dir) / f"retrieval_{h}.json"
            if cache_path.exists() and not args.force:
                continue
            r = run_retrieval_one(row["pergunta"], alpha, args.top_k, driver)
            ev = evaluate_retrieval(row["pergunta"], row["embasamento"], r["chunks"], lookup)
            save_run(row["pergunta"], alpha, args.top_k, r["chunks"], r["latency_s"], ev, results_dir)
            new_runs += 1
    elapsed = time.perf_counter() - t_start
    logger.info("Concluido: %d runs novos em %.1fs (%.2fs/run)",
                new_runs, elapsed, elapsed / max(new_runs, 1))
    driver.close()
    return 0


def cmd_report(args) -> int:
    from src.evaluation.report import (
        write_results_csv, render_primary_table, plot_f1_vs_alpha,
        plot_heatmap_f1,
    )
    runs: list[dict] = []
    for path in _safe_repo_path(args.results_dir).glob("retrieval_*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            cfg = data.get("config", {})
            out = data.get("output", {})
            m = out.get("metrics_from_union", {})
            runs.append({
                "question": cfg.get("question", ""),
                "mode": "retrieval_only",
                "alpha": cfg.get("alpha"),
                "beta": cfg.get("beta"),
                "top_k": cfg.get("top_k"),
                "backend": cfg.get("backend", "custom"),
                "llm_model": "none",
                "replica": 0,
                "categoria": "legislacao",
                "answer_chars": 0,
                "error": None,
                "latency_retrieval_s": out.get("latency_retrieval_s", 0.0),
                "latency_total_s": out.get("latency_total_s", 0.0),
                "precision": m.get("precision"),
                "recall": m.get("recall"),
                "f1": m.get("f1"),
                "tp": m.get("tp"),
                "fp": m.get("fp"),
                "fn": m.get("fn"),
                "n_gt_citations": len(out.get("ground_truth_citations", [])),
                "n_answer_citations": 0,
                "n_context_citations": len(out.get("cited_norms_context", [])),
                "timestamp": data.get("meta", {}).get("timestamp", ""),
            })
        except Exception as e:
            logger.warning("Erro lendo %s: %s", path, e)
    if not runs:
        logger.warning("Nenhum run encontrado em %s", args.results_dir)
        return 1
    write_results_csv(runs, str(_safe_repo_path(args.results_dir) / "results_retrieval.csv"))
    render_primary_table(runs, str(_safe_repo_path(args.results_dir) / "results_retrieval.md"))
    plot_f1_vs_alpha(runs, str(_safe_repo_path(args.figures_dir) / "f1_vs_alpha_retrieval.png"))
    plot_heatmap_f1(runs, str(_safe_repo_path(args.figures_dir) / "heatmap_f1_retrieval.png"))
    logger.info("Relatorios em %s e figuras em %s", args.results_dir, args.figures_dir)
    return 0


def load_runs(results_dir: str) -> list[dict]:
    """Lê todos os JSONs de um diretório de resultados."""
    runs_dir = _safe_repo_path(results_dir)
    runs: list[dict] = []
    for path in runs_dir.glob("retrieval_*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            cfg = data.get("config", {})
            out = data.get("output", {})
            m = out.get("metrics_from_union", {})
            runs.append({
                "cache_key": data.get("cache_key") or path.stem,
                "question": cfg.get("question", ""),
                "alpha": cfg.get("alpha"),
                "top_k": cfg.get("top_k"),
                "backend": cfg.get("backend", "custom"),
                "f1": m.get("f1"),
                "recall": m.get("recall"),
                "precision": m.get("precision"),
                "latency_s": out.get("latency_retrieval_s", 0.0),
            })
        except Exception as e:
            logger.warning("Erro lendo %s: %s", path, e)
    return runs


def cmd_compare(args) -> int:
    """Compara dois backends de candidatos e aplica os gates D5.

    Gates (spec retrieval-evaluation): aprova o backend 'graphrag' como
    default somente se F1 não regredir >1pp e latência p50 não subir >10%
    em relação ao 'custom', sobre o conjunto comum de (pergunta, alpha).
    """
    dirs = [d.strip() for d in args.results_dirs.split(",") if d.strip()]
    if len(dirs) != 2:
        logger.error("--results-dirs exige exatamente 2 diretórios (custom,graphrag)")
        return 2
    runs_a = {r["cache_key"]: r for r in load_runs(dirs[0]) if r["f1"] is not None}
    runs_b = {r["cache_key"]: r for r in load_runs(dirs[1]) if r["f1"] is not None}
    common = sorted(set(runs_a) & set(runs_b))
    if not common:
        logger.error("Nenhum run comum entre %s e %s", dirs[0], dirs[1])
        return 1

    f1_a = [runs_a[k]["f1"] for k in common]
    f1_b = [runs_b[k]["f1"] for k in common]
    lat_a = [runs_a[k]["latency_s"] for k in common]
    lat_b = [runs_b[k]["latency_s"] for k in common]

    import statistics

    f1_avg = {dirs[0]: sum(f1_a) / len(f1_a), dirs[1]: sum(f1_b) / len(f1_b)}
    p50 = {
        dirs[0]: sorted(lat_a)[len(lat_a) // 2],
        dirs[1]: sorted(lat_b)[len(lat_b) // 2],
    }
    def _p95(values: list[float]) -> float:
        s = sorted(values)
        idx = max(0, min(len(s) - 1, int(len(s) * 0.95) - 1))
        return s[idx]

    p95 = {
        dirs[0]: _p95(lat_a),
        dirs[1]: _p95(lat_b),
    }

    # Gates do design D5
    f1_drop_pp = (f1_avg[dirs[0]] - f1_avg[dirs[1]]) * 100.0
    p50_ratio = p50[dirs[1]] / max(p50[dirs[0]], 1e-9)
    gate_f1 = f1_drop_pp <= 1.0
    gate_lat = p50_ratio <= 1.10
    approved = gate_f1 and gate_lat

    lines = [
        "# Comparação de backends de candidatos (design D5)",
        "",
        f"- Runs comuns comparados: **{len(common)}**",
        f"- Backend A (baseline custom): `{dirs[0]}`",
        f"- Backend B (HybridCypherRetriever): `{dirs[1]}`",
        "",
        "| Métrica | custom | graphrag (pkg) | Δ |",
        "|---|---|---|---|",
        f"| F1 médio | {f1_avg[dirs[0]]:.4f} | {f1_avg[dirs[1]]:.4f} | {f1_drop_pp:+.2f} pp |",
        f"| Recall médio | {sum(runs_a[k]['recall'] or 0 for k in common)/len(common):.4f} | {sum(runs_b[k]['recall'] or 0 for k in common)/len(common):.4f} |",
        f"| Precision média | {sum(runs_a[k]['precision'] or 0 for k in common)/len(common):.4f} | {sum(runs_b[k]['precision'] or 0 for k in common)/len(common):.4f} |",
        f"| Latência p50 (s) | {p50[dirs[0]]:.4f} | {p50[dirs[1]]:.4f} | {p50_ratio:.2f}x |",
        f"| Latência p95 (s) | {p95[dirs[0]]:.4f} | {p95[dirs[1]]:.4f} |",
        "",
        "## Gates D5",
        f"- Gate F1 (não cair >1pp): {'PASSA' if gate_f1 else 'REPROVA'} (Δ={f1_drop_pp:+.2f} pp)",
        f"- Gate latência p50 (não subir >10%): {'PASSA' if gate_lat else 'REPROVA'} (ratio={p50_ratio:.2f}x)",
        "",
        f"## Verdict: {'APROVADO — cutover para HYBRID_RETRIEVER_BACKEND=graphrag' if approved else 'REPROVADO — manter HYBRID_RETRIEVER_BACKEND=custom'}",
    ]
    report = "\n".join(lines)
    outdir = _safe_repo_path(args.out_dir or Path(args.results_dirs.split(",")[0]).parent)
    out_path = outdir / "comparison_custom_vs_graphrag.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report + "\n", encoding="utf-8")

    verdict = {
        "n_common_runs": len(common),
        "f1_custom": f1_avg[dirs[0]],
        "f1_graphrag": f1_avg[dirs[1]],
        "f1_drop_pp": round(f1_drop_pp, 4),
        "p50_custom_s": p50[dirs[0]],
        "p50_graphrag_s": p50[dirs[1]],
        "p50_ratio": round(p50_ratio, 4),
        "gate_f1": gate_f1,
        "gate_latency": gate_lat,
        "approved": approved,
        "recommended_backend": "graphrag" if approved else "custom",
    }
    verdict_path = Path(outdir) / "cutover_verdict.json"
    verdict_path.write_text(
        json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(report)
    logger.info("Relatório: %s | Verdict: %s", out_path, verdict_path)
    return 0  # verdict registrado; exit 0 mesmo se reprovado (S3923)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default=DEFAULT_DATASET)
    p.add_argument("--results-dir", default=DEFAULT_RESULTS_DIR)
    p.add_argument("--figures-dir", default=DEFAULT_FIGURES_DIR)
    p.add_argument("--lookup", default=DEFAULT_LOOKUP)
    p.add_argument("--alphas", default=DEFAULT_ALPHAS)
    p.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--report", action="store_true")
    p.add_argument("--compare", action="store_true")
    p.add_argument("--results-dirs", type=str, default="")
    p.add_argument("--out-dir", type=str, default="")
    args = p.parse_args()
    if args.compare:
        return cmd_compare(args)
    if args.report:
        return cmd_report(args)
    return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
