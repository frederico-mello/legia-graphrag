# Spec: norma-relationships

## Purpose

Capacidade de criar relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS) a partir de citações extraídas do texto de cada Norma. Resolve identificadores humanos (ex: `"Resolução 74/1983"`) para IDs reais do OpenSearch (ex: `"106341"`) via lookup reverso construído a partir do primeiro chunk de cada norma Legislação.

## Requirements

### Requirement: Reverse lookup from Legislação identity headers
The system SHALL build a reverse lookup table mapping `(tipo, numero, ano) → id_norma` from the first chunk (split=0) of each Norma node, using only documents that are Legislação (i.e., the chunk text begins with a parseable norm header and the metadata has no `noticia` flag).

#### Scenario: Lookup entry created from long-format header
- **WHEN** a Norma has a first chunk whose text begins with `"RESOLUÇÃO UNESP Nº 80, DE 23 DE JULHO DE 2003"`
- **THEN** the lookup contains the entry `("resolucao", "80", 2003) → <id_norma>` where `<id_norma>` is the Norma's identifier

#### Scenario: Notícia documents excluded from lookup
- **WHEN** a Norma has metadata with `noticia: "true"` or `idDocumento` prefixed with `not-`
- **THEN** no entry is added to the reverse lookup for that document

#### Scenario: Numeros with leading zeros normalised
- **WHEN** a Norma header says `"RESOLUÇÃO Nº 09, DE ..."` (numero with leading zero)
- **THEN** the lookup key uses `numero = "9"` (leading zeros stripped)

### Requirement: Regex extraction captures norm type
The system SHALL extract both the norm type and the number/year from references like `"altera a Lei 10.261/1968"`. Type capture is mandatory for downstream resolution.

#### Scenario: ALTERA pattern captures tipo and numero
- **WHEN** the input text contains `"altera a Resolução 74/1983"`
- **THEN** the extraction returns a tuple `("Resolução", "74/1983")` (or its canonical form)

#### Scenario: REVOGA pattern captures tipo and numero
- **WHEN** the input text contains `"revoga a Lei 10.261/1968"`
- **THEN** the extraction returns a tuple `("Lei", "10.261/1968")`

### Requirement: Citations resolved to real Norma ids before MERGE
The system SHALL resolve each extracted reference `(tipo, numero_raw)` against the reverse lookup before creating any relationship in Neo4j.

#### Scenario: Resolved citation creates real relationship
- **WHEN** a Norma references `"altera a Resolução 74/1983"` and the lookup contains `("resolucao", "74", 1983) → "106341"`
- **THEN** a single `(n1:Norma {id_norma: <source>})-[:ALTERA]->(n2:Norma {id_norma: "106341"})` relationship is created

#### Scenario: Unresolved citation is skipped without phantom node
- **WHEN** a Norma references a citation not present in the lookup
- **THEN** no Norma node is created for that citation and no relationship is created
- **AND** the skip is counted in pipeline statistics

#### Scenario: Type normalisation bridges regex output and lookup keys
- **WHEN** the regex captures tipo `"Resolução"` (with accent, capitalised) and the lookup key is `"resolucao"`
- **THEN** the resolution finds the entry (NFKD + lowercase normalisation)

### Requirement: Canonical id fallback preserved
The system SHALL preserve the existing fallback that accepts numeric ids and `pag-*` ids, so that direct numeric references still work without lookup.

#### Scenario: Numeric id passes through without lookup
- **WHEN** a Norma references an id like `"106298"` directly
- **THEN** the relationship is created against the Norma with that id, regardless of lookup state

#### Scenario: pag-prefixed id passes through without lookup
- **WHEN** a Norma references an id like `"pag-6550"`
- **THEN** the relationship is created against that Norma node

### Requirement: Pipeline statistics distinguish resolution paths
The system SHALL report separate counters for: `resolved_via_lookup`, `fallback_canonical`, and `unresolved_skipped`, so operators can audit coverage.

#### Scenario: Statistics report shows three counters
- **WHEN** the relationship pipeline finishes
- **THEN** the printed stats show three distinct counts per relationship type (ALTERA, REVOGA, SUPERSEEDS)
