"""Harness: itera sobre dataset × configuração × réplica.

Gerencia paralelização (com rate limiting) e cache determinístico.

Uso programático:
    from src.evaluation import EvaluationHarness
    h = EvaluationHarness(
        dataset_path="data/raw/testes-rag.csv",
        results_dir="data/eval/results",
        llm_model="inception/mercury-2:nitro",
    )
    h.run(modes=[("vector", 1.0, 0.0), ("hybrid", 0.6, 0.4), ("graph", 0.0, 1.0)])
    h.run_ablation(alphas=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    df = h.to_dataframe()
    h.report()
"""
from __future__ import annotations

import csv
import logging
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from src.evaluation.cache import CacheStore, RunConfig, config_hash
from src.evaluation.metrics import evaluate_citations
from src.evaluation.runner import CapturedRun, run_capture

logger = logging.getLogger(__name__)


@dataclass
class DatasetRow:
    """Linha parseada do CSV de avaliação."""

    pergunta: str
    resposta_certa: str
    embasamento: str
    categoria: str = "outros"
    in_scope: bool = True  # False se "notícias/site/wiki" (D7)
    source: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_csv_row(cls, row: dict[str, str]) -> "DatasetRow":
        return cls(
            pergunta=(row.get("Pergunta") or "").strip(),
            resposta_certa=(row.get("Resposta Certa") or "").strip(),
            embasamento=(row.get("Embasamento") or "").strip(),
            categoria=(row.get("categoria") or "outros").strip() or "outros",
            in_scope=_infer_in_scope(row),
            source=row,
        )


def _infer_in_scope(row: dict[str, str]) -> bool:
    """Heurística: pergunta está no escopo do grafo (legislação)?

    Sinais de fora-do-escopo (D7): "notícias", "site", "wiki".
    """
    pergunta = (row.get("Pergunta") or "").lower()
    embasamento = (row.get("Embasamento") or "").lower()
    for kw in ("wikipedia", "wiki ", "site da unesp", "portal de notícias"):
        if kw in pergunta:
            return False
    if not embasamento or embasamento in {"-", "n/a", "sem conteúdo"}:
        return False
    return True


