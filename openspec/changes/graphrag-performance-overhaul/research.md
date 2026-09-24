# Research — Change `graphrag-performance-overhaul`

> Fase RESEARCH do pipeline OpenSpec. Documento fora do git
> (`./.openspec-research/`, não rastreado). Sem código; apenas análise
> comparativa de opções para revisão de desempenho e aderência a melhores
> práticas de GraphRAG.

## 1. Estado atual do software (mapa rápido)

| Camada | Implementação atual | Observação de desempenho |
|---|---|---|
| Migração OpenSearch → Neo4j | `scripts/migrate_opensearch_to_neo4j.py` (≈80 KB) | Pipeline producer-consumer assíncrono; `UNWIND` em batch adaptativo (500→1000); `ThreadPoolExecutor` 4–8 workers; cache LRU `bge-m3` 50k. Já bem otimizado, mas rebuild inicial segue lento (~horas). |
| Enriquecimento (temas, artigos, conceitos, keywords, full-text) | `src/enrich/*` e `src/semantic/*` | LLM em loop por item — alto custo de tokens, sem cache persistente de enriquecimento. |
| Embeddings | `src/embedder.py` — Ollama local (`bge-m3`, 1024d) | LRU 50k; ThreadPool 20; sub-batch 100; probe Ollama 5s. |
| Armazenamento | Neo4j 5.x Community (sem GDS — ADR-003) | ~284k nós / ~459k rels; índice vetorial HNSW nativo; sem quantização; sem PageRank nativo. |
| Retrieval híbrido | `src/retrieval/hybrid.py` + LCEL pipeline | `α/β` (0.6/0.4); vector + Cypher patterns; rerank Zerank-2 via REST externo. |
| Avaliação | 54 perguntas anotadas; F1 de citações; latência p50/p95 | Cache determinístico por hash (boa prática). |
| Restrições | Máquina CPU-only; Ollama on-prem; sem GPU no script principal | Rejeita GDS, reranker local pesado, e embedding server GPU. |

## 2. Candidatas de pesquisa (filtradas para o stack do repo)

### 2.1. **Neo4j GraphRAG Python package (oficial)** — *recomendado*
- **Repositório / versão**: `neo4j-graphrag` 1.19.x no PyPI; pacote oficial substitui o antigo `neo4j-genai` (deprecated).
- **Licença**: Apache-2.0 (Neo4j Sweden AB).
- **Maturidade**: primeira-party, release tracking ativo, docs em `neo4j.com/docs/neo4j-graphrag-python/current`.
- **Como se encaixa**: o repo já depende dele (`requirements.txt: neo4j-graphrag>=0.2`) e usa `VectorRetriever`, `create_vector_index`, `SimpleKGPipeline`. Está subaproveitado: o código atual implementa busca híbrida ad-hoc, mas o pacote oficial expõe `HybridCypherRetriever` (vetor + full-text + retrieval query Cypher) e `ToolsRetriever` (LLM escolhe entre vector/cypher/text2cypher), com fusão rank-based (`HybridSearchRanker`) já calibrada.
- **Vantagens**:
  - Hybrid nativo: menos código custom, manutenção zero (atualizações seguem ritmo do Neo4j).
  - `Text2CypherRetriever` elimina o `execute_cypher_queries_agent` caseiro.
  - Filtros in-index via `SEARCH` clause (Neo4j ≥ 2026.01) — boost massivo quando houver filtros por `norma_tipo`, `orgao`, `id_norma`.
  - Suporta `result_formatter` para devolver `(content, metadata)` no formato que o pipeline já espera.
- **Tradeoffs**: dependência mais opinativa; nem todo pattern Cypher custom cabe em `retrieval_query`; em Neo4j < 2026.01 os filtros caem para brute-force (warning explícito).
- **Riscos**: API mudou entre 0.x e 1.x — exige bump controlado e revisão de `setup_vector_index` e `query_neo4j_graphrag`.
- **Fontes**: https://www.neo4j.com/docs/neo4j-graphrag-python/current ; https://pypi.org/project/neo4j-graphrag ; https://neo4j.com/blog/news/graphrag-python-package ; https://neo4j.com/developer/genai-ecosystem/graphrag-python .

