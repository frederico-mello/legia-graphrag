---
last_mapped_commit: 7e882af
last_mapped_at: 2026-11-28
---
# Coding Conventions

**Analysis Date:** 2026-11-28

## Naming Patterns

**Files:**
- Lowercase `snake_case.py` modules throughout `src/` and `scripts/` (e.g., `src/retrieval/hybrid.py`, `src/graph_ops_safety.py`, `scripts/run_retrieval_eval.py`).
- Packages are directories with an `__init__.py` that re-exports the public API (e.g., `src/retrieval/__init__.py`, `src/enrich/__init__.py`, `src/semantic/__init__.py`).
- CLI entry points are named `cli.py` inside a package (`src/enrich/cli.py`, `src/semantic/cli.py`) and run via `if __name__ == "__main__":`.
- The normative package also has a module entry point, `src/normative_cluster/__main__.py`; preserve its command boundary rather than requiring every CLI to be named `cli.py`.
- Test files: `tests/test_<area>.py` (e.g., `tests/test_hybrid_retriever.py`, `tests/test_reranker_fallback.py`).

**Functions:**
- `snake_case`. Module-private helpers are prefixed with a single underscore: `_vector_search` and `_should_use_agent` in `src/retrieval/hybrid.py`, `_is_canonical_id_format` in `src/enrich/norms.py`, `_get_env` in `src/config.py`.
- Public names used by other packages are exported through `__init__.py` `__all__`-style imports, not by renaming.

**Variables:**
- `snake_case`. Module-level constants are `UPPER_SNAKE_CASE`: `HYBRID_RETRIEVER_BACKEND`, `FULLTEXT_INDEX_NAME` (`src/retrieval/hybrid.py`), `RELATION_WEIGHTS` (`src/constants.py`), `NORMA_TIPO_BOOST` (`src/retrieval/ranking.py`).
- Logger is always the module-level `logger = logging.getLogger(__name__)` (see `src/enrich/norms.py`, `src/retrieval/hybrid.py`, `src/retrieval/reranker.py`).
- Status/reason values that cross module boundaries are string constants, not enums: `BACKEND_ZEROENTROPY = "zeroentropy"`, `REASON_FALLBACK_FAILED = "cascata_falhou"` in `src/retrieval/reranker.py`; `STATUS_SEM_RESULTADOS`, `STATUS_ERRO_CONSULTA` in `src/retrieval/pipeline.py`.

**Types / classes:**
- `PascalCase`: `LLMConfig`, `EmbeddingsConfig` (`src/config.py`), `CheckpointManager` (`src/checkpoint.py`), `RerankResult` (`src/retrieval/reranker.py`).
- Configuration objects are `@dataclass` with `from_env()` classmethods that read the environment (`src/config.py`).
- Exceptions end with `Error`: `LLMFactoryError(ValueError)` (`src/llm_factory.py`), `EmbeddingsFactoryError(ValueError)` (`src/embeddings_factory.py`), `RelationshipLossError(RuntimeError)` (`src/graph_ops_safety.py`).

**Language of identifiers and text:**
- The codebase is bilingual by design and must stay consistent within each file. Domain terms are Portuguese: `norma`, `artigo`, `tema`, `orgao`, `resultado`, `classifica_resultado`, `preserva_chunk_id`, `valor_normativo`. Generic technical terms are English: `driver`, `session`, `chunk`, `embedding`, `reranker`.
- Match the module's language: normative modules and retrieval messages generally use Portuguese (`src/normative_cluster/contrato.py`, `src/retrieval/cypher.py`); structural evaluation contracts use English (`src/evaluation/structural_inputs.py`, `src/evaluation/structural_pilot_bundle.py`).
- Accents are generally omitted in identifiers and in some docstrings (`funcao`, `recuperacao`, `Configuracao`), but present in others (`configuração` in `src/config.py`). Match the file you are editing.

## Code Style

**Formatting:**
- No formatter configuration is committed (no `pyproject.toml`, `setup.cfg`, `.flake8`, `.pre-commit-config.yaml`, or `ruff`/`black` settings found).
- Follow the existing style: 4-space indentation, double quotes for strings, trailing commas in multi-line literals, and lines generally wrapped near 100 characters (a few files exceed this).

**Linting:**
- No linter config in the repo. `.codacy/codacy.yaml` exists for Codacy analysis, and `.mira.yaml` configures the Mira AI review bot in CI (`.github/workflows/mira-review.yml`, `.github/workflows/mira-push-review.yml`).
- Suppress intentional import-order or unused-import warnings inline with `# noqa:` markers, e.g., `from src.retrieval import (  # noqa: E402` in `tests/test_hybrid_retriever.py` and `from neo4j_graphrag.retrievers import (  # noqa: F401` in `src/retrieval/hybrid.py`.

