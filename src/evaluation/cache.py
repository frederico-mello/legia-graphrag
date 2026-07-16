"""Cache determinístico para execuções de avaliação.

Cada execução é indexada por um hash SHA-256 da tupla de configuração
(pergunta_normalizada, α, β, top_k, llm_model, prompt_version). Quando
a mesma configuração é solicitada, a saída é reutilizada do disco sem
chamar o LLM, permitindo:

- Reanálise sem custo de API (mudar parser de métrica, p.ex.).
- Idempotência em caso de crash (retomada a partir do último sucesso).
- Auditabilidade (cada run é um arquivo JSON inspecionável).

Layout:
    data/eval/results/
        <hash16>.json    # saída completa de uma execução
        <hash16>.json.lock   # lock atômico durante escrita

Cada arquivo `.json` contém:
    {
        "cache_key": "<hash64>",
        "config": {
            "question_normalized": "...",
            "alpha": 0.6,
            "beta": 0.4,
            "top_k": 5,
            "llm_model": "inception/mercury-2:nitro",
            "prompt_version": "v1",
            "mode": "hybrid",
            "replica": 0,
            "seed": 1720123456,
        },
        "output": {
            "answer": "...",
            "context_raw": "...",
            "context_chunks": [...],
            "cited_norms": [...],
            "latency_retrieval_s": 0.12,
            "latency_total_s": 1.45,
        },
        "meta": {
            "git_commit": "abc1234",
            "neo4j_dbms": "...",
            "timestamp": "2026-06-29T12:34:56Z",
        }
    }
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

DEFAULT_RESULTS_DIR = "data/eval/results"


def _normalize_question(q: str) -> str:
    """Normaliza pergunta para uso em chave de cache.

    - NFKD + remoção de diacríticos
    - lowercase
    - colapsa whitespace
    - strip de pontuação terminal
    """
    if not q:
        return ""
    text = unicodedata.normalize("NFKD", q)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    text = re.sub(r"\s+", " ", text).strip()
    text = text.rstrip("?.!;")
    return text


@dataclass(frozen=True)
class RunConfig:
    """Configuração imutável de uma execução."""

    question: str
    alpha: float
    beta: float
    top_k: int
    llm_model: str
    prompt_version: str
    mode: str
    replica: int = 0
    seed: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def question_normalized(self) -> str:
        return _normalize_question(self.question)


def config_hash(config: RunConfig) -> str:
    """Computa hash SHA-256 estável da configuração (sem o `seed`).

    O `seed` é mantido fora do hash para permitir múltiplas réplicas
    com seeds distintas, mas o cache ainda trata (pergunta, α, β, top_k,
    llm_model, prompt_version, mode, replica) como chave de identidade.
    Para a chave de cache, `replica` é incluído (réplicas diferentes =
    saídas diferentes).
    """
    key = {
        "q": config.question_normalized,
        "alpha": round(config.alpha, 6),
        "beta": round(config.beta, 6),
        "top_k": config.top_k,
        "llm_model": config.llm_model,
        "prompt_version": config.prompt_version,
        "mode": config.mode,
        "replica": config.replica,
    }
    payload = json.dumps(key, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CacheStore:
    """Persistência de saídas de execução em arquivos JSON."""

    def __init__(self, results_dir: str | Path = DEFAULT_RESULTS_DIR):
        self.results_dir = Path(results_dir)
        self.results_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, h: str) -> Path:
        return self.results_dir / f"{h[:16]}.json"

    def _path_for_config(self, config: RunConfig) -> Path:
        return self._path_for(config_hash(config))

    def has(self, config: RunConfig) -> bool:
        return self._path_for_config(config).exists()

    def load(self, config: RunConfig) -> dict[str, Any] | None:
        path = self._path_for_config(config)
        if not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    def save(self, config: RunConfig, output: dict[str, Any], meta: dict[str, Any] | None = None) -> Path:
        """Salva saída de uma execução de forma atômica (write-then-rename).

        Usa o padrão tmp-file + os.replace para evitar arquivos parciais
        em caso de crash durante a escrita.
        """
        path = self._path_for_config(config)
        payload = {
            "cache_key": config_hash(config),
            "config": config.to_dict(),
            "output": output,
            "meta": meta or {},
        }
        tmp = path.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return path

    def iter_runs(self) -> list[dict[str, Any]]:
        """Itera sobre todos os runs salvos, parseando JSON."""
        runs: list[dict[str, Any]] = []
        for path in sorted(self.results_dir.glob("*.json")):
            if path.name.startswith("."):
                continue
            try:
                with path.open("r", encoding="utf-8") as f:
                    runs.append(json.load(f))
            except (json.JSONDecodeError, OSError):
                continue
        return runs

    def stats(self) -> dict[str, Any]:
        """Estatísticas do cache (número de runs, modo, etc.)."""
        runs = self.iter_runs()
        if not runs:
            return {"n_runs": 0}
        modes: dict[str, int] = {}
        questions: set[str] = set()
        for r in runs:
            cfg = r.get("config", {})
            modes[cfg.get("mode", "?")] = modes.get(cfg.get("mode", "?"), 0) + 1
            questions.add(cfg.get("question", ""))
        return {
            "n_runs": len(runs),
            "n_unique_questions": len(questions),
            "by_mode": modes,
        }


__all__ = [
    "CacheStore",
    "RunConfig",
    "config_hash",
    "DEFAULT_RESULTS_DIR",
]
