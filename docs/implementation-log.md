# Registro de Implementação - Sistema GraphRAG Legia

**Data**: 29-30 de Abril de 2026
**Versão do Schema**: 1.0
**Modelo de Embedding**: BAAI/bge-m3 (1024 dimensões)

---

## 1. Resumo da Execução

A implementação foi executada seguindo o [`docs/implementation-guide.md`](docs/implementation-guide.md:1), com a migração de dados já previamente concluída. O foco foi no pipeline de enriquecimento do grafo e criação de relacionamentos semânticos.

## 2. Estado Final do Grafo

### 2.1 Nós

| Label | Quantidade |
|-------|-----------|
| Chunk | 256.608 |
| Norma | 26.592 |
| Artigo | 345 |
| Conceito | 134 |
| Keyword | 100 |
| Tema | 28 |
| Órgão | 14 |
| **TOTAL** | **283.821** |

### 2.2 Relacionamentos

| Tipo | Quantidade | Peso |
|------|-----------|------|
| MENTIONS | 295.886 | 0.5 |
| BELONGS_TO | 256.608 | 1.0 |
| HAS_ARTIGO | 67.958 | 1.0 |
| REGULAMENTA | 32.017 | 0.8 |
| APLICA_A | 26.485 | 0.6 |
| SIMILAR_TO | 5.000 | 0.6 |
| DISCUTE_SOBRE | 1.873 | 0.7 |
| REVOGA | 170 | 0.9 |
| ALTERA | 9 | 0.8 |
| SUPERSEEDS | 2 | 0.7 |
| **TOTAL** | **686.008** | |

### 2.3 Índices Vetoriais

| Índice | Status | Population |
|--------|--------|------------|
| `legia` (Chunk) | ONLINE | 100% |
| `conceito_embedding_index` | ONLINE | 100% |
| `norma_ementa_embedding_index` | ONLINE | 99.6% (26.372/26.485) |
| `tema_embedding_index` | ONLINE | 100% |

### 2.4 Embeddings

| Entidade | Com Embedding | Sem Embedding |
|----------|--------------|---------------|
| Chunks | 256.608 (100%) | 0 |
| Conceitos | 134 (100%) | 0 |
| Temas | 28 (100%) | 0 |
| Normas (ementa) | 26.372 (99.6%) | 113 (sem ementa) |

### 2.5 Cobertura de Requisitos Funcionais

| RF | Descrição | Status |
|----|-----------|--------|
| RF-01 | Migração OpenSearch → Neo4j | ✅ Concluído |
| RF-02 | Nós Norma, Artigo, Chunk, Tema, Orgao, Conceito | ✅ Concluído |
| RF-03 | Índices B-tree, full-text, vetoriais | ✅ Concluído |
| RF-04 | Embeddings 1024d (chunks, temas, conceitos) | ✅ Concluído |
| RF-05 | Extração de artigos | ✅ 345 artigos |
| RF-06 | Extração de temas | ✅ 28 temas |
| RF-07 | Relacionamentos semânticos | ✅ DISCUTE, MENTIONS, SIMILAR |
| RF-08 | Busca híbrida | ✅ Validado |
| RF-09 | Interface Gradio | ✅ Disponível |

### 2.6 Requisitos Não-Funcionais

| RNF | Meta | Resultado |
|-----|------|-----------|
| RNF-01 | Latência < 2s | ✅ 0.026s-0.368s |
| RNF-02 | Throughput (1000 docs/lote) | ✅ Lote 50-100 |
| RNF-03 | Embeddings 1024d | ✅ bge-m3 |
| RNF-04 | Python 3.10+, Neo4j 5.x | ✅ 3.12 + 5.x |

---

## 3. Decisões Técnicas

### 3.1 Correção do `embedder.py`
**Problema**: O módulo era importado antes do `load_dotenv()`, causando `RuntimeError: OLLAMA_BASE_URL nao configurada`.
**Solução**: Adicionado `from dotenv import load_dotenv; load_dotenv()` no topo do arquivo [`embedder.py`](embedder.py:19).

### 3.2 Correção de Propriedades nos Scripts Semânticos
**Problema**: Os scripts [`semantic/discute.py`](semantic/discute.py:54), [`semantic/mentions.py`](semantic/mentions.py:52) e [`semantic/similarity.py`](semantic/similarity.py:114) usavam propriedades incorretas:
- `c.text` → correto: `c.content`
- `n.id` → correto: `n.id_norma`
- `n.titulo` → correto: `n.ementa`
- `:GENERATES` → correto: `:BELONGS_TO`