**Type hints:**
- Use explicit input/output annotations for contract-bearing APIs, as in `src/normative_cluster/contrato.py` and `src/evaluation/structural_pilot_bundle.py`.
- Two styles coexist. Prefer the modern form in new code, as used in `src/config.py`, `src/retrieval/reranker.py`, and `src/enrich/norms.py`:
  ```python
  from __future__ import annotations

  def _get_env(key: str, default: str = "") -> str: ...
  api_key: str | None = None
  ```
- Older modules use `typing` generics (`Dict`, `List`, `Optional`, `Tuple`), e.g., `src/retrieval/hybrid.py`. Do not mass-rewrite these; match the module you are editing.
- Follow the postponed-annotation pattern in `src/normative_cluster/leitura_local.py` and `src/evaluation/harness.py`; CI's tested interpreter is Python 3.12 (`.github/workflows/tests.yml`).

## Import Organization

**Order (observed):**
1. Standard library (`import logging`, `import os`, `import threading`, `from typing import ...`).
2. Third-party (`import requests`, `from neo4j_graphrag.retrievers import ...`, `from dotenv import load_dotenv`).
3. Project imports, absolute from the `src` root (`from src.constants import RELATION_WEIGHTS`, `from src.evaluation.metrics import parse_citations`).
4. Intra-package relative imports (`from .chunks import extract_chunks_from_graph`, `from .progress import ProgressBar`).

**Path aliases:**
- No path aliases. Code is run with `src/` on the import path: `PYTHONPATH=src` (see `.github/workflows/tests.yml`).
- Two import roots coexist and must be respected:
  - `from src.<pkg> import ...` (the canonical form used in `src/` and most tests).
  - `from legia_graphrag import ...` (top-level, only where a test appends `src/` to `sys.path`, e.g., `tests/test_hybrid_retriever.py`). Do not introduce new top-level imports of `legia_graphrag` in production code.
- Use relative imports (`from .module import ...`) only within a package, as in `src/retrieval/hybrid.py`.

**Barrel files:**
- Packages expose their public surface via `__init__.py`. Import from the package, not from the private submodule, when the name is exported: `from src.retrieval import hybrid_retrieve, rerank_hybrid` (`tests/test_hybrid_retriever.py`).
- Internal helpers (underscore-prefixed) are imported from the submodule directly, e.g., `from src.retrieval.ranking import _merge_chunks` in tests.

## Error Handling

**Strategy: fail soft at retrieval boundaries, fail loud in configuration and data-safety paths.**

- Retrieval adapters must not convert an exception into an empty result silently. The contract (documented in `src/retrieval/hybrid.py` `_vector_search`) is: log the failure, return `None` as a distinct "failed" marker, and let the caller record `falhou`. An empty list means "search completed with no hits."
  ```python
  # src/retrieval/hybrid.py (_vector_search contract)
  try:
      with driver.session() as session:
          ...
  except Exception:
      logger.exception(...)
      return None
  ```
- Database helpers log with `logger.exception(...)` and return a safe default (`return []` in `src/retrieval/cypher.py`).
- Configuration parsing never raises on bad input. `_get_env_int` and `_get_env_float` in `src/config.py` return the default on empty or malformed values.
- Factories and validators raise typed errors for invalid configuration: `raise LLMFactoryError(...)` (`src/llm_factory.py`), `raise ValueError(...)` (`src/constants.py` lines ~120 and ~143), `raise RuntimeError(...)` (`src/embedder.py`).
- Data-integrity guards raise domain exceptions that callers must not swallow: `RelationshipLossError` in `src/graph_ops_safety.py`.
- Private provider errors are local classes: `class _ProviderError(Exception)` in `src/retrieval/reranker.py` is used to drive a retry/fallback cascade and never escapes the module.
- Use `except Exception:` only at a boundary that logs and returns a documented fallback (`src/retrieval/hybrid.py`). Do not add bare `except:`.
- Normative artifact validation fails closed: `LeituraLocalRecusada` carries a category/check without input values (`src/normative_cluster/leitura_local.py`), `FonteLeituraRecusada` emits closed diagnostics (`src/normative_cluster/fontes_leitura.py`), and `BundleError` names a code/structural location (`src/evaluation/structural_pilot_bundle.py`). Do not replace these with empty successful products.
- Preserve the documented distinction between malformed input and resource/programming failures: `src/normative_cluster/leitura_local.py` does not generically convert `MemoryError` or IO/programming errors.

**Never log secrets or payloads:**
- Log messages in retrieval code deliberately exclude queries, documents, request bodies, and API keys (see the contract header in `src/retrieval/reranker.py` and `tests/test_reranker_fallback.py`). Keep this rule for new code.

## Logging

**Framework:** Standard library `logging`, one `logger = logging.getLogger(__name__)` per module.

