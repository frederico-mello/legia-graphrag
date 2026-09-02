---
type: Reference
title: "Evaluation and Graph Analysis"
description: "Empirical evaluation harness for citation F1 across retrieval modes, graph analysis toolkit, CLI entry points, and the annotated dataset."
tags: [evaluation, metrics, graph-analysis, ablation]
openwiki:
  roles: [testing, domain, operations]
  change_kinds: [public-api]
  source_paths: [src/evaluation/harness.py, src/evaluation/cache.py, src/evaluation/metrics.py, src/evaluation/runner.py, src/evaluation/report.py, src/graph_analysis/]
  symbols: [EvaluationHarness, RunConfig, config_hash, compute_metrics, CacheStore, collect_basic_stats]
  invariants: ["Cache key is SHA-256 of (normalized question, alpha, beta, top_k, llm_model, prompt_version, mode, replica); seed excluded.", "Retrieval-only eval maps chunks to norms via data/eval/norma_lookup.json and requires build_norma_lookup.py first.", "Graph analysis falls back from Neo4j GDS to networkx on Community Edition."]
  validation_commands: ["python -m pytest tests/test_evaluation_metrics.py -q", "python scripts/run_evaluation.py --smoke", "python scripts/run_retrieval_eval.py --smoke"]
---

# Evaluation and Graph Analysis

The repository contains an empirical evaluation harness for measuring citation-level precision / recall / F1 across retrieval modes, plus a graph-analysis toolkit for topology, centrality, and community detection.

## Evaluation Harness

**Source**: `src/evaluation/`

| Module | File | Purpose |
|--------|------|---------|
| Cache | `cache.py` | Deterministic run cache keyed by SHA-256 of (query, mode, α, replica). Eliminates re-runningexpensive LLM calls when only metrics or reports change. |
| Metrics | `metrics.py` | Regex citation parser, normalizer, and F1 scorer. Recognizes canonical norm types (Res, Por, Delib, Decreto, Lei, etc.) with short-form, long-form, and inheritance patterns. |
| Runner | `runner.py` | Wraps `query_hybrid_graphrag` and `query_graph_graphrag`, captures latencies and errors. |
| Harness | `harness.py` | Orchestrates dataset × configuration × replica iteration with parallel workers and rate limiting. Supports smoke, full, and ablation runs. |
| Report | `report.py` | Aggregates results into CSV, Markdown tables, and matplotlib figures (F1-vs-α, recall-vs-precision, heatmaps). |

### CLI Entry Points

```bash
# Smoke test — 3 questions × 3 modes × 1 replica (9 runs, ~10 min)
python scripts/run_evaluation.py --smoke

# Full evaluation — all in-scope questions × 3 replicas × ablation alphas
python scripts/run_evaluation.py --full

# Regenerate reports from cached results (no LLM calls)
python scripts/run_evaluation.py --report-only

# Retrieval-only evaluation (no LLM, ~5 min for 54 Q × 6 alphas)
python scripts/run_retrieval_eval.py
python scripts/run_retrieval_eval.py --smoke
python scripts/run_retrieval_eval.py --report
```

Outputs land under `data/eval/results/` (individual `.json` per run) and `data/eval/figures/` (PNG plots). `data/eval/results/results.csv` contains one row per run; `results.md` contains the aggregated primary table.

### Citation Parsing Strategy

`src/evaluation/metrics.py` implements a tiered regex parser:

1. **Short-form** — "Res 9/2024", "Por 50/24"
2. **Long-form** — "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982" (NFKD-normalized)
3. **Inheritance** — "Res 132/24, 72/22, 55/21" (type from first mention propagates to bare numbers)
4. **Special cases** — "Estatuto" and "Regimento" matched by keyword substring

Each citation is normalized to a canonical tuple `(tipo, número, ano)`. Year ambiguity (2-digit) is resolved with a 1990–2099 window. F1 is computed via set overlap between parsed citations and the ground-truth `Embasamento` column.

### Dataset

`data/raw/testes-rag.csv` (127 questions; `data/raw/testes-rag-annotated.csv` adds `categoria`, `tipo`, `in_scope` columns). The harness default dataset path is `data/raw/testes-rag.csv`; 54 questions are in-scope (categoria=legislacao):
- `Pergunta` — Portuguese question
- `Resposta Certa` — Expected answer summary
- `Embasamento` — Comma-separated canonical citations (ground truth)
- `categoria` — Domain tag (e.g. "ensino", "pesquisa")
- `in_scope` — Computed by harness; excludes Wikipedia / portal questions and rows with missing embasamento

See [Testing](testing.md) for the unit tests that validate citation parsing and metrics.

## Graph Analysis Toolkit

**Source**: `src/graph_analysis/`

| Module | File | Purpose |
|--------|------|---------|
| Topology | `topology.py` | Node/relationship counts, density, weakly connected components, degree distribution. |
| Centrality | `centrality.py` | Degree, betweenness, closeness, eigenvector centrality on the normative subgraph. |
| Communities | `communities.py` | Louvain and label-propagation community detection (GDS or networkx fallback). |
| Export | `export.py` | Neo4j → networkx MultiDiGraph for offline algorithm analysis. |

### CLI

```bash
python scripts/analyze_graph.py topology    # Basic stats → data/eval/graph_stats.json
python scripts/analyze_graph.py centrality  # Rank influential norms
python scripts/analyze_graph.py communities # Community partition
python scripts/analyze_graph.py full        # All of the above
```

### Export Strategy (GDS Fallback)

Neo4j Community Edition lacks the GDS plugin, so `export.py` streams the normative subgraph (`Norma` + `REVOGA|ALTERA|SUPERSEEDS|RELATED_TO|REGULAMENTA|APLICA_A`) into a `networkx.MultiDiGraph`. This enables:

- Network-level metrics (density, clustering, path lengths)
- Centrality algorithms without GDS
- Community detection with `networkx`/`python-louvain`

## Change Notes

- **Evaluation module added** (`graphrag-paper-evaluation` change). Includes harness, metrics, runner, cache, and report generation.
- **Retrieval-only eval added** (`fast-retrieval-eval` change). Zero-LLM evaluation for rapid α ablation.
- **Graph analysis module added** (`graphrag-paper-evaluation` change). Topology, centrality, communities, and Neo4j → networkx export.
- **New dependencies**: `matplotlib`, `networkx`, `scipy`, `pandas` (see `requirements.txt`).