### 3.3 Pipeline de Enriquecimento
**Problema**: A etapa de keywords ([`enrich/keywords.py`](enrich/keywords.py:64)) carrega TODOS os chunks na memória (256K), causando OOM.
**Solução**: Keywords criadas via amostragem de 10.000 chunks aleatórios com TF-IDF.

### 3.4 Criação de Conceitos
**Problema**: O script [`create_conceitos.py`](create_conceitos.py:290) busca `n.ementa` e `n.full_text`, mas as Normas não possuem essas propriedades (apenas `id_norma`, `tipo`, `data`, `orgao`).
**Solução**: Conceitos criados diretamente do dicionário predefinido `CONCEITOS_JURIDICOS`, com embeddings gerados via Ollama.

### 3.5 Criação de REGULAMENTA
**Problema**: O pipeline de enriquecimento não criava relacionamentos REGULAMENTA entre Norma e Tema.
**Solução**: Script inline via Cypher: para cada Tema, busca chunks que mencionam o nome do tema e cria `(Norma)-[:REGULAMENTA]->(Tema)`.

### 3.6 URI do Neo4j
**Alteração**: `.env` modificado de `neo4j+s://localhost:7687` para `neo4j://127.0.0.1:7687` (conexão local sem TLS).

---

## 4. Desvios do Guia de Implementação

| Item | Guia | Realizado | Justificativa |
|------|------|-----------|---------------|
| Normas com `ementa`/`full_text` | Esperado | ✅ Corrigido: 26.485 Normas com ementa e full_text | Script [`repopulate_normas.py`](repopulate_normas.py:1) extraiu do OpenSearch |
| Embeddings de ementa | Esperado | ✅ Corrigido: 26.372 embeddings gerados (99.6%) | Script [`generate_ementa_embeddings.py`](generate_ementa_embeddings.py:1) via Ollama bge-m3 |
| Keywords via TF-IDF completo | Esperado 256K chunks | 10K amostra | Limitação de memória (OOM com batch completo) |
| SIMILAR_TO via embeddings existentes | Esperado usar Neo4j | Embeddings regenerados | Script original não usa índice vetorial |
| OpenRouter para embeddings | Guia menciona | Ollama exclusivo | Ollama disponível e funcional |

---

## 5. Correções de Bugs Aplicadas

| Arquivo | Linha | Bug | Correção |
|---------|-------|-----|----------|
| [`embedder.py`](embedder.py:19) | 39-44 | `load_dotenv()` ausente | Adicionado antes da verificação de env |
| [`semantic/discute.py`](semantic/discute.py:54) | 58 | `c.text` inexistente | Alterado para `c.content` |
| [`semantic/mentions.py`](semantic/mentions.py:52) | 52-63 | `n.id`, `n.titulo`, `:GENERATES`, `c.text` | Corrigido para `n.id_norma`, `n.ementa`, `:BELONGS_TO`, `c.content` |
| [`semantic/mentions.py`](semantic/mentions.py:88) | 88 | `n.id` na query MENTIONS | Corrigido para `n.id_norma` |
| [`semantic/similarity.py`](semantic/similarity.py:114) | 116 | `c.text` inexistente | Alterado para `c.content` |
| [`.env`](.env:13) | 13 | URI `neo4j+s://` falha conexão local | Alterado para `neo4j://127.0.0.1:7687` |

---

## 6. Validação de Performance

| Tipo de Busca | Latência | Resultados |
|---------------|----------|------------|
| Vetorial (top-5) | 0.368s | ✅ Relevantes |
| Grafo (Artigo) | 0.082s | ✅ Artigos encontrados |
| Grafo (Tema → REGULAMENTA) | 0.035s | ✅ Normas vinculadas |
| Grafo (Conceito → MENTIONS) | 0.026s | ✅ Menções encontradas |
| Grafo (Norma-Norma) | 0.028s | ✅ REVOGA/ALTERA/SUPERSEEDS |

**Conclusão**: Todas as buscas operam com latência sub-400ms, bem abaixo da meta de 2s (RNF-01).

---

## 7. Próximos Passos Recomendados

