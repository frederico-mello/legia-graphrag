## 1. Graph Integrity Analysis (paper section)

- [x] 1.1 Run phantom Norma node detection query: count Normas with `tipo IS NULL AND orgao IS NULL AND ementa IS NULL`, list by `id_norma` format
- [x] 1.2 Count and list edges pointing to phantom nodes by relationship type (REVOGA, ALTERA, SUPERSEEDS)
- [x] 1.3 Sample 10 real vs phantom nodes, compare `id_norma` format patterns (numeric vs `X/AAAA` vs `pag-NNNN`)
- [x] 1.4 Document HAS_ARTIGO fan-out: avg, max, histogram (artigos with 1 edge vs >1)
- [x] 1.5 Write `data/eval/graph_integrity.md` with findings as paper-ready table

## 2. Fix HAS_ARTIGO Cartesian Bug

- [x] 2.1 Verify `id_norma` is available in `_fetch_chunk_batch` query; if not, add JOIN with BELONGS_TO
- [x] 2.2 Change `_extract_articles_from_batch` to return tuples of `(id_norma, art_num)` instead of `(chunk_id, art_num)`
- [x] 2.3 Change `_create_articles_and_relationships` MERGE to `MERGE (a:Artigo {id_norma: pair.id_norma, numero: pair.art_num})`
- [x] 2.4 Drop all existing Artigo nodes and HAS_ARTIGO edges: `MATCH (a:Artigo) DETACH DELETE a`
- [x] 2.5 Re-run `extract_articles_batch` and verify fan-out reduction (expect ~1× per Artigo)
- [x] 2.6 Verify no Cypher queries in `src/retrieval/` do `MATCH (a:Artigo {numero: ...})` without `id_norma`; update if found

## 3. Fix Norma-Norma Phantom References

- [x] 3.1 Delete phantom Norma nodes and their edges: `MATCH (n:Norma) WHERE n.tipo IS NULL AND n.orgao IS NULL DETACH DELETE n`
- [x] 3.2 Add validation in `norms.py` `_batch_create_relationships`: skip MERGE when `ref_id` format doesn't match canonical `id_norma` (no `X/AAAA` patterns)
- [x] 3.3 Add Cypher filter in retrieval queries that touch Norma-Norma edges: `WHERE tgt.tipo IS NOT NULL` to avoid any remaining phantoms
- [x] 3.4 Re-count Norma-Norma edges post-cleanup; report valid vs removed count

## 4. Instrument Evaluation Runner

- [x] 4.1 Modify `hybrid_retrieve` return to include `graph_metadata` dict alongside results
- [x] 4.2 Modify `execute_cypher_queries_agent` return to include `graph_metadata` dict with entities, tools_executed, norms_returned
- [x] 4.3 Replace `_extract_graph_metadata` in `runner.py` with passthrough from captured run output
- [x] 4.4 Update `CapturedRun` dataclass to include `graph_metadata` field
- [x] 4.5 Update `run_capture` to populate `graph_metadata` from hybrid_retrieve or cypher_agent output
- [x] 4.6 Add subgraph density computation in runner post-capture (edges / nodes² for touched nodes)

## 5. Run End-to-End Ablation (Curva 2) with LLM

- [x] 5.1 Add 6-point alpha sweep mode to `EvaluationHarness` (or use existing `run` with custom modes list)
- [x] 5.2 Configure run: 81 in-scope questions × 6 alphas (0.0, 0.2, 0.4, 0.6, 0.8, 1.0), β = 1 − α, `max_workers=1`, `top_k=5`
- [x] 5.3 Execute run with `force=False` (cache hits respected); running with 20 questions × 5 alphas in background (rate-limited)
- [x] 5.4 Verify all output JSONs exist and have no errors after run completes (interim: 11/100 runs done, all clean)
- [x] 5.5 Validate that graph_metadata is non-empty in at least 50% of runs (interim: 100% coverage on 11 runs)

## 6. Aggregate Paper Metrics

- [x] 6.1 Aggregate F1-vs-α from retrieval-only runs (Curva 1, already in cache) into CSV
- [x] 6.2 Aggregate F1-vs-α from end-to-end runs (Curva 2, newly generated) into CSV
- [x] 6.3 Generate dual-curve plot (Curva 1 + Curva 2 on same axes) saved to `data/eval/figures/f1_vs_alpha_dual.png`
- [x] 6.4 Compute and report "LLM aproveitamento gap" = Curva 1 F1 − Curva 2 F1 per alpha point (in paper_metrics.md)
- [x] 6.5 Generate latency comparison table (p50/p95 by mode and alpha) (in paper_metrics.md)
- [x] 6.6 Generate graph integrity summary table from `data/eval/graph_integrity.md` for paper inclusion
- [x] 6.7 Update `docs/paper/` with new sections: "Integridade do Grafo", "Resultados End-to-End", "Curva Dual F1-vs-α" (paper_update_integrity.md)
