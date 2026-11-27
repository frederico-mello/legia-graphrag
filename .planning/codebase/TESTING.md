---
last_mapped_commit: ffd3aefd9669be9d88dd198c9b2852a14c161b54
last_mapped_at: 2026-11-27
---
# Testing Patterns

**Analysis Date:** 2026-11-27

## Test Framework

**Runner:**
- `pytest` (installed in CI with `pip install pytest`; no version pinned). Not listed in `requirements.txt`.
- Config: no `pytest.ini`, `pyproject.toml`, `setup.cfg`, or `conftest.py` found. Defaults apply.
- Test modules use `unittest.TestCase` classes, executed by pytest. Only `tests/test_vector_retriever.py` is a pytest-style function test (and it is skipped).

**Assertion Library:**
- `unittest` assertions (`assertEqual`, `assertIn`, `assertNotIn`, `assertIsNone`, `assertIsNotNone`, `assertRaises`, `assertGreater`). About 870 assertion calls across `tests/`.
- Plain `assert` is not used for suite-level checks; use the `self.assert*` methods.

**Run Commands:**
```bash
PYTHONPATH=src python -m pytest tests/ -q          # Run all tests (matches CI in .github/workflows/tests.yml)
PYTHONPATH=src python -m pytest tests/test_reranker_fallback.py -v   # Run one module
PYTHONPATH=src python -m pytest tests/test_hybrid_retriever.py::TestExtractEntities::test_extract_article   # Run one test
PYTHONPATH=src python -m unittest tests.test_hybrid_retriever        # Alternative runner
```
- Watch mode: not configured.
- Coverage: no coverage tool configured or invoked in CI.

**CI:**
- `.github/workflows/tests.yml` runs on push to `main`/`master`, on every pull request, and on manual dispatch. Python 3.12, `pip install -r requirements.txt` and `pip install pytest`, then `PYTHONPATH=src python -m pytest tests/ -q`.

## Test File Organization

**Location:**
- All tests live in a single top-level directory `tests/` (separate from source). Not co-located with `src/`.
- `tests/__init__.py` exists, so tests can import each other as a package when needed.

**Naming:**
- Files: `test_<area>.py`, where the area names the production concern (`test_hybrid_retriever.py`, `test_llm_factory.py`, `test_semantic_verify_and_safeguard.py`, `test_corpus_stats.py`).
- Classes: `Test<Subject>` (e.g., `TestExtractEntities`, `TestExtractYearTokens`, `TestEmbedderDimensions`).
- Methods: `test_<behavior>` in `snake_case`, often with a Portuguese descriptive docstring: `"""Tema 'olimpiadas' deve ser reconhecido (Fix 6)."""`.

**Structure:**
```
tests/
├── __init__.py
├── test_agent.py
├── test_communities_precondition.py
├── test_context_labels.py
├── test_corpus_stats.py
├── test_embedder_config.py
├── test_evaluation_metrics.py
├── test_hybrid_backends_contract.py
├── test_hybrid_retriever.py
├── test_llm_factory.py
├── test_pipeline_error_safety.py
├── test_reranker_fallback.py
├── test_retrieval_failure_contract.py
├── test_semantic_verify_and_safeguard.py
├── test_theme_retrieval_queries.py
├── test_turn_evidence.py
├── test_ui.py
└── test_vector_retriever.py        # integration, skipped
```
17 test modules (`tests/test_*.py`), 427 test functions (counted on 2026-11-27).

## Test Structure

**Module preamble (required pattern):**
Tests must set required environment variables before importing `src`, because `src/legia_graphrag.py` and related modules read `NEO4J_PASSWORD` and `OPENROUTER_API_KEY` at import time. Two idioms are used:

```python
# Idiom A: setdefault at module top (tests/test_hybrid_retriever.py)
import os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")
sys.path.append(os.path.join(_ROOT, "src"))
from src.retrieval import hybrid_retrieve  # noqa: E402

# Idiom B: patch.dict around imports (tests/test_turn_evidence.py, tests/test_retrieval_failure_contract.py)
with patch.dict(os.environ, {"NEO4J_PASSWORD": "test", "OPENROUTER_API_KEY": "test"}):
    from src.retrieval.pipeline import run_graph_pipeline
```
- Put `# noqa: E402` on imports that follow environment setup.
- Use `_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))` for repo-relative paths.

**Suite Organization:**
```python
class TestExtractEntities(unittest.TestCase):
    """Testes para extracao de entidades"""

    def test_extract_article(self):
        """Testa extracao de artigo"""
        query = "O que diz o artigo 5?"
        entities = extract_entities(query)
        self.assertIn("artigo:5", entities)

    def test_no_entities(self):
        """Testa query sem entidades identificaveis"""
        self.assertEqual(entities, [])
```

**Setup / teardown:**
- `setUp` / `tearDown` for per-test state, e.g., `tests/test_embedder_config.py` (swaps `sys.modules` entries for `dotenv` and `neo4j_graphrag` with `MagicMock` and removes `src.embedder` so the module re-imports fresh; `tearDown` pops them again).
- `setUpClass` for expensive shared setup (`tests/test_agent.py`, `tests/test_ui.py`).
- Environment isolation helper: build a clean env with `patch.dict(os.environ, base, clear=True)` (see `clean_env` in `tests/test_reranker_fallback.py`). Remove config keys listed in an `ENV_KEYS` list before each test so developer machines do not leak settings.

**Patterns:**
- Assert on returned values and status constants, not on log text, unless the log is the contract.
- Contract tests assert that secrets, query text, and payloads do not appear in logs or return values (`tests/test_reranker_fallback.py`, `tests/test_retrieval_failure_contract.py`).
- Documentation-as-test: some tests read repository docs and assert required sections are present (`DOC_FLUXO.read_text(encoding="utf-8")` in `tests/test_turn_evidence.py`). Update these tests when the documented content changes.

## Mocking

**Framework:** `unittest.mock` (`MagicMock`, `patch`, `patch.dict`). No `pytest-mock` or `monkeypatch` pattern dominates (`monkeypatch` and `tmp_path` appear in fewer than 5 places).

**Patterns:**

Patch a function at the module where it is looked up:
```python
with patch("src.graph_analysis._get_driver", side_effect=ConnectionError("neo4j fora do ar")):
    from src.ui import build_ui
```

Mock an HTTP response with a helper factory:
```python
def fake_response(status=200, data=None, json_error=False):
    resp = MagicMock()
    resp.status_code = status
    if json_error:
        resp.json.side_effect = ValueError("json invalido")
    ...
    return resp
```

Replace a sleep to make retry/backoff tests fast. `src/retrieval/reranker.py` defines `_sleep = time.sleep` specifically so tests patch `reranker._sleep`.

Replace an unavailable third-party module before import (optional dependencies or heavy packages):
```python
sys.modules["neo4j_graphrag"] = MagicMock()
sys.modules.pop("src.embedder", None)   # force fresh import
```

Fake drivers are small hand-written classes, not MagicMock, when session behavior matters:
```python
class _DriverComFalha:
    """Driver cujo session() levanta ConnectionError (reproducao do review)."""
    def session(self):
        raise ConnectionError(DETALHE_INTERNO)
```
Other fakes in `tests/test_corpus_stats.py` track calls (`self.assertGreater(driver.sessions, 0)`).

