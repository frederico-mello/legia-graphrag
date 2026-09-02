---
type: Testing
title: "Testing Guidance"
description: "Test layout, focused suites, behavioral coverage, and validation commands for Legia GraphRAG unit and evaluation tests."
tags: [testing, validation, unit-tests, evaluation]
openwiki:
  roles: [testing, delivery]
  change_kinds: [public-api, lifecycle]
  source_paths: [tests/test_hybrid_retriever.py, tests/test_agent.py, tests/test_evaluation_metrics.py, tests/test_llm_factory.py, tests/test_embedder_config.py, tests/test_ui.py, tests/test_vector_retriever.py]
  symbols: [extract_entities, rerank_hybrid, normalize_min_max, create_retrieval_agent, run_retrieval_agent, LLMFactory, Citation, compute_metrics]
  invariants: ["Unit tests run without Neo4j, Ollama, or LLM services; heavy integration tests require live services.", "tests/test_agent.py validates the agent public contract by AST parsing, so it runs without langgraph installed.", "tests/test_vector_retriever.py is a live integration probe, not an automated assertion suite."]
  validation_commands: ["python -m pytest tests/ -q", "python -m pytest tests/test_hybrid_retriever.py -q", "python -m pytest tests/test_evaluation_metrics.py -q"]
---

# Testing Guidance

Unit tests live in `tests/` and use `unittest.TestCase`. They are designed to run without live Neo4j, Ollama, or LLM services (mocks and AST parsing where needed). A single file, `tests/test_vector_retriever.py`, is a live integration probe against a running Neo4j + Ollama stack.

## Test layout

| File | What it covers | Style |
|------|----------------|-------|
| `tests/test_hybrid_retriever.py` | Entity extraction, year/semantic token extraction, min-max normalization, hybrid rerank, effective weights, chunk merge, scoring, graph chunk extraction, relation weights | Pure unit (no live services) |
| `tests/test_agent.py` | Public contract of `create_retrieval_agent` / `run_retrieval_agent` | AST-based; no langgraph/neo4j import needed |
| `tests/test_evaluation_metrics.py` | Citation parsing, ground-truth parsing, F1/precision/recall computation, dedup, end-to-end | Pure unit |
| `tests/test_llm_factory.py` | `LLMFactory` provider registry, init kwargs for inception/maritaca/openrouter, `get_llm` env-key detection | Mocked (`patch`) |
| `tests/test_embedder_config.py` | Embedding dimensions and embedder config | Mocked env / module reload |
| `tests/test_ui.py` | `SearchSource` normalization, Gradio item conversion, chat-history formatting | Pure unit |
| `tests/test_vector_retriever.py` | Live `VectorRetriever` probe against Neo4j | **Integration** — requires services |

## Behavioral coverage

### Retrieval (`tests/test_hybrid_retriever.py`)

| Suite | Behavior / invariant exercised |
|-------|--------------------------------|
| `TestExtractEntities` | Article, norm, theme, acronym extraction from Portuguese queries |
| `TestExtractYearTokens` | 2-digit / 4-digit year token extraction |
| `TestExtractSemanticTermsYears` | Semantic term extraction with year handling |
| `TestNormalizeMinMax` | Min-max normalization across vector/graph score sets |
| `TestRerankHybrid` | Hybrid rerank ordering, dedup, top_k truncation |
| `TestComputeEffectiveWeights` | alpha/beta edge cases when one source is empty |
| `TestMergeChunks` | Vector + graph chunk merge by id |
| `TestApplyHybridScores` | `hybrid_score = (α·vector + β·graph) · NORMA_TIPO_BOOST` |
| `TestExtractChunksFromGraph` | Chunk extraction from graph result dicts |
| `TestCalculateGraphScore` | Per-node graph score aggregation via `RELATION_WEIGHTS` |
| `TestHybridRetrieveIntegration` | Integration of `hybrid_retrieve` (mocked driver) |
| `TestRelationWeights` | `RELATION_WEIGHTS` constants match schema |

### LangGraph agent (`tests/test_agent.py`)

