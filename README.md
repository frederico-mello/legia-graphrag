# Legia GraphRAG

**Sistema GraphRAG de Q&A sobre legislação da UNESP:** estudo empírico sobre o impacto da estrutura de grafo no retrieval de documentos jurídicos.

**Chegando agora?** Leia o [guia em linguagem simples](docs/guia-leigo/README.md):
ele acompanha uma pergunta do chat até a resposta e explica os diagramas sem
exigir conhecimento de programação. Este README continua sendo a referência para
instalação, comandos e avaliação.

> [!NOTE]
> **Aviso de quarentena acadêmica e governança (M0):** Os rascunhos atuais em [`docs/paper/`](docs/paper/paper.md), [`docs/presentation/slides.md`](docs/presentation/slides.md) e [`data/eval/retrieval_only_validation.md`](data/eval/retrieval_only_validation.md) estão marcados como **pré-auditoria / obsoletos** enquanto o programa converge para o **Modelo 1 (*Anatomia da Degradação Estrutural*, `n=54 in_scope`, Estágio 1 `$0` LLM)**. As regras de engenharia/OpenSpec estão em [`AGENTS.md`](AGENTS.md) e os runbooks operacionais (incluindo D3 e a hibernação reversível da Frente B) em [`docs/ops/README.md`](docs/ops/README.md).

## O que é

Legia GraphRAG indexa ~26k normas da UNESP em um grafo Neo4j (~280k nós, ~700k relacionamentos) e responde perguntas em português combinando:

- **Busca vetorial** via BAAI/bge-m3 (1024d, índice HNSW nativo do Neo4j)
- **Busca estrutural** via patterns Cypher (RELACIONAMENTOS: REVOGA, ALTERA, REGULAMENTA, ...)
- **Combinação híbrida** parametrizada por α (peso vetorial) e β (peso de grafo, β = 1 − α)

Três modos canônicos:
- `vector-only` (α=1.0, β=0.0)
- `hybrid` (α=0.6, β=0.4): padrão
- `graph-only` (α=0.0, β=1.0)

## Por que GraphRAG para legislação?

Legislação é naturalmente relacional: normas alteram/revogam/substituem outras; temas agrupam normas correlatas; órgãos aplicam normas. RAG puramente vetorial perde essas conexões estruturais. Por exemplo, uma pergunta sobre "quais portarias regulamentam estágio" beneficia-se de um traço de grafo `Norma → REGULAMENTA → Tema`.

A pergunta de pesquisa do paper é: **qual o ganho quantitativo (e em quais tipos de pergunta) de incorporar a estrutura de grafo?**

## Como rodar

### 1. Setup

```bash
git clone <repo>
cd legia-graphrag
cp .env.example .env       # preencher NEO4J_PASSWORD, OPENROUTER_API_KEY, OLLAMA_BASE_URL
pip install -r requirements.txt
```

### 1.1 Backend de candidatos do hybrid (opcional)

A busca híbrida aceita dois backends de candidatos vetoriais, selecionados pela env
var `HYBRID_RETRIEVER_BACKEND`:

- `custom` (padrão): busca vetorial ad-hoc (`_vector_search` em
  `src/retrieval/hybrid.py`), mais rápida (p50 ~0,11 s no harness de 81 perguntas).
- `graphrag`: `HybridCypherRetriever` do pacote oficial `neo4j-graphrag==1.19.*`
  (vetor + full-text + `retrieval_query` Cypher com fusion), maior F1 (+1,9 pp) e
  maior latência (p50 ~1,7 s). Rollback: basta voltar a env var para `custom`.

A comparação está registrada no
[design arquivado do teste D5](openspec/changes/archive/2026-09-24-graphrag-performance-overhaul/design.md).
O arquivo bruto `data/eval/compare_d5/cutover_verdict.json`, citado ali, não está
versionado neste checkout; os números acima não foram recalculados aqui.

### 2. Subir o grafo (Neo4j + migração)

```bash
# Sobe Neo4j (Docker ou nativo)
# Em outro terminal, apaga DB e migra do OpenSearch
python scripts/utils/recreate_neo4j_db.py
python main.py migrate
python main.py repopulate
python main.py embeddings --type all
python main.py enrich
python main.py semantic
```

### 3. Avaliação experimental

```bash
# Smoke test (3 perguntas × 3 modos × 1 réplica = 9 runs)
python scripts/run_evaluation.py --smoke

# Full (3 modos canônicos + ablação 6 alphas)
python scripts/run_evaluation.py --full

# Relatório consolidado (tabela, gráficos, case studies)
python scripts/run_evaluation.py --report-only
```

### 4. Análise topológica do grafo

```bash
python scripts/analyze_graph.py topology
python scripts/analyze_graph.py centrality
python scripts/analyze_graph.py communities
python scripts/analyze_graph.py full
```

## Arquitetura

