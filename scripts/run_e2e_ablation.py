"""
Run end-to-end alpha sweep (Curva 2) with LLM — subset version.

Limits to first N questions to make it feasible within rate limits.
"""
import argparse
import io
import os
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.harness import EvaluationHarness

DEFAULT_DATASET = "data/raw/testes-rag.csv"
DEFAULT_RESULTS_DIR = "data/eval/results"
DEFAULT_ALPHAS = "0.0,0.2,0.4,0.6,0.8,1.0"
DEFAULT_TOP_K = 5
DEFAULT_LIMIT = 20


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default=DEFAULT_DATASET)
    p.add_argument("--results-dir", default=DEFAULT_RESULTS_DIR)
    p.add_argument("--alphas", default=DEFAULT_ALPHAS)
    p.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    p.add_argument("--max-workers", type=int, default=1)
    p.add_argument("--replicas", type=int, default=1)
    p.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                   help="Max number of in-scope questions to evaluate")
    p.add_argument("--force", action="store_true")
    p.add_argument("--smoke", action="store_true")
    args = p.parse_args()

    alphas = [float(a) for a in args.alphas.split(",")]
    print(f"Alphas: {alphas}")
    print(f"Top-K: {args.top_k}, Max workers: {args.max_workers}, Replicas: {args.replicas}")
    print(f"Limit: {args.limit} questions, Force: {args.force}, Smoke: {args.smoke}")

    h = EvaluationHarness(
        dataset_path=args.dataset,
        results_dir=args.results_dir,
        top_k=args.top_k,
        max_workers=args.max_workers,
        replicas=args.replicas,
    )
    h.load_dataset()
    in_scope = h.filter_in_scope()
    print(f"Dataset: {len(h.dataset)} total, {len(in_scope)} in-scope")
    h.dataset = in_scope[:args.limit]
    print(f"Using first {len(h.dataset)} in-scope questions")

    t0 = time.time()
    new_runs = h.run_ablation(
        alphas=alphas,
        in_scope_only=True,
        replicas=args.replicas,
        force=args.force,
    )
    elapsed = time.time() - t0
    print(f"\nCompleted in {elapsed:.1f}s ({elapsed/60:.1f} min)")
    print(f"{new_runs} new runs completed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