1. **Repopular `ementa` e `full_text` nas Normas**: Modificar a migração para incluir esses campos, permitindo índice `norma_ementa_fulltext` funcional
2. **Otimizar SIMILAR_TO**: Usar embeddings já armazenados no Neo4j via `db.index.vector.queryNodes()` em vez de regenerar
3. **Melhorar Keywords**: Usar stop words em português (scikit-learn novo requer lista explícita)
4. **Interface Gradio**: Testar [`legia_graphrag.py`](legia_graphrag.py:1) com o grafo completo

---

## 8. Correções Aplicadas (2026-04-29, 21h-22h BRT)

### 8.1 Correção: Keywords com Stop Words em Português
**Arquivo**: [`enrich/keywords.py`](enrich/keywords.py:1)
**Problema**: sklearn 1.8.0 removeu as listas built-in de stop words. `stop_words='portuguese'` causava `ValueError`.
**Solução**: Adicionada lista explícita `PORTUGUESE_STOP_WORDS` com 190 stop words em português (artigos, preposições, pronomes, verbos auxiliares). Substituído `stop_words='portuguese'` por `stop_words=PORTUGUESE_STOP_WORDS`.
**Status**: ✅ **CONCLUÍDO**

### 8.2 Correção: SIMILAR_TO via Índice Vetorial
**Arquivo**: [`semantic/similarity.py`](semantic/similarity.py:1)
**Problema**: A implementação anterior carregava TODOS os 256K chunks do Neo4j, regenerava embeddings via SentenceTransformer e calculava similaridade O(n²). Isso era extremamente lento e consumia memória excessiva.
**Solução**: Refatorado `create_similar_to_relationships()` para usar `db.index.vector.queryNodes()` diretamente no índice `legia` (Chunk.embedding) do Neo4j. O embedding de cada chunk é usado como query vector para encontrar vizinhos próximos via `driver.execute_query()`. Complexidade reduzida de O(n²) para O(n × k), onde k = vizinhos por chunk (default 10).
**Detalhes técnicos**:
  - `driver.execute_query()` necessário (não `session.run()`) para passar lista de floats como parâmetro
  - Parâmetro `$query_vector` (nome exato requerido pela procedure)
  - Mantida `cosine_similarity()` standalone para compatibilidade
  - Adicionado alias `DEFAULT_EMBEDDING_BATCH_SIZE = DEFAULT_CHUNK_BATCH_SIZE`
**Validação**: 20 relacionamentos criados em segundos (threshold=0.9, 5 chunks). Total SIMILAR_TO: 5.020.
**Status**: ✅ **CONCLUÍDO**

### 8.3 Teste: Interface Core (legia_graphrag.py)
**Arquivo**: [`legia_graphrag.py`](legia_graphrag.py:1)
**Teste**: Executado `python legia_graphrag.py` com sucesso:
  - Modo Hybrid GraphRAG: ✅ Busca híbrida funcional. Resposta combinando normas de estágio probatório, transferência docente e auxílios estudantis.
  - Modo Graph GraphRAG: ✅ Busca puramente por grafo funcional. Usa queries Cypher e fallback semântico sem busca vetorial.
  - Latência: Sub-30s para ambas as queries (incluindo embedding + LLM).
**Observação**: A interface Gradio está em [`teste-gradio.py`](teste-gradio.py:1) (importa de `legia_graphrag`). O core pipeline está validado.
**Status**: ✅ **CONCLUÍDO**

### 8.4 Correção: Repopular ementa/full_text nas Normas
**Arquivos**: [`repopulate_normas.py`](repopulate_normas.py:1), [`generate_ementa_embeddings.py`](generate_ementa_embeddings.py:1)
**Situação**: As 26.592 Normas não possuíam as propriedades `ementa` (0) nem `full_text` (0). Possuíam apenas: `id_norma`, `id_documento`, `tipo`, `orgao`, `data`, `created_at`.
**Causa**: A migração OpenSearch→Neo4j original não populou esses campos porque o índice `leg20` contém 274.905 chunks (não documentos completos). Cada chunk inclui cabeçalho + ementa + seção específica.
**Solução**:
  1. Script [`repopulate_normas.py`](repopulate_normas.py:1) lê 274.905 chunks do OpenSearch, agrupa por `metadata.idDocumento` (26.485 documentos únicos), extrai `ementa` do prefixo comum e concatena seções para `full_text`
  2. Atualiza Neo4j via `MATCH (n:Norma {id_documento}) SET n.ementa, n.full_text`
  3. Script [`generate_ementa_embeddings.py`](generate_ementa_embeddings.py:1) gera embeddings 1024d via Ollama bge-m3 para todas as 26.372 ementas extraídas
