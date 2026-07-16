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


def load_lookup(path: str = DEFAULT_LOOKUP) -> dict[str, list[dict]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Lookup nao encontrado: {path}. Rode build_norma_lookup.py primeiro.")
    data = json.loads(p.read_text(encoding="utf-8"))
    # Remove _stats se existir
    return {k: v for k, v in data.items() if k != "_stats"}


def load_dataset(path: str = DEFAULT_DATASET) -> list[dict[str, str]]:
    rows = []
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
    results, metadata, _graph_metadata = hybrid_retrieve(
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
    question: str,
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
    out = Path(results_dir) / f"retrieval_{h}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "cache_key": h,
        "config": {
            "question": question,
            "alpha": alpha,
            "beta": 1.0 - alpha,
            "top_k": top_k,
            "mode": "retrieval_only",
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
    results_dir = args.results_dir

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
    for path in Path(args.results_dir).glob("retrieval_*.json"):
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
    write_results_csv(runs, str(Path(args.results_dir) / "results_retrieval.csv"))
    render_primary_table(runs, str(Path(args.results_dir) / "results_retrieval.md"))
    plot_f1_vs_alpha(runs, str(Path(args.figures_dir) / "f1_vs_alpha_retrieval.png"))
    plot_heatmap_f1(runs, str(Path(args.figures_dir) / "heatmap_f1_retrieval.png"))
    logger.info("Relatorios em %s e figuras em %s", args.results_dir, args.figures_dir)
    return 0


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
    args = p.parse_args()
    if args.report:
        return cmd_report(args)
    return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