### 2.2. **Neo4j nativo — tuning do vector index + ingest offline**
- **Versão**: Neo4j 5.x (>= 2026.01 habilita `vector.quantization.enabled` e cláusula `SEARCH`).
- **Licença**: Community Edition (grátis); o repo já está nessa (ADR-003).
- **Maturidade**: nativa, estável.
- **Como se encaixa**: substitui o caminho atual (vector index criado via `create_vector_index` sem opções) por um índice declarado explicitamente com `vector.dimensions=1024`, `vector.similarity_function='cosine'`, e — quando o servidor permitir — `vector.quantization.enabled: 'int8'` (4× redução de RAM, perda de acurácia <1% reportada). Do lado da migração, mover o caminho lento (bootstrap inicial) de `UNWIND` para `neo4j-admin database import full` lendo arquivos CSV pré-gerados em `/data/raw/`, e manter `UNWIND` apenas para o caminho incremental.
- **Vantagens**: ganho bruto de RAM e latência por consulta sem mudar o stack; `neo4j-admin import` é 5–50× mais rápido que UNWIND em cargas >100k nós.
- **Tradeoffs**: `neo4j-admin import full` exige banco vazio (não serve para reprocessamento); `neo4j-admin database import incremental` é a alternativa para atualizações, mas tem fricção operacional. Quantização int8 só em Neo4j 2026.01+.
- **Riscos**: tuning de `m` e `efConstruction` do HNSW impacta recall vs latência — exige ablação; mudar `vector.dimensions` recria o índice do zero.
- **Fontes**: https://neo4j.com/docs/cypher-manual/current/indexes/semantic-indexes/vector-indexes ; https://neo4j.com/docs/operations-manual/current/tutorial/neo4j-admin-import ; https://neo4j.com/developer/genai-ecosystem/vector-search .

### 2.3. **Re-ranker local — BGE-reranker-v2-m3 (CPU-friendly)**
- **Repositório / versão**: `BAAI/bge-reranker-v2-m3` (Hugging Face); mesma família do `bge-m3` já adotado.
- **Licença**: Apache-2.0.
- **Maturidade**: estado-da-arte em re-ranking multilíngue (multilingual XLM-RoBERTa, ~568M parâmetros).
- **Como se encaixa**: substitui o `ZeroEntropyReranker` (REST pago, latência de API, dependência externa) por uma chamada local. Modelo quantizado INT8 roda em CPU; o repositório já tem `sentence-transformers>=2.2.0` em `requirements.txt` — basta trocar o cliente REST por `SentenceTransformer("BAAI/bge-reranker-v2-m3")` atrás de uma interface `Reranker` (mantém compatibilidade com `hybrid.py:_apply_hybrid_reranking`).
- **Vantagens**: zero custo por chamada; sem dependência de rede; latência dominada por CPU (~50–150ms por par query-doc em CPU moderno, aceitável para top-20 rerank).
- **Tradeoffs**: cold start ~1–2s (carregamento do modelo na primeira chamada); uso de RAM ~1–2 GB; pode ser menor que Zerank-2 em qualidade (paper BGE reporta vantagem média em BEIR, mas não avaliado em domínio jurídico PT-BR — exige ablação).
- **Riscos**: precisa manter feature flag `RERANKER_BACKEND=local|zerank-2` para rollback; benchmark próprio antes de remover Zerank-2.
- **Fontes**: https://huggingface.co/BAAI/bge-reranker-v2-m3 ; https://arxiv.org/abs/2402.03216 .

### 2.4. **(Comparativo) Microsoft GraphRAG & LightRAG — não substituir, observar**
- **Microsoft GraphRAG** (`microsoft/graphrag`): MIT, ~35k★, **em modo manutenção** ("won't be accepting new PRs or implementing new features"); pipeline focado em community summaries + LLM. **Não cabe no repo**: o domínio jurídico brasileiro se beneficia mais de traversal Cypher direto do que de resumos de comunidade; e o overhead de LLM em indexação seria proibitivo para ~284k nós.
- **LightRAG** (`HKUDS/LightRAG`): MIT, ~40k★, EMNLP 2025; arquitetura dual-level (entidades + relações); suporta Neo4j como storage desde 2024-11; tem reranker nativo desde 2025-08. **Útil como referência de design**, não como substituição: o repo já tem abstração equivalente (`hybrid.py`), e substituí-lo exigiria reescrever todo o ciclo de migração + avaliação, sem ganho claro para um corpus já estruturado em Norma/Artigo/Tema.
- **HippoRAG** (`OSU-NLP-hipporag`): arxiv 2405.14831, ~14× mais barato que IRCoT em multi-hop. **Interessante se quisermos ir além de `α/β`**: substitui o `graph_score` da busca Cypher por Personalized PageRank (PPR) sobre o KG. **Limitação crítica no repo**: PPR rodaria no Python (NetworkX `pagerank`) porque Neo4j Community não tem GDS — para 284k nós isso é viável em <1s, mas precisa medição.
- **Fontes**: https://github.com/microsoft/graphrag ; https://github.com/HKUDS/LightRAG ; https://arxiv.org/abs/2410.05779 ; https://arxiv.org/abs/2405.14831 .

