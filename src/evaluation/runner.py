"""Runner: wrapper sobre query_hybrid_graphrag com captura de métricas.

Cada call captura:
- Resposta do LLM
- Contexto recuperado (chunks, normas)
- Latência de retrieval (sem LLM)
- Latência total (com LLM)
- Citações extraídas (resposta + contexto)
- Metadados do grafo em tempo real (entidades, tools, normas retornadas,
  densidade do subgrafo tocado) — capturados via retorno do pipeline,
  nao via regex no context_raw.

Fica deliberadamente fora do pipeline.py principal — é uma camada
de observação, não parte do retrieval.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field, asdict
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class CapturedRun:
    """Saída de uma execução individual do query_hybrid_graphrag."""

    answer: str = ""
    context_raw: str = ""
    context_chunks: list[dict[str, Any]] = field(default_factory=list)
    graph_metadata: dict[str, Any] = field(default_factory=dict)
    latency_retrieval_s: float = 0.0
    latency_total_s: float = 0.0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _import_legia():
    """Import lazy para evitar custo no carregamento do módulo."""
    from src.legia_graphrag import (
        query_hybrid_graphrag,
        query_graph_graphrag,
    )

    return query_hybrid_graphrag, query_graph_graphrag


def run_capture(
    question: str,
    alpha: float,
    beta: float,
    top_k: int = 5,
    mode: str = "hybrid",
    chat_history: list[dict[str, str]] | None = None,
) -> CapturedRun:
    """Executa uma query e captura tudo que é observável.

    Modes:
        "vector" — α=1.0, β=0.0 (busca puramente vetorial)
        "hybrid" — α=0.6, β=0.4 (default)
        "graph"  — α=0.0, β=1.0 (puramente grafo Cypher)

    Para o modo "vector", força `alpha=1.0, beta=0.0` automaticamente,
    sobrescrevendo os parâmetros (útil para ablação).
    Para "graph", usa `query_graph_graphrag` que não tem α/β.

    graph_metadata agora vem do retorno do pipeline (hybrid_retrieve
    / graph_retrieve / cypher_agent) em vez de regex no context_raw.

    Erros são capturados em `error` e o resto fica vazio (não levanta).
    """
    t0 = time.perf_counter()
    try:
        query_hybrid, query_graph = _import_legia()

        if mode == "vector":
            alpha, beta = 1.0, 0.0
        elif mode == "graph":
            alpha, beta = 0.0, 1.0

        t_retrieval_start = time.perf_counter()
        graph_metadata: dict[str, Any] = {}
        if mode == "graph":
            answer, context_raw, graph_metadata = query_graph(
                pergunta=question, top_k=top_k, chat_history=chat_history
            )
        else:
            answer, context_raw, graph_metadata = query_hybrid(
                pergunta=question,
                top_k=top_k,
                alpha=alpha,
                beta=beta,
                chat_history=chat_history,
            )
        graph_metadata = _enrich_graph_metadata(graph_metadata, context_raw)
        t_retrieval_end = time.perf_counter()

        context_chunks = _split_context_into_chunks(context_raw)
        latency_retrieval = t_retrieval_end - t_retrieval_start
        latency_total = time.perf_counter() - t0

        return CapturedRun(
            answer=answer,
            context_raw=context_raw,
            context_chunks=context_chunks,
            graph_metadata=graph_metadata,
            latency_retrieval_s=latency_retrieval,
            latency_total_s=latency_total,
        )
    except Exception as e:
        logger.exception("run_capture falhou: %s", e)
        return CapturedRun(
            error=f"{type(e).__name__}: {e}",
            latency_total_s=time.perf_counter() - t0,
        )


def _enrich_graph_metadata(meta: dict[str, Any], context_raw: str) -> dict[str, Any]:
    """Enriquece graph_metadata com sub-grafo metrics calculados a partir
    do contexto recuperado. Complementa o que o pipeline nao expoe
    diretamente.
    """
    if not meta:
        meta = {
            "entities_detected": [],
            "use_agent_path": False,
            "tools_executed": [],
            "chunks_returned": 0,
            "norms_returned": 0,
            "subgraph_density": 0.0,
            "fallback_used": None,
        }
    if "subgraph_density" not in meta:
        meta["subgraph_density"] = 0.0
    chunks_returned = meta.get("chunks_returned", 0) or 0
    norms_returned = meta.get("norms_returned", 0) or 0
    if chunks_returned and norms_returned:
        n = norms_returned
        max_edges = n * (n - 1)
        meta["subgraph_density"] = (
            min(1.0, chunks_returned / max_edges) if max_edges else 0.0
        )
    return meta


def _split_context_into_chunks(context_raw: str) -> list[dict[str, Any]]:
    """Divide `context_raw` em chunks numerados."""
    if not context_raw:
        return []
    import re

    chunks: list[dict[str, Any]] = []
    pattern = re.compile(
        r"^\s*(\d+)\.\s*(?:\[([^\]]+)\])?\s*(.+?)(?=^\s*\d+\.\s|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    for m in pattern.finditer(context_raw):
        idx = int(m.group(1))
        label = (m.group(2) or "").strip()
        text = (m.group(3) or "").strip()
        if not text:
            continue
        chunks.append({"index": idx, "label": label, "text": text})
    return chunks


__all__ = ["CapturedRun", "run_capture"]
