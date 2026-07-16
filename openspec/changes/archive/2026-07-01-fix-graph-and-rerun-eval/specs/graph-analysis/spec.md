## ADDED Requirements

### Requirement: Graph referential integrity analysis
The system SHALL detect and quantify structural integrity issues in the Neo4j graph that affect retrieval quality, producing a report suitable for inclusion in the academic paper.

#### Scenario: Phantom Norma node detection
- **WHEN** the integrity analysis is executed
- **THEN** the system queries for Norma nodes that lack essential properties (tipo IS NULL AND orgao IS NULL AND ementa IS NULL) — likely created by malformed MERGE operations during enrichment
- **AND** reports: count of phantom nodes, count of orphan edges pointing to phantoms (by relationship type: REVOGA, ALTERA, SUPERSEEDS), percentage of total Norma-Norma edges that are invalid
- **AND** produces a table with format: `| Metric | Value | Percentage |`

#### Scenario: Cartesian fan-out quantification (HAS_ARTIGO)
- **WHEN** the integrity analysis is executed
- **THEN** the system computes for each Artigo node: the number of incoming HAS_ARTIGO edges
- **AND** reports: average fan-out per Artigo, maximum fan-out, count of Artigos with fan-out > 1
- **AND** identifies whether Artigo identity is global (shared across all Normas) or scoped (per Norma) based on node properties present (id_norma property vs numero-only)

#### Scenario: Key format mismatch detection
- **WHEN** the integrity analysis is executed
- **THEN** the system samples 10 real Norma nodes and 10 phantom Norma nodes
- **AND** compares their `id_norma` format patterns (numeric-only vs `X/AAAA` slash-separated vs `pag-NNNN` prefix)
- **AND** reports whether the enrichment regex output format matches the canonical Norma key format

#### Scenario: Integrity report output
- **WHEN** the integrity analysis completes
- **THEN** the system saves a Markdown report at `data/eval/graph_integrity.md` containing all findings
- **AND** the report includes: summary statistics table, sample phantom nodes with their source edges, root cause analysis (which enrichment script created the corruption), and impact assessment (how many retrieval queries are affected)
