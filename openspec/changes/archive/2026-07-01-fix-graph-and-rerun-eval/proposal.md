## Why

O paper da disciplina (apresentação 1/jul/2026) está vulnerável à crítica "você não testou GraphRAG: testou um grafo vazio e corrompido". Dados confirmam: 99,5% das 185 arestas Norma-Norma apontam para nós fantasma (MERGE com formato de chave incorreto), o bug cartesiano HAS_ARTIGO produz fan-out de 197× por Artigo, e `graph_metadata` está vazio em 100% das runs; a avaliação não registrou o que o grafo efetivamente fez. A curva F1-vs-α existe no modo retrieval-only (sem LLM) mas não no modo end-to-end (com LLM), impedindo a conclusão "GraphRAG não ajuda o sistema".

Esta change corrige os bugs estruturais mensuráveis, instrumenta a avaliação para capturar o comportamento real do grafo, e re-executa a avaliação completa (81 perguntas × 6 alphas com LLM) para produzir dados defensáveis.

## What Changes

- **FIX** Bug cartesiano HAS_ARTIGO: nós `Artigo` passam de identidade global (`{numero}`) para identidade composta por Norma (`(c:Chunk)-[:HAS_ARTIGO]->(a:Artigo {id_norma, numero})`), reduzindo fan-out de ~197× para ~1×
- **FIX** Referências Norma-Norma fantasma: `norms.py` MERGE cria nós fantasma com formato `X/AAAA` que não corresponde ao `id_norma` canônico (OpenSearch _id). Aplica filtro de integridade no retrieval e documenta o bug como análise de integridade
- **NEW** Instrumentação do `runner.py`: captura real de `graph_metadata` (tools selecionadas pelo cypher_agent, entidades detectadas, normas retornadas, densidade do subgrafo tocado) em vez de parsing de strings inexistentes no `context_raw`
- **NEW** Ablação end-to-end com LLM: 81 perguntas in-scope × 6 valores de α (0.0–1.0) via `query_hybrid_graphrag`, gerando Curva 2 (F1-answer vs α) comparável à Curva 1 (F1-retrieval vs α) já existente
- **NEW** Relatório de integridade do grafo: phantom node count (% de arestas inválidas), cartesian bug quantification (fan-out médio por Artigo), formato de chave mismatch; entra como seção do paper
- **MODIFY** `retrieval-evaluation` spec: adiciona requirement de instrumentação de graph_metadata e modo de ablação end-to-end com LLM
- **MODIFY** `graph-analysis` spec: adiciona requirement de análise de integridade referencial (fantasma detection, cartesian bug quantification)

## Capabilities

### New Capabilities
<!-- Nenhuma: todas as mudanças são extensões de capabilities existentes -->

### Modified Capabilities
- `retrieval-evaluation`: adiciona instrumentação de graph_metadata real (não string matching) e modo de ablação com LLM (Curva 2 end-to-end)
- `graph-analysis`: adiciona análise de integridade referencial (phantom node detection, cartesian fan-out quantification, formato de chave mismatch)

## Impact

- `src/enrich/articles.py`: alteração do MERGE de Artigo para identidade composta (id_norma + numero)
- `src/enrich/norms.py`: adição de validação de formato de id_norma antes do MERGE + logging de mismatches
- `src/evaluation/runner.py`: substituição de `_extract_graph_metadata` por captura real via `graph_metadata` do pipeline
- `src/retrieval/cypher_agent/agent.py`: exposição de métricas internas (tools executadas, normas retornadas) para consumo pelo runner
- `src/retrieval/hybrid.py`: exposição de `graph_metadata` como parte do retorno de `hybrid_retrieve`
- `data/eval/results/`: novos 486 arquivos JSON (81 perguntas × 6 alphas) com metadados reais
- `data/eval/figures/`: novos gráficos (curva F1-answer vs α, gap retrieval-answer, heatmap integridade)
- `docs/paper/`: nova seção "Integridade do Grafo" com tabela de phantom nodes e cartesian bug
- **Dependência**: Neo4j rodando localmente (não adiciona novas dependências Python)
- **Risco**: re-run com LLM (81 × 6 = 486 chamadas) pode levar 4–8h com outliers do cypher_agent