class EvaluationHarness:
    """Orquestra um experimento de avaliação completo."""

    def __init__(
        self,
        dataset_path: str | Path = "data/raw/testes-rag.csv",
        results_dir: str | Path = "data/eval/results",
        llm_model: str | None = None,
        prompt_version: str = "v1",
        top_k: int = 5,
        max_workers: int = 1,
        replicas: int = 1,
    ):
        self.dataset_path = Path(dataset_path)
        self.results_dir = Path(results_dir)
        self.cache = CacheStore(self.results_dir)
        self.llm_model = llm_model or os.getenv("LLM_MODEL", "inception/mercury-2:nitro")
        self.prompt_version = prompt_version
        self.top_k = top_k
        self.max_workers = max(1, max_workers)
        self.replicas = max(1, replicas)
        self.dataset: list[DatasetRow] = []

    def load_dataset(self) -> list[DatasetRow]:
        """Lê CSV e popula self.dataset. Adiciona coluna 'categoria' default."""
        if not self.dataset_path.exists():
            raise FileNotFoundError(f"Dataset não encontrado: {self.dataset_path}")
        rows: list[DatasetRow] = []
        with self.dataset_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                rows.append(DatasetRow.from_csv_row(r))
        self.dataset = rows
        return rows

    def filter_in_scope(self) -> list[DatasetRow]:
        return [r for r in self.dataset if r.in_scope]

    def run(
        self,
        modes: list[tuple[str, float, float]] | None = None,
        in_scope_only: bool = True,
        force: bool = False,
    ) -> int:
        """Executa o experimento para os modos especificados.

        Returns:
            Número de execuções novas (cache misses).
        """
        if not self.dataset:
            self.load_dataset()
        rows = self.filter_in_scope() if in_scope_only else self.dataset
        if modes is None:
            modes = [
                ("vector", 1.0, 0.0),
                ("hybrid", 0.6, 0.4),
                ("graph", 0.0, 1.0),
            ]

        configs: list[RunConfig] = []
        for row in rows:
            for mode, alpha, beta in modes:
                for replica in range(self.replicas):
                    seed = int(time.time_ns()) + replica
                    configs.append(
                        RunConfig(
                            question=row.pergunta,
                            alpha=alpha,
                            beta=beta,
                            top_k=self.top_k,
                            llm_model=self.llm_model,
                            prompt_version=self.prompt_version,
                            mode=mode,
                            replica=replica,
                            seed=seed,
                        )
                    )

        return self._execute(configs, force=force)

    def run_ablation(
        self,
        alphas: Iterable[float] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        in_scope_only: bool = True,
        replicas: int = 1,
        force: bool = False,
    ) -> int:
        """Executa a varredura de α com β = 1 − α."""
        if not self.dataset:
            self.load_dataset()
        rows = self.filter_in_scope() if in_scope_only else self.dataset

        configs: list[RunConfig] = []
        for row in rows:
            for alpha in alphas:
                beta = round(1.0 - alpha, 6)
                for replica in range(replicas):
                    seed = int(time.time_ns()) + replica
                    configs.append(
                        RunConfig(
                            question=row.pergunta,
                            alpha=alpha,
                            beta=beta,
                            top_k=self.top_k,
                            llm_model=self.llm_model,
                            prompt_version=self.prompt_version,
                            mode="ablation",
                            replica=replica,
                            seed=seed,
                        )
                    )

        return self._execute(configs, force=force)

    def _execute(self, configs: list[RunConfig], force: bool = False) -> int:
        """Executa o batch de configs, respeitando cache."""
        pending: list[RunConfig] = []
        for cfg in configs:
            if not force and self.cache.has(cfg):
                logger.debug("cache hit: %s", cfg.question[:40])
                continue
            pending.append(cfg)

        logger.info(
            "Harness: %d configs (%d cache hits, %d pendentes)",
            len(configs),
            len(configs) - len(pending),
            len(pending),
        )
        if not pending:
            return 0

        new_runs = 0
        with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
            futures = {ex.submit(self._run_one, cfg): cfg for cfg in pending}
            for fut in as_completed(futures):
                cfg = futures[fut]
                try:
                    saved = fut.result()
                    if saved:
                        new_runs += 1
                except Exception as e:
                    logger.exception("Falha em config %s: %s", cfg_hash(cfg)[:8], e)

        return new_runs

    def _run_one(self, cfg: RunConfig) -> bool:
        """Executa uma config e salva. Retorna True se salvou."""
        # Mapeia question → ground truth + categoria
        embasamento = ""
        categoria = "outros"
        for row in self.dataset:
            if row.pergunta == cfg.question:
                embasamento = row.embasamento
                categoria = row.categoria
                break

        captured: CapturedRun = run_capture(
            question=cfg.question,
            alpha=cfg.alpha,
            beta=cfg.beta,
            top_k=cfg.top_k,
            mode=cfg.mode,
        )

        if captured.error:
            logger.warning("Run com erro: %s | %s", cfg.question[:40], captured.error)
            output = {
                "answer": "",
                "context_raw": "",
                "error": captured.error,
                "latency_retrieval_s": captured.latency_retrieval_s,
                "latency_total_s": captured.latency_total_s,
            }
        else:
            metrics = evaluate_citations(
                answer=captured.answer,
                ground_truth=embasamento,
                context_text=captured.context_raw,
            )
            output = {
                "answer": captured.answer,
                "context_raw": captured.context_raw,
                "cited_norms_answer": metrics["answer_citations"],
                "cited_norms_context": metrics["context_citations"],
                "ground_truth_citations": metrics["ground_truth_citations"],
                "metrics_from_answer": metrics["from_answer"],
                "metrics_from_context": metrics["from_context"],
                "metrics_from_union": metrics["from_union"],
                "latency_retrieval_s": captured.latency_retrieval_s,
                "latency_total_s": captured.latency_total_s,
                "categoria": categoria,
                "graph_metadata": captured.graph_metadata,
            }

        meta = {
            "git_commit": _git_commit(),
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        self.cache.save(cfg, output, meta=meta)
        return True

    def to_dataframe(self) -> list[dict[str, Any]]:
        """Materializa runs em lista de dicts (1 linha por run).

        Cada linha tem:
            {config.*, metrics.*, latency.*, categoria, timestamp}
        """
        rows: list[dict[str, Any]] = []
        for r in self.cache.iter_runs():
            cfg = r.get("config", {})
            out = r.get("output", {})
            metrics = (
                out.get("metrics_from_union", {})
                if not out.get("error")
                else {}
            )
            row = {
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
            rows.append(row)
        return rows


def _git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        return out
    except Exception:
        return "unknown"


__all__ = ["DatasetRow", "EvaluationHarness"]