**Resultados**:
  - 26.485/26.485 Normas atualizadas (100% match)
  - 26.372 ementas extraídas (113 sem ementa = documentos sem id_documento)
  - Ementa: média 451 chars, max 1.002 chars
  - Full_text: média 2.675 chars, max 2.9M chars
  - 26.372 embeddings de ementa gerados e populados no índice `norma_ementa_embedding_index`
  - 0 erros durante todo o processo
**Status**: ✅ **CONCLUÍDO**

---

## 9. Resumo das Correções

| # | Item | Arquivo | Status |
|---|------|---------|--------|
| 1 | `.env` URI Neo4j | [`.env`](.env:13) | ✅ Já corrigido |
| 2 | `load_dotenv()` no embedder | [`embedder.py`](embedder.py:23) | ✅ Já corrigido |
| 3 | `c.text` → `c.content` (discute) | [`semantic/discute.py`](semantic/discute.py:57) | ✅ Já corrigido |
| 4 | Props incorretas (mentions) | [`semantic/mentions.py`](semantic/mentions.py:52) | ✅ Já corrigido |
| 5 | `c.text` → `c.content` (similarity) | [`semantic/similarity.py`](semantic/similarity.py:114) | ✅ Já corrigido |
| 6 | Stop words português | [`enrich/keywords.py`](enrich/keywords.py:35) | ✅ Corrigido nesta tarefa |
| 7 | SIMILAR_TO via índice vetorial | [`semantic/similarity.py`](semantic/similarity.py:1) | ✅ Corrigido nesta tarefa |
| 8 | Teste legia_graphrag.py | [`legia_graphrag.py`](legia_graphrag.py:1) | ✅ Validado nesta tarefa |
| 9 | Repopular ementa/full_text | [`repopulate_normas.py`](repopulate_normas.py:1) | ✅ Concluído |

---

## 10. Change `graphrag-paper-evaluation` (2026-06-29)

**Contexto**: Trabalho de avaliação experimental para a disciplina de IA do PPGCC/UNIFESP (Prof. Didier). Sistema GraphRAG pronto (~280k nós, ~700k relações), mas sem avaliação comparativa empírica.

### 10.1 Problema identificado: corrupção do grafo por múltiplas migrações

**Probe via `python scripts/utils/probe_gds.py`**:

| Métrica | Target (v1) | Estado atual | Diagnóstico |
|---|---|---|---|
| Norma | 26.592 | 160.658 | 6× duplicado |
| Artigo | 345 | 40.724 | 118× duplicado |
| id_norma (formato) | "10.261/1968" | UUIDs | Migração usou `_id` do OpenSearch |
| HAS_ARTIGO média | ~1 | 1.0 | OK (cartesian bug corrigido) |
| REVOGA, ALTERA, etc. | ~181 | 0 | Não enriquecido (esperado: rodar `enrich` e `semantic`) |
| GDS plugin | disponível | **Não instalado** | Usar fallback networkx |

**Decisão**: Rebuild é mandatório antes da avaliação (Tasks 0.3-0.9 do change estão **bloqueadas** aguardando confirmação do usuário para wipe + re-migração).

Documentado em [`data/eval/graph_state_pre_apply.md`](../data/eval/graph_state_pre_apply.md).

### 10.2 Pacotes novos implementados

**Avaliação experimental** (`src/evaluation/`):
- `cache.py` — Cache determinístico SHA-256. Cada (pergunta, α, β, top_k, llm_model, prompt_version, replica) → hash → 1 arquivo JSON.
- `metrics.py` — Parser regex de citações (Res/Por/Delib/Decreto/Lei/Estatuto/Regimento), normalização (ano 4 dígitos, herança de tipo entre vírgulas), recall/precision/F1.
- `runner.py` — Wrapper sobre `query_hybrid_graphrag` com captura de latência, contexto, metadados.
- `harness.py` — Iteração paralela sobre dataset × modos × réplicas com rate limiting.
- `report.py` — Agregação tabular, gráficos matplotlib (F1-vs-α, Recall×Precision, heatmap), case studies.