**What to Mock:**
- Network clients and HTTP calls (`requests`, LLM and embedding providers, Cohere and ZeroEntropy endpoints).
- Neo4j driver and sessions. Tests do not require a live database.
- Optional or heavy third-party modules (`dotenv`, `neo4j_graphrag`, `gradio`) when the import is not what is under test.
- `time.sleep` (via the module's `_sleep` indirection) in retry logic.

**What NOT to Mock:**
- Pure functions in `src/retrieval/ranking.py`, `src/retrieval/entities.py`, `src/evaluation/metrics.py`, `src/config.py` parsing helpers. Test them directly with real inputs.
- The failure contract itself. Adapter tests should let real exceptions propagate into the adapter and assert the `None` / status outcome.

## Fixtures and Factories

**Test Data:**
- Inline literal values per test. Queries and expected entities are written in Portuguese, e.g., `"Artigo 10 da lei 5.728/2024 sobre pos-graduacao"`.
- Shared constants at module top: `MENSAGEM`, `DETALHE_INTERNO`, `TERMS` in `tests/test_retrieval_failure_contract.py`; `PRIMARY_URL`, `COHERE_URL` in `tests/test_reranker_fallback.py`.
- Full Python-based factories are not used. Build dicts inline with the same keys as production chunks (`"id"`, `"texto"`, `"score"`, `"source"`, `"norma_tipo"`, `"norma_id"`).

**Location:**
- No fixtures directory. Test data is inside each test module. Large evaluation data lives under `data/eval/` and is not used as test input.

## Coverage

**Requirements:** None enforced. No coverage threshold or coverage tool in CI.

**View Coverage:**
```bash
PYTHONPATH=src python -m pytest tests/ --cov=src --cov-report=term-missing   # requires pytest-cov, not installed in CI
```

## Test Types

**Unit Tests:**
- Majority of the suite. Pure logic (entity extraction, ranking, dedup, config parsing, metrics) and adapter failure behavior with mocks.
- Example: `tests/test_hybrid_retriever.py`, `tests/test_evaluation_metrics.py`, `tests/test_llm_factory.py`.

**Integration Tests:**
- Present but skipped by default. `tests/test_vector_retriever.py` uses a module-level `pytestmark = pytest.mark.skip(reason=...)` because it needs an authenticated Neo4j and a local Ollama. Run it manually with infrastructure up (`python -m pytest tests/test_vector_retriever.py -v -s`).
- Conditional skips for optional packages: `@unittest.skipUnless(importlib.util.find_spec("gradio") is not None, "...")` in `tests/test_corpus_stats.py`. Use this pattern for tests that need an optional dependency.

**E2E Tests:**
- Not in `tests/`. End-to-end ablation and smoke runs are scripts: `scripts/smoke_e2e.py`, `scripts/smoke_test_retrieval.py`, `scripts/run_e2e_ablation.py`, `scripts/run_retrieval_eval.py`. They need live services and are not run in CI.

## Common Patterns

**Async Testing:**
- Not used. The codebase is synchronous (threads via `threading`, not `asyncio`). Do not add async tests unless the production code becomes async.

**Error Testing:**
```python
# Expected exception
with self.assertRaises(LLMFactoryError):
    get_llm(...)

# Adapter failure becomes a marked outcome, not an empty list
driver = _DriverComFalha()
result = hybrid._vector_search(driver, "idx", [0.1, 0.2], top_k=5)
self.assertIsNone(result)

# Retry is limited and transient-only
self.assertEqual(provider.calls, 3)
```

**Config-driven tests:**
```python
with clean_env(ZEROENTROPY_API_KEY="k"):
    rr = ZeroEntropyReranker.from_env()
    self.assertEqual(rr.max_attempts, 3)
```

## Writing New Tests

1. Add the file as `tests/test_<area>.py` and reuse the module preamble (environment `setdefault` plus `sys.path` for `src`).
2. Use `unittest.TestCase`, one class per subject, with a Portuguese docstring per class and per test.
3. Mock the Neo4j driver, HTTP clients, and LLM providers. Patch `time.sleep` or `module._sleep` for backoff.
4. Isolate environment variables with `patch.dict(os.environ, ..., clear=True)` when the code reads config.
5. Assert on status constants and `None` vs `[]` distinctions for retrieval results.
6. Run `PYTHONPATH=src python -m pytest tests/ -q` locally before pushing; CI runs the full suite on every PR.

---

*Testing analysis: 2026-11-27*