**Patterns:**
- Use `logger.exception(...)` inside `except` blocks to keep the traceback.
- Use `logger.info` for completed-stage milestones, `logger.debug` for expected configuration absence (`CONFIGURATION_REASONS` in `src/retrieval/reranker.py` is logged at DEBUG, not as an anomaly).
- Reserve `print` for CLI/script output (`src/normative_cluster/__main__.py`, `scripts/run_evaluation.py`); use logging for retrieval-library diagnostics (`src/retrieval/reranker.py`).
- Log with %-style arguments, not f-strings, when the call is on a hot path: `log.info("reranking aplicado pelo backend %s", resultado.backend)`.

## Comments

**When to Comment:**
- Section banners using `# ====` blocks separate major concerns in long modules (`src/retrieval/hybrid.py`, `src/retrieval/reranker.py`).
- Comments explain *why* and reference the design decision or spec (e.g., `design D1 / spec hybrid-retrieval`, `Fix 6`, `APPLY-FIX-A` in tests). Preserve these references when editing.
- Explain constants with a short Portuguese comment on the line above (`# Índice full-text de chunks no server real ...`).

**Docstrings:**
- Module docstring is standard: purpose, then a `Uso:` example block (see `src/config.py`, `src/checkpoint.py`, `src/retrieval/reranker.py`).
- Function docstrings in Portuguese, using Google-style `Args:` / `Returns:` sections for public functions (see `_vector_search` in `src/retrieval/hybrid.py`, `src/retrieval/reranker.py`). Small helpers use a single-line docstring.

**JSDoc/TSDoc:** Not applicable (Python project).

## Function Design

**Size:** Large orchestration functions exist (`src/retrieval/hybrid.py`, `src/enrich/cli.py`, `src/semantic/cli.py`). New logic should be extracted into named helpers in the same module, following the `_`-prefixed helper pattern.

**Parameters:**
- Keyword arguments for optional or tuning values (`top_k: int`, `alpha`, `beta`); pass `driver` and config explicitly rather than reading globals in new functions.
- Configuration is read from the environment at construction time through `from_env()` or a `get_*_config()` function (`src/config.py`), not at import time, except for a few module-level `os.getenv` constants (`HYBRID_RETRIEVER_BACKEND` in `src/retrieval/hybrid.py`). Avoid adding more import-time env reads; tests then need to patch `os.environ` before import.

**Return values:**
- Result objects are dataclasses (`RerankResult` in `src/retrieval/reranker.py`) rather than tuples. Use `None` to mean "failed" and `[]` to mean "succeeded with no results" where that distinction matters (see the Error Handling section).
- Status payloads are dicts with string status constants (`src/retrieval/pipeline.py`).
- Normative contracts use dataclasses plus explicit dictionaries/tuples: `Verificacao`, `BrutoRetrato`, `RegistrosRetrato` in `src/normative_cluster/contrato.py`. Do not assume `frozen=True` is deep immutability: `RetratoLocalValidado` and `PreparacaoPersistidaValidada` explicitly retain mutable nested values (`src/normative_cluster/leitura_local.py`, `src/normative_cluster/leitor_preparacao.py`).

## Module Design

**Exports:** Modules expose plain functions and dataclasses. Classes are used for stateful components (`CheckpointManager`, `Reranker`, `ZeroEntropyReranker`, `CohereReranker`).

**Dependency injection:** Drivers and clients are passed in (`driver` parameter in `_vector_search`), which keeps code testable with `MagicMock`.

**Shared state:** Retrieval registries use locks (`_retriever_registry`, `_retriever_lock` in `src/retrieval/hybrid.py`). Normative freeze selection also reads module attributes (`CAMPOS_ATIVACAO_V2` in `src/normative_cluster/congelamento.py`); tests isolate changes with `monkeypatch`. Preserve explicit ownership and concurrency controls instead of assuming all module state is immutable.

**Barrel files:** `__init__.py` re-exports the public API of `src/retrieval`, `src/enrich`, `src/semantic`, `src/graph_analysis`, and `src/evaluation`.