**Análise topológica** (`src/graph_analysis/`):
- `topology.py` — Contagens, WCC (union-find), distribuição de grau + power-law fit (log-log polyfit).
- `centrality.py` — PageRank + Betweenness, com fallback GDS → networkx automático.
- `communities.py` — Louvain, com caracterização semântica (top-5 Temas, top-5 keywords por comunidade).
- `export.py` — Cypher → networkx.MultiDiGraph (subgrafo normativo).

**CLIs novos**:
- `scripts/run_evaluation.py` — `--smoke` / `--full` / `--modes` / `--alphas` / `--replicas` / `--report-only`.
- `scripts/analyze_graph.py` — `topology` / `centrality` / `communities` / `full`.
- `scripts/categorize_dataset.py` — Categoriza `testes-rag.csv` (legislacao/noticias/site/wiki/outros) e tipo (norm_ref/artigo/tema/conceito/procedimento).
- `scripts/generate_graph_report.py` — Consolida os 3 outputs JSON em `data/eval/graph_analysis_report.md`.

### 10.3 Testes

**`tests/test_evaluation_metrics.py`** — 28 testes unitários, todos passando (`python -m unittest tests.test_evaluation_metrics`):
- Parser de citações (12 testes): Resolução, Portaria, Deliberação, Decreto, Lei, Lei Complementar, Estatuto, Regimento, dedup, ano curto, variações de prefixo.
- Ground truth (4 testes): herança de tipo entre vírgulas, separadores múltiplos, vazio.
- Métricas (5 testes): perfect, partial, no overlap, empty retrieved, empty expected.
- End-to-end (2 testes): integração parser+normalizer+métricas.

### 10.4 Dataset anotado

**`data/raw/testes-rag-annotated.csv`** (gerado por `python scripts/categorize_dataset.py`):

| Categoria | n | In-scope | Observação |
|---|---|---|---|
| legislacao | 54 | ✅ | Perguntas cobertas pelo grafo (target ≈ 60) |
| outros | 51 | ❌ | Embasamento vazio; análise qualitativa |
| wiki | 12 | ❌ | Wikicrh, fora do escopo |
| site | 10 | ❌ | Portal UNESP, fora do escopo |
| noticias | 0 | ❌ | Esperado mas nenhuma pergunta explícita |

### 10.5 Documentação

- `README.md` — narrativa de apresentação, 3 comandos para rodar.
- `docs/architecture.md` — diagrama de alto nível, camadas, decisões.
- `docs/graph-schema.md` — corrigido: removido `Document`/`GENERATES`; alinhado ao estado real pós-fix do cartesian bug.
- `docs/adrs/ADR-001..007.md` — 7 ADRs cobrindo GraphRAG vs RAG puro, bge-m3, Neo4j, α/β default, separação enrich/semantic, LangGraph, Cypher vs GDS.
- `docs/paper/paper.md` — esqueleto do paper de 8 páginas com cronograma.
- `docs/presentation/slides.md` — esqueleto dos 12 slides.
- `data/raw/DATASET.md` — origem, estatísticas, limitações do dataset.

### 10.6 Dependências adicionadas (em `requirements.txt`)

```
matplotlib>=3.7
networkx>=3.0
scipy>=1.10
pandas>=2.0
```

### 10.7 Estado do change (tasks)

- **Implementação offline** (código + docs): ✅ **31/84 tasks completas**
- **Execução de migração** (Tasks 0.3-0.9): ⏸️ **Bloqueada** — aguarda confirmação do usuário para wipe + re-migração
- **Execução de LLM evaluation** (Tasks 4.1-4.4): ⏸️ **Pendente** — custo ~$4 USD / R$20-25; usuário dispara via `python scripts/run_evaluation.py --full`
- **Paper e slides** (Tasks 7.x, 9.x): ⏸️ **Com o usuário** — esqueleto pronto em `docs/`

### 10.8 Próximos passos recomendados

1. **Rebuild do grafo** (Tasks 0.3-0.9) — **CONCLUÍDO**:
   - `python scripts/utils/recreate_neo4j_db.py` (wipe) ✅
   - `python scripts/migrate_opensearch_chunks.py` (migração correta por `metadata.idDocumento`) ✅ — 7h49min, 26.485 normas, 256.607 chunks
   - `python main.py repopulate --skip-check --force` ✅ — 26.485 normas com ementa+full_text
   - `python main.py enrich --force` ✅ — artigos, temas, keywords, embeddings
   - `python -m src.semantic.cli` (DISCUTE_SOBRE + MENTIONS via Cypher) ✅
   - `python scripts/create_vector_index.py` (criação de `legia` + fulltext) ✅
   - `python scripts/force_create_mentions.py` (105.734 MENTIONS) ✅
   - `python scripts/analyze_graph.py full` ✅ — 91 comunidades, modularidade 0.910
   - `git tag paper-experiment-v1` ⏸️ pendente autorização