`TestCreateRetrievalAgentContract` validates, via AST parsing of `src/retrieval/agent.py`, that `create_retrieval_agent` takes zero arguments (runtime config injected via `RetrievalState`) and `run_retrieval_agent` accepts `driver` and `embedder` with optional params preserved. This lets the contract hold even when `langgraph` is not installed.

### Evaluation metrics (`tests/test_evaluation_metrics.py`)

| Suite | Behavior |
|-------|----------|
| `TestParseCitations` | Short-form / long-form / inheritance / special-case (`Estatuto`, `Regimento`) citation parsing |
| `TestDocCitations` | Document-level citation handling |
| `TestParseGroundTruth` | CSV ground-truth parsing (single, multiple, mixed, empty) |
| `TestComputeMetrics` | Precision/recall/F1: perfect, no overlap, partial, empty retrieved/expected |
| `TestEvaluateCitations` | End-to-end citation set matching; implicit citations ignored |

### LLM factory (`tests/test_llm_factory.py`)

`TestLLMFactoryProviders` checks the provider registry includes `inception` and `maritaca` with correct default base URLs. `TestLLMFactoryBuildInitKwargs` asserts essential kwargs and structural parity between inception and openrouter. `TestLLMFactoryCreate` (mocked) verifies `create` passes kwargs correctly. `TestGetLLMInceptionKey` / `TestGetLLMMaritacaKey` verify env-key detection and explicit-key override semantics.

### UI (`tests/test_ui.py`)

`TestNormalizeSources` covers `SearchSource.from_string` fallback/partial matching for `legislacao` / `noticias`. `TestConvertGradioItem` covers dict, tuple, and list history conversion. `TestFormatarHistoricoGradio` covers mixed-format history and unknown-item skipping.

## Validation commands

```bash
# All unit tests (quiet)
python -m pytest tests/ -q

# Focused suites
python -m pytest tests/test_hybrid_retriever.py -q          # retrieval
python -m pytest tests/test_evaluation_metrics.py -q        # citation F1
python -m pytest tests/test_llm_factory.py -q               # LLM providers
python -m pytest tests/test_agent.py -q                     # agent contract
python -m pytest tests/test_embedder_config.py -q           # embedder config
python -m pytest tests/test_ui.py -q                        # UI helpers

# Single class/case
python -m pytest tests/test_hybrid_retriever.py::TestRerankHybrid -q
```

`-q` suppresses successful per-test output while preserving full failure diagnostics.

## Live / integration checks (conditional)

These require running services and are **not** part of the default unit run:

| Check | Condition | Command |
|-------|-----------|---------|
| `tests/test_vector_retriever.py` | Neo4j + Ollama running, `.env` configured | `python tests/test_vector_retriever.py` |
| Evaluation smoke | Neo4j + LLM provider + populated graph | `python scripts/run_evaluation.py --smoke` |
| Retrieval-only smoke | Neo4j + Ollama, `data/eval/norma_lookup.json` built | `python scripts/run_retrieval_eval.py --smoke` |

See [Evaluation](evaluation.md) for the harness and [Operations](operations.md) for service setup.

## When to consult this page

- Adding a new retrieval behavior (find the matching `Test*` suite).
- Validating a change to citation parsing or F1 computation.
- Verifying the LangGraph agent's public contract after refactoring.
- Adding a new LLM provider (extend `TestLLMFactory*`).

## Change recipes

### Add a retrieval unit test

1. Identify the owning suite in `tests/test_hybrid_retriever.py` (e.g. `TestRerankHybrid` for scoring changes).
2. Add a `test_*` method asserting the invariant; avoid live services — mock the driver where needed.
3. Validate: `python -m pytest tests/test_hybrid_retriever.py::<Suite> -q`.

### Extend the agent contract

1. `tests/test_agent.py` uses AST parsing; update the assertion if the public signature of `create_retrieval_agent` / `run_retrieval_agent` changes.
2. The contract intentionally has no runtime deps; do not add imports that require `langgraph` or `neo4j` to this file.

### Add a citation parser case

1. Add a `test_*` to the matching suite in `tests/test_evaluation_metrics.py` (`TestParseCitations` for parsing, `TestComputeMetrics` for scoring).
2. Validate: `python -m pytest tests/test_evaluation_metrics.py -q`.
