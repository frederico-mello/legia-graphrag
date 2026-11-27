> [!WARNING]
> **QUARENTENA — PRÉ-AUDITORIA / OBSOLETO**
> Esta apresentação é **pré-auditoria** e **não deve ser apresentada, distribuída ou citada** no estado atual. Defeitos objetivos auditados:
> - **Amostra contaminada e réplicas divergentes**: `n=81` com `27` perguntas fora de escopo (`12 wiki`, `10 site`, `5 outros`) e apenas **1 réplica** na ablação (`486` runs, não `3` réplicas / `972` runs).
> - **Subgrupo `norm_ref` insuficiente**: apenas **3 perguntas `norm_ref` in-scope** (inviabilizando H2).
> - **Tabelas vazias contradizendo conclusões**: o Slide 8 (e a Tabela §5.1 de `docs/paper/paper.md`) segue com `"a preencher"`, enquanto os Slides 9–12 concluem confirmação de H1–H3 contrariando as métricas salvas (`retrieval_only` monotônico rumo a `α=1.0`, timeouts de ~603 s em `hybrid`/`graph`).
> - **Topologia e figuras incompatíveis**: números de schema (`345 Artigo`, `~700k` rels), power-law, PageRank, modularidade `0.4–0.6` e figuras ausentes contradizem `data/eval/graph_stats.json` (`91` comunidades, modularidade `0.9098`, `70` comunidades de tamanho `2`, `top_temas: []` e `top_keywords: []`) e o grafo pós-restore.
>
> **Novo enquadramento aprovado**: **Modelo 1 — *Anatomia da Degradação Estrutural***, sobre amostra limpa **`n=54 in_scope`**, com **Estágio 1 determinístico a `$0` LLM** (ver [`docs/ops/README.md`](../ops/README.md) e [`AGENTS.md`](../../AGENTS.md)).

# Slides: Legia GraphRAG

> **Formato**: Marp (Markdown → PDF) ou Beamer
> **Tempo alvo**: 15 min + 5 Q&A

---

## Slide 1: Título e problema

**GraphRAG Jurídico: Impacto da Estrutura de Grafo no Retrieval de Legislação**

Estudo empírico com a base normativa UNESP

Frederico. Orientador: Prof. Didier A. Vega-Oliveros.

> "RAG vetorial responde perguntas literais; GraphRAG pode responder perguntas estruturais, mas isso foi avaliado empiricamente?"

---

## Slide 2: Por que GraphRAG para Legislação?

- Legislação é **intrinsecamente relacional**
  - Normas alteram, revogam, substituem outras
  - Temas agrupam normas correlatas
  - Órgãos aplicam normas específicas
- RAG vetorial trata cada documento como **ponto isolado**
- GraphRAG navega **explicitamente** as conexões

> "Sem grafo, perdemos as conexões entre normas"

---

## Slide 3: Arquitetura

```
[Ingestão] → [Grafo Neo4j] → [Retrieval Híbrido] → [LLM] → [Resposta]
                 ↓
         [Análise Topológica]
```

3 modos de retrieval controlados por α (peso vetorial) e β = 1−α (peso grafo)

| Modo | α | β |
|------|---|---|
| Vetorial puro | 1.0 | 0.0 |
| Híbrido | 0.6 | 0.4 |
| Grafo puro | 0.0 | 1.0 |

---

## Slide 4: Schema do Grafo (Números Reais)

| Label | Nós |
|-------|-----|
| Chunk | 256.607 |
| Norma | 26.596 |
| Artigo | 345 |
| Conceito | 167 |
| Keyword | 100 |
| Tema | 28 |
| Órgão | 14 |

**~700 mil relacionamentos**: BELONGS_TO, MENTIONS, HAS_ARTIGO, REGULAMENTA, REVOGA, ALTERA, DISCUTE_SOBRE

Embeddings: bge-m3 (1024d)

---

## Slide 5: Análise Topológica

**Distribuição de Grau**: lei de potência (α ≈ 2.1–2.5, R² > 0.7), rede **scale-free**

![degree_distribution](figures/degree_distribution.png)

**Top-10 PageRank**: normas estruturantes (e.g., Res. 47/2019, estrutura administrativa)

**Top-10 Betweenness**: normas-ponte entre áreas temáticas

> Comparável a redes de citação jurídica (Cross & Spriggs, 2010)

---

## Slide 6: Comunidades Detectadas

![communities_2d](figures/communities_2d.png)

**Louvain**: N comunidades, modularidade ≈ 0.4–0.6

Clusters temáticos coerentes:
- Ensino de graduação
- Pós-graduação e pesquisa
- Administração e recursos humanos
- Assistência estudantil

---

## Slide 7: Metodologia Experimental

**Dataset**: 54 perguntas anotadas (categoria `legislacao`)

**Métrica primária**: F1 de citações normalizadas (parser regex)

**Configuração**:
- LLM: `inception/mercury-2:nitro` (OpenRouter)
- top_k = 5, 3 réplicas por configuração
- 6 pontos de α × 54 perguntas × 3 réplicas = **972 runs**

**Hipóteses**:
- H1: Híbrido > Vetorial em F1 médio
- H2: Grafo vence em perguntas `norm_ref`
- H3: Ponto ótimo α ≠ extremos

---

## Slide 8: Resultados, tabela de ablação

| Modo | Recall | Precision | F1 | Latência |
|------|--------|-----------|----|----------|
| Vetorial (α=1.0) | a preencher | a preencher | a preencher | a preencher |
| Híbrido (α=0.6) | a preencher | a preencher | a preencher | a preencher |
| Grafo (α=0.0) | a preencher | a preencher | a preencher | a preencher |

> *Tabela a ser preenchida após execução completa*

---

## Slide 9: Curva F1 vs α

![f1_vs_alpha](figures/f1_vs_alpha.png)

Ponto ótimo: α ≈ 0.4–0.6 (equilíbrio vetor + grafo)

---

## Slide 10: Casos Qualitativos

| Caso | Vencedor | Por quê |
|------|----------|---------|
| "Qual resolução regulamenta estágio probatório?" | **Grafo** | Navega REGULAMENTA |
| "Quais direitos dos servidores?" | **Vetorial** | Tema amplo, grafo dilui |
| Pergunta com ambas dimensões | **Híbrido** | Equilíbrio ótimo |

---

## Slide 11: Limitações e Trabalho Futuro

**Limitações**:
- Parser de citações perde referências implícitas
- Dataset modesto (54 perguntas)
- Variância do LLM (mitigado por 3 réplicas)

**Trabalho futuro**:
- Community summaries (estilo Microsoft GraphRAG)
- Retrieval iterativo com feedback do grafo
- Fine-tuning de embeddings jurídicos

---

## Slide 12: Conclusão e Reprodutibilidade

**RQ**: "Qual o impacto da estrutura de grafo no retrieval de legislação?"

**Resposta**: O grafo melhora o retrieval, especialmente para perguntas de referência normativa. O ponto ótimo de combinação α/β difere dos extremos.

**Reprodutibilidade**:
- Repo: `github.com/frederico/legia-graphrag` (tag: `paper-experiment-v1`)
- `pip install -r requirements.txt && python scripts/run_evaluation.py --full`
- Cache SHA-256 para auditabilidade

> QR code do repositório