## 3. Cruzamentos relevantes para o repo

- **`HybridCypherRetriever` do pacote oficial já implementa exatamente o que o `hybrid.py` faz manualmente** (vector + full-text + retrieval query). Migrar essa camada é o caminho de menor risco e maior ganho de manutenção.
- **Neo4j `vector.quantization` (int8)** casa com a restrição CPU-only: mantém a busca sub-linear no HNSW com 4× menos RAM, sem mudar o algoritmo do embedding.
- **HippoRAG / PPR**: encaixa como extensão opcional de `rerank_hybrid`, não substitui o retrieval — preserva comparabilidade com a ablação já planejada no paper.
- **Reranker local**: endereça o maior ponto de latência externa do pipeline (REST pago do Zerank-2) e abre caminho para ablation mais barata.

## 4. Recomendações (para discussão, não vinculante)

1. **Curto prazo (quick win, baixo risco)**: trocar o `ZeroEntropyReranker` por `bge-reranker-v2-m3` atrás de uma interface `Reranker` com feature flag; manter Zerank-2 atrás de `RERANKER_BACKEND=zerank` para rollback. Reduz dependência externa e custo por consulta.
2. **Médio prazo**: migrar `hybrid.py` para `HybridCypherRetriever` do pacote oficial (com `retrieval_query` específico para `BELONGS_TO`, `HAS_ARTIGO`, `MENTIONS`); medir recall/latência contra a implementação atual usando o harness de 54 perguntas.
3. **Médio prazo (operação)**: paralelizar a migração inicial em dois caminhos — `neo4j-admin database import` (CSV pré-gerados) para o bootstrap completo, `UNWIND` em batch adaptativo para o caminho incremental já existente.
4. **Longo prazo (P&D)**: prototipar HippoRAG (PPR) como terceiro modo de retrieval ao lado de vetorial/híbrido/grafo, para estender a ablação do paper; só vale se a busca Cypher atual saturar.

## 5. Perguntas em aberto para o coordinator

- A versão do Neo4j em uso é >= 2026.01 (com `SEARCH` clause e quantização int8)? Caso não seja, a opção 2.2 perde a faceta de quantização.
- A máquina CPU-only tolera ~1–2 GB extras para `bge-reranker-v2-m3` carregado em memória persistente? Ou precisa cold-start a cada processo?
- O paper do change aceita comparar com HippoRAG/PPR como quarta configuração na Tabela 5.1, ou a metodologia está fechada em 3 modos (vetorial/híbrido/grafo)?
- Vale aceitar `neo4j-admin database import` como dependência operacional (exige DB vazio) ou o time prefere manter tudo via driver Python para reprodutibilidade?

## 6. Fontes consultadas (resumo)

- Neo4j GraphRAG Python (oficial) — https://www.neo4j.com/docs/neo4j-graphrag-python/current ; https://pypi.org/project/neo4j-graphrag ; https://neo4j.com/blog/news/graphrag-python-package .
- Neo4j vector index / HNSW / `SEARCH` clause — https://neo4j.com/docs/cypher-manual/current/indexes/semantic-indexes/vector-indexes ; https://neo4j.com/developer/genai-ecosystem/vector-search .
- Neo4j bulk import — https://neo4j.com/docs/operations-manual/current/tutorial/neo4j-admin-import .
- Microsoft GraphRAG — https://github.com/microsoft/graphrag (MIT, manutenção).
- LightRAG — https://github.com/HKUDS/LightRAG (MIT, EMNLP 2025).
- HippoRAG — https://arxiv.org/abs/2405.14831 .
- BGE-reranker-v2-m3 — https://huggingface.co/BAAI/bge-reranker-v2-m3 (Apache-2.0).
- LightRAG paper — https://arxiv.org/abs/2410.05779 .