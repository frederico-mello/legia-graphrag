## ADDED Requirements

### Requirement: Graph metadata instrumentation in evaluation runner
The runner SHALL capture real graph behavior metrics from the retrieval pipeline instead of relying on string matching against `context_raw` formatting.

#### Scenario: Cypher agent metrics captured
- **WHEN** the graph mode or hybrid mode is executed
- **THEN** the runner captures from the pipeline return: list of entities detected by `identify_entity_type`, list of tools selected by the cypher agent LLM, count of norms returned by each tool, total chunks returned
- **AND** these metrics are serialized into `output.graph_metadata` in each run JSON

#### Scenario: Retrieval-level metrics captured
- **WHEN** any mode is executed via `hybrid_retrieve`
- **THEN** the runner captures: number of vector results, number of graph results, subgraph density (edges / nodes² for nodes touched), latency breakdown (vector_ms, graph_ms, merge_ms)
- **AND** these metrics are serialized into `output.graph_metadata` in each run JSON

#### Scenario: Graph metadata available for post-hoc analysis
- **GIVEN** the serialized `graph_metadata` in run JSONs
- **WHEN** the report generator processes evaluation results
- **THEN** it can compute: correlation between `tools_executed` count and F1, correlation between `subgraph_density` and F1, distribution of entity types detected
- **AND** these aggregates are included in the primary report table

### Requirement: End-to-end ablation with LLM (Curva 2)
The system SHALL support running the full query pipeline (retrieval + LLM answer generation) for 6 alpha values over the in-scope dataset, producing F1-answer metrics comparable to the existing retrieval-only ablation (Curva 1).

#### Scenario: Six-point alpha sweep with LLM
- **WHEN** the user requests end-to-end ablation
- **THEN** the system executes each in-scope question under α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} with β = 1 − α
- **AND** for each run, invokes the LLM to generate an answer from the retrieved context
- **AND** extracts citations from the LLM answer for comparison with ground truth
- **AND** persists results with mode label `"end-to-end"` or equivalent

#### Scenario: Dual F1-vs-α curves
- **GIVEN** both the retrieval-only ablation results (Curva 1) and the end-to-end ablation results (Curva 2)
- **WHEN** the report is generated
- **THEN** it produces a dual-line plot: Curva 1 (F1-retrieval vs α) and Curva 2 (F1-answer vs α) on the same axes
- **AND** the gap between curves is interpreted as "LLM aproveitamento gap" in the report discussion

#### Scenario: Consistency with existing modes
- **WHEN** the end-to-end ablation is executed
- **THEN** the α=1.0, β=0.0 run is equivalent to the `vector` mode, α=0.6, β=0.4 is equivalent to `hybrid`, and α=0.0, β=1.0 is equivalent to `graph`
- **AND** results from all 6 alphas are stored with the same JSON schema as existing evaluation runs for unified reporting