```
                    ┌──────────────┐
   Pergunta ──────▶ │  Sanitizar   │ (anti-prompt-injection)
                    └──────┬───────┘
                           ▼
                ┌──────────────────────┐
                │  Extrair entidades   │ (Lei/Res/Por/Artigo/Tema)
                └──────────┬───────────┘
                           ▼
        ┌──────────────────┴──────────────────┐
        │                                     │
        ▼                                     ▼
 ┌──────────────┐                    ┌─────────────────┐
 │ Busca vetor  │                    │  Busca grafo    │
 │ (bge-m3)     │                    │  (Cypher)       │
 │ HNSW top-K   │                    │  patterns       │
 └──────┬───────┘                    └────────┬────────┘
        │            α × vet + β × grafo      │
        └─────────────────┬──────────────────┘
                          ▼
                  ┌──────────────┐
                  │ Rerank + LLM │ (OpenRouter)
                  └──────┬───────┘
                         ▼
                   Resposta + citações
```

Detalhes em [`docs/architecture.md`](docs/architecture.md).
Para a explicação passo a passo, veja [como as peças se conectam](docs/guia-leigo/02-arquitetura.md).

## Estrutura

```
src/
├── evaluation/         # Harness experimental (cache, metrics, runner, report)
├── graph_analysis/     # Análise topológica (topology, centrality, communities)
├── retrieval/          # Pipeline LCEL + agente LangGraph
├── enrich/             # Enriquecimento do grafo (artigos, temas, keywords)
├── semantic/           # Relacionamentos semânticos (DISCUTE_SOBRE, MENTIONS, SIMILAR_TO)
├── migrate_opensearch/ # Migração OpenSearch → Neo4j
└── legia_graphrag.py   # Entry point oficial (query_hybrid_graphrag, query_graph_graphrag)

scripts/
├── run_evaluation.py   # CLI: orquestra avaliação experimental
├── analyze_graph.py    # CLI: análise topológica
├── categorize_dataset.py
├── migrate_opensearch_to_neo4j.py
└── utils/              # probe_gds, wipe_neo4j, check_*

data/
├── raw/                # testes-rag.csv (dataset anotado)
└── eval/               # resultados, figuras, gráficos
    ├── results/        # 1 JSON por run (hash determinístico)
    ├── figures/        # PNGs: f1_vs_alpha, heatmap_f1, ...
    ├── graph_state_pre_apply.md
    └── graph_analysis_report.md

docs/
├── guia-leigo/         # Guia de leitura em linguagem simples, com diagramas e glossário
├── ops/                # Runbooks operacionais, decisão D3 e hibernação da Frente B
├── paper/              # Artigo (em quarentena pré-auditoria; ver aviso em docs/paper/paper.md)
├── presentation/       # Slides (em quarentena pré-auditoria; ver aviso em docs/presentation/slides.md)
├── adrs/               # 7 ADRs (decisões arquiteturais)
├── architecture.md     # Diagrama de alto nível
├── graph-schema.md     # Schema do grafo Neo4j
├── reranker.md         # Reranker: retry ZeroEntropy + fallback Cohere (opt-in)
├── implementation-log.md
└── implementation-guide.md
```

## Resultados

Resultados experimentais em [`data/eval/results/`](data/eval/results/):
- `results.csv`: 1 linha por run (todos os modos e alphas)
- `results.md`: tabela primária agregada por modo
- `f1_vs_alpha.png`: curva F1 vs α (ablação)
- `recall_vs_precision.png`: scatter por modo
- `heatmap_f1.png`: F1 por categoria × modo
- `case_studies.md`: 3 casos qualitativos representativos

## ADRs

- [ADR-001](docs/adrs/ADR-001-graphrag-vs-pure-rag.md): GraphRAG vs RAG puro
- [ADR-002](docs/adrs/ADR-002-embedding-bge-m3.md): Embedding bge-m3
- [ADR-003](docs/adrs/ADR-003-neo4j.md): Neo4j como banco
- [ADR-004](docs/adrs/ADR-004-hybrid-alpha-beta.md): Pesos α/β (default 0.6/0.4)
- [ADR-005](docs/adrs/ADR-005-enrich-vs-semantic.md): Separação enrich/semantic
- [ADR-006](docs/adrs/ADR-006-langgraph-agent.md): Agente LangGraph (opcional)
- [ADR-007](docs/adrs/ADR-007-cypher-vs-graph-algorithms.md): Cypher vs GDS/networkx

## Paper e Apresentação

- Artigo (8 páginas, SBC): `docs/paper/` **(em quarentena pré-auditoria — ver [`docs/paper/paper.md`](docs/paper/paper.md))**
- Apresentação: `docs/presentation/` **(em quarentena pré-auditoria — ver [`docs/presentation/slides.md`](docs/presentation/slides.md))**
- Governança e operações: [`AGENTS.md`](AGENTS.md) e [`docs/ops/README.md`](docs/ops/README.md)

## Reprodutibilidade

- Cache determinístico: cada run é indexado por SHA-256 da configuração; um resultado já armazenado evita repetir a chamada.
- Cache hits visíveis em `data/eval/results/`.
- Commit de referência deve ser fixado antes do experimento (`git tag paper-experiment-v1`).
- `.env.example` lista todas as variáveis necessárias.

## Licença

Uso acadêmico (PPGCC/UNIFESP, 2026).