**Artifact safety and trust boundaries:**
- Reuse `src/normative_cluster/diretorio.py` for execution-directory confinement, exclusive reservation, temporary sibling publication, 0700/0600 modes, secret scanning and CSV formula escaping (`escapar_celula`, `escrever_csv_bytes`). Do not bypass publication guards with ad-hoc file writes.
- Read private sources through descriptor-based checks in `src/normative_cluster/fontes_leitura.py`: no implicit environment selection, no symlink following, regular-file/owner/mode checks, bounded reads and before/after identity checks. Its documented guarantees do not cover hostile trusted ancestors, external Git configuration, ACLs or root.
- Retain bytes for hash and parsing consistency in `src/normative_cluster/leitura_local.py` and `src/normative_cluster/leitor_preparacao.py`. Reject duplicate JSON keys, non-finite numbers and invalid schema/types rather than coercing them into accepted values.
- Those two readers admit trusted local synthetic material only: hashes and recorded C-checks do not authenticate origin, revalidate a database transaction or impose a RAM ceiling. Never relabel their output as authenticated L1.
- D3 requires L0 → ephemeral RO/C2 → GPG-signed L1 (`docs/ops/README.md`). The authenticated L1 adapter is `src/normative_cluster/entrada_l1.py`, with signature/fingerprint refusal tests in `tests/test_normative_cluster_stage1.py`; the guarantee is demonstrated on signed fixtures, not yet on a real D3 package (`openspec/changes/stage1-normative-degradation/tasks.md`, task 5.2 open).
- Follow the refusal-before-analysis order of `entrada_l1.py::ler_l1`: confined descriptor reads (`src/normative_cluster/validacao_retrato.py`), signature, provenance, hashes, frozen references, then records. Refusals raise `LeituraLocalRecusada` with a category, never with input data in the message.
- Keep profiles explicit and non-interchangeable: `fixture`, `d3` and the exploratory `exploratorio-rq1` are separate loaders with separate provenance; exploratory products carry the `exploratorio-rq1-` name prefix and `atestacao_d3: False`. Do not add a path that lets one profile satisfy another's gate.

**Determinism and frozen references:**
- Use `canonico`, `serializar_jsonl`, `chave_ordem_chunk` and `calcular_snapshot_id` in `src/normative_cluster/contrato.py` for stable ordering/serialization/content identity. Preserve the declared chunk order and record NEXT_CHUNK divergences; do not silently repair evidence.
- Reuse fixed parameters in `src/normative_cluster/parametros.py`; preserve inconclusive outcomes and the pre-library zero-edge guard in `src/normative_cluster/comunidades.py`, rather than manufacturing modularity or ARI/NMI.
- `src/normative_cluster/congelamento.py` contains complete v2 activation metadata; v2 is active, while v1 remains a frozen historical reference. Any v2 metadata requires a complete, valid reference and matching copy/lexicon/stopwords; invalid v2 must not fall back to v1. Runtime must not read the live rules document or invoke Git to substitute frozen bytes.
- Keep synthetic emission separate from operational activation (`src/normative_cluster/emissao_sintetica.py`, `src/normative_cluster/emissao_versionada.py`). Tests patch fixture copies and module references; never edit real frozen copies to make a test pass (`tests/test_normative_cluster_congelamento_v2.py`).
- Separate deterministic products from receipts: in `src/normative_cluster/stage1.py` the comparable set is the products plus `manifest.json`; clock, exec-id, paths and pid go only to `recibo.json`. The manifest has no self-referential hash (its digest lives in `manifest.sha256`). Run numeric code under `threadpool_limits(limits=1)` and record the environment.
- Preregistered constants live in one place and are hash-guarded: `PREREGISTRATION_SHA256`, `B11_SHA256` and the frozen arms/weights in `src/evaluation/structural_inputs.py`; `src/evaluation/structural_stage2.py` defines no threshold of its own and compares B−A in exact `Fraction` arithmetic. A deviation is a dated row in the preregistration plus a hash update, never a silent constant change.
- Structural bundle validation is fixture-profile validation, not an authorization token (`src/evaluation/structural_pilot_bundle.py`, `tests/test_structural_pilot_bundle.py`). `Study` seals/freezes inputs and checks coverage before replay (`src/evaluation/structural_study.py`).
- `EvaluationHarness` is a separate dataset/configuration/replica runner with disk cache and optional threads (`src/evaluation/harness.py`, `src/evaluation/cache.py`); do not confuse its potentially live LLM evaluation with offline structural replay.

## Where New Code Follows These Conventions

- New retrieval backend or adapter: follow the failure contract in `src/retrieval/hybrid.py` (`None` on failure), add a test in the style of `tests/test_retrieval_failure_contract.py`.
- New configuration value: add a `_get_env*` read in `src/config.py` with a safe default; do not raise on bad env input.
- New CLI: put it in `<package>/cli.py` with an `if __name__ == "__main__":` guard, logging through `logger`.
- Normative contract work: extend the relevant `src/normative_cluster/` module and focused `tests/test_normative_cluster_*.py`; prefer pytest parametrization/tmp fixtures for adversarial artifact cases.
- Keep delivery state separate from reusable code: Frente B is hibernated; Stage 1 and Stage 2 are integrated offline with their empirical tasks open (5.2; 3.1/3.2) (`docs/ops/README.md`, `openspec/changes/stage1-normative-degradation/tasks.md`, `openspec/changes/stage2-controlled-retrieval-ablation/tasks.md`). Passing synthetic tests does not execute either study or authorize empirical access.

---

*Convention analysis: 2026-11-28 (refreshed at `7e882af`; previous map at `d547842`, 2026-11-27)*
