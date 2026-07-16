"""CLI: orquestra avaliação experimental do Legia GraphRAG.

Uso:
    # Smoke test (3 perguntas × 3 modos × 1 réplica = 9 runs)
    python scripts/run_evaluation.py --smoke

    # Full (3 modos × 60 perguntas × 3 réplicas + ablação 6 alphas)
    python scripts/run_evaluation.py --full

    # Custom
    python scripts/run_evaluation.py --modes vector hybrid graph \\
        --replicas 3 --in-scope-only

    # Report only (sem rodar LLM)
    python scripts/run_evaluation.py --report-only
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

# Adiciona a raiz do projeto ao sys.path para permitir `from src...`
# quando o script e chamado diretamente (python scripts/run_evaluation.py).
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


def _load_harness(args):
    from src.evaluation.harness import EvaluationHarness

    return EvaluationHarness(
        dataset_path=args.dataset,
        results_dir=args.results_dir,
        llm_model=args.llm_model or os.getenv("LLM_MODEL"),
        top_k=args.top_k,
        max_workers=args.workers,
        replicas=args.replicas,
    )


def cmd_smoke(args) -> int:
    h = _load_harness(args)
    h.load_dataset()
    rows = h.filter_in_scope()[:3]
    h.dataset = rows  # override com 3 perguntas
    print(f"🔬 Smoke test: 3 perguntas × 3 modos × 1 réplica = 9 runs")
    n = h.run(
        modes=[
            ("vector", 1.0, 0.0),
            ("hybrid", 0.6, 0.4),
            ("graph", 0.0, 1.0),
        ],
        in_scope_only=False,  # dataset já foi filtrado
    )
    print(f"✅ {n} execuções novas (cache hits não contam)")
    return 0


def cmd_retrieval_only(args) -> int:
    """Roda avaliacao retrieval-only via subprocess (run_retrieval_eval.py).

    Nao usa LLM, ~5 min para 54 Q × 6 alphas. Gera CSV + Markdown + curva F1-vs-α.
    """
    import subprocess
    import sys as _sys
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # Importa direto em vez de subprocess para preservar .env
    _sys.path.insert(0, project_root)
    _sys.path.insert(0, os.path.join(project_root, "scripts"))
    import run_retrieval_eval

    # Constroi args-like e chama cmd_run + cmd_report
    class _Args:
        alphas = args.alphas
        top_k = args.top_k
        dataset = args.dataset
        results_dir = args.results_dir
        figures_dir = args.figures_dir
        lookup = "data/eval/norma_lookup.json"
        smoke = False
        force = False
    rc = run_retrieval_eval.cmd_run(_Args())
    if rc != 0:
        return rc
    return cmd_report(args)


def cmd_full(args) -> int:
    h = _load_harness(args)
    h.load_dataset()
    print(
        f"🚀 Full: {len(h.dataset)} perguntas × 3 modos × {args.replicas} réplicas"
    )
    n_canonical = h.run(
        modes=[
            ("vector", 1.0, 0.0),
            ("hybrid", 0.6, 0.4),
            ("graph", 0.0, 1.0),
        ],
        in_scope_only=args.in_scope_only,
    )
    print(f"   • {n_canonical} runs (modos canônicos) novos")
    n_ablation = h.run_ablation(
        alphas=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
        in_scope_only=args.in_scope_only,
        replicas=1,
    )
    print(f"   • {n_ablation} runs (ablação α) novos")
    return 0


def cmd_ablation(args) -> int:
    h = _load_harness(args)
    h.load_dataset()
    print(f"🧪 Ablation: {args.alphas}")
    n = h.run_ablation(
        alphas=[float(a) for a in args.alphas.split(",")],
        in_scope_only=args.in_scope_only,
        replicas=args.replicas,
    )
    print(f"✅ {n} execuções novas")
    return 0


def cmd_report(args) -> int:
    from src.evaluation.report import generate_all_reports

    paths = generate_all_reports(
        results_dir=args.results_dir,
        figures_dir=args.figures_dir,
    )
    for name, p in paths.items():
        print(f"   • {name}: {p}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="run_evaluation",
        description="Avaliação experimental do Legia GraphRAG.",
    )
    p.add_argument("--dataset", default="data/raw/testes-rag.csv")
    p.add_argument("--results-dir", default="data/eval/results")
    p.add_argument("--figures-dir", default="data/eval/figures")
    p.add_argument("--llm-model", default=None)
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--replicas", type=int, default=3)
    p.add_argument("--in-scope-only", action="store_true", default=True)
    p.add_argument("--no-in-scope-only", dest="in_scope_only", action="store_false")
    p.add_argument("--alphas", default="0.0,0.2,0.4,0.6,0.8,1.0")
    p.add_argument("--smoke", action="store_true", help="3 perguntas × 3 modos × 1 réplica")
    p.add_argument("--full", action="store_true", help="3 modos canônicos + ablação")
    p.add_argument("--ablation", action="store_true", help="apenas ablação α")
    p.add_argument("--retrieval-only", action="store_true", help="apenas retrieval-only (sem LLM, ~5 min)")
    p.add_argument("--report-only", action="store_true", help="apenas gera relatórios")
    args = p.parse_args()
    if args.smoke:
        args.func = cmd_smoke
    elif args.full:
        args.func = cmd_full
    elif args.ablation:
        args.func = cmd_ablation
    elif args.retrieval_only:
        args.func = cmd_retrieval_only
    elif args.report_only:
        args.func = cmd_report
    else:
        args.func = cmd_report
        print("ℹ️  Nenhum modo de execução especificado; gerando apenas relatório.")
    return args


def main() -> int:
    args = build_parser()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