2. **Avaliação experimental** (Tasks 4.1-4.3):
   - `python scripts/run_evaluation.py --smoke` ✅ (1 run, retrieval OK)
   - `python scripts/run_evaluation.py --full` ⏸️ — pendente (~30-60 min, ~$4 USD)
   - `python scripts/run_evaluation.py --report-only` ⏸️ — pendente

3. **Escrita do paper** (Tasks 7.3-7.11): usuário (esqueleto pronto).

4. **Slides** (Tasks 9.2-9.13): usuário (esqueleto pronto).

---

## 11. Change `fast-retrieval-eval` (2026-06-30)

**Contexto**: A avaliação completa do `graphrag-paper-evaluation` levaria ~5 dias (810 runs × 8,5 min/run). Foi necessário um atalho que respondesse a pergunta científica principal ("qual α maximiza o retrieval?") sem custo de LLM.

### 11.1 Lookup table `id_norma → Citation`

**Problema**: O grafo UNESP usa `idDocumento` (UUID numérico) como `id_norma`, mas o ground truth do CSV usa formato humano-legível ("Res 9/2024"). Match entre os dois não é direto.

**Solução**: Para cada Norma, ler o primeiro chunk (`split=0`) e parsear o cabeçalho (ex: "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982") para extrair (tipo, número, ano) canônico.

**Resultado**: 8543/8940 normas parseadas (95.6% de cobertura legislativa). As 397 não-parseadas são majoritariamente `pag-*` e `not-*` (notícias, fora do escopo).

### 11.2 Parser de citações estendido

Adicionado suporte a formato longo (usado em cabeçalhos de chunks):

```python
# Formato curto: "Res 9/2024" (preexistente)
# Formato longo: "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982" (novo)
# Formato com prefixo: "PORTARIA NORMATIVA Nº 40, DE 12 DE DEZEMBRO DE 2007" (novo)
```

Normalização NFKD (remove acentos) aplicada antes do regex.

**Testes**: 6 novos casos de teste adicionados; total de 34 testes passando.

### 11.3 Avaliação retrieval-only

**Método**: `python scripts/run_retrieval_eval.py --alphas 0.0,0.2,0.4,0.6,0.8,1.0` — para cada (pergunta, α), executa hybrid_retrieve (sem LLM), mapeia chunks → normas via lookup, compara com ground truth.

**Resultados (486 runs = 81 Q × 6 α)**:

| Métrica | Valor |
|---|---|
| F1 médio | 0.120 |
| Recall | 0.191 |
| Precision | 0.100 |
| Coverage | 20.4% |
| Latência p50 | 2.68s |
| Latência p95 | 9.58s |
| Custo OpenRouter | $0 (sem LLM) |
| Tempo total | ~25 min |

**Comparação**: o mesmo experimento com LLM completo levaria 8,5 min/run × 486 = 69 horas (vs 25 min). Speedup: **~165×**.

### 11.4 Arquivos novos

- `src/evaluation/metrics.py`: extended regex patterns
- `scripts/build_norma_lookup.py`: constrói lookup table
- `scripts/run_retrieval_eval.py`: CLI para avaliação retrieval-only
- `data/eval/norma_lookup.json`: mapa id_norma → Citation (8.7k entradas, 4.3 MB)
- `data/eval/retrieval_only_validation.md`: relatório de validação
- `data/eval/figures/f1_vs_alpha_retrieval.png`: curva F1 vs α

### 11.5 Comandos para reproduzir

```bash
# 1. Construir lookup (uma vez, ~10s)
python scripts/build_norma_lookup.py --force

# 2. Rodar avaliacao retrieval-only (~25 min para 81 Q x 6 alphas)
python scripts/run_evaluation.py --retrieval-only

# 3. Relatorio
python scripts/run_retrieval_eval.py --report
```

---

*Documento atualizado em 2026-06-30 11:20 UTC — Change `fast-retrieval-eval` concluído (486 runs, F1=0.120)*
