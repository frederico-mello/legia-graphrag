# hybrid-retrieval Specification

## Purpose
Contrato de comportamento da camada de candidatos da consulta híbrida: busca vetorial (+ full-text e enriquecimento de metadata) fornecida pelo pacote oficial `neo4j-graphrag` (`HybridCypherRetriever`), com switch de rollback para a implementação custom e preservação da fusão α/β existente.

## Requirements

### Requirement: Backend de candidatos vetoriais via pacote oficial
O sistema SHALL obter candidatos vetoriais (e, quando disponível, full-text) através do `HybridCypherRetriever` do pacote `neo4j-graphrag` 1.19.x, convertendo os resultados para o formato de chunk consumido pelo pipeline (texto, id, score, metadata de norma/artigo).

#### Scenario: Consulta híbrida com backend graphrag
- **WHEN** a variável `HYBRID_RETRIEVER_BACKEND` vale `graphrag` e uma consulta é submetida
- **THEN** a perna vetorial retorna candidatos via `HybridCypherRetriever` (vetor + full-text do índice `chunk_content_fulltext` (configurável via `FULLTEXT_INDEX_NAME`), `retrieval_query` de metadata)
- **AND** cada candidato contém `texto`, `id`, `score` e metadata no formato que `rerank_hybrid` consome, sem alteração da fusão α/β

#### Scenario: Índice full-text ausente
- **GIVEN** o índice full-text exigido pelo retriever não existe no server
- **WHEN** o backend `graphrag` é acionado
- **THEN** o sistema degrada para busca vetorial pura com warning no log
- **AND** não interrompe a consulta nem altera o contrato de saída

### Requirement: Fusão α/β permanece custom
O sistema SHALL continuar combinando candidatos vetoriais e de grafo exclusivamente via `rerank_hybrid` (pesos α/β default 0.6/0.4, boost de autoridade por tipo de norma, deduplicação), sem adotar o ranker LINEAR do pacote oficial.

#### Scenario: Pesos default preservados
- **WHEN** qualquer backend de candidatos é usado
- **THEN** a fusão aplica `DEFAULT_ALPHA=0.6` e `DEFAULT_BETA=0.4` salvo override explícito
- **AND** o score híbrido, o boost de autoridade e a deduplicação por conteúdo comportam-se como na implementação custom atual

### Requirement: Switch de rollback entre backends
O sistema SHALL expor a variável `HYBRID_RETRIEVER_BACKEND=custom|graphrag` para selecionar a implementação da perna vetorial, permitindo rollback sem rebuild de índice nem mudança de código.

#### Scenario: Rollback instantâneo
- **WHEN** `HYBRID_RETRIEVER_BACKEND=custom` é configurado
- **THEN** o sistema usa a busca vetorial Cypher ad-hoc atual, sem importar o pacote oficial no caminho de consulta
- **AND** os formatos de saída dos dois backends são idênticos (mesmas chaves e semântica de score)

### Requirement: Compatibilidade do embedder
O sistema SHALL expor o embedder local (Ollama, bge-m3, 1024d) ao pacote oficial através de um adapter que produz vetores idênticos aos do caminho atual para o mesmo texto.

#### Scenario: Vetor idêntico entre caminhos
- **WHEN** o mesmo texto é embedado pelo adapter do pacote e pelo caminho atual
- **THEN** os vetores têm 1024 dimensões e são numericamente idênticos
- **AND** uma falha do adapter aborta a consulta com erro explícito, sem fallback silencioso para outro modelo

### Requirement: Índice vetorial declarado explicitamente
O sistema SHALL criar/verificar o índice vetorial com `dimensions=1024` e `similarity_function='cosine'`, sem fallback que adivinhe dimensões.

#### Scenario: Verificação de dimensões no bootstrap
- **WHEN** o índice vetorial já existe no server
- **THEN** o sistema confirma 1024 dimensões e cosine antes de prosseguir
- **AND** se as configurações divergirem, aborta com mensagem clara indicando recriação manual (não recria o índice automaticamente)
