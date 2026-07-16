# Esqueleto do Paper — Legia GraphRAG

> **Status**: Esqueleto. Seções marcadas com `[TODO]` precisam de conteúdo.
> **Veículo-alvo (sugestão)**: SBC (JBCS, SBPO, SBIA) ou WebMedia.
> **Limite**: 8 páginas (enunciado da disciplina).
> **Idioma**: Português (default SBPO/RBIE).

## Estrutura (8 seções do enunciado)

### §1 Introdução

[TODO] Motivação: legislação é naturalmente relacional.
- Lacuna: ausência de avaliação empírica em GraphRAG jurídico BR.
- Contribuição: estudo comparativo vector/hybrid/graph em domínio UNESP.
- RQ: "Qual o impacto quantitativo da estrutura de grafo no retrieval de legislação?"

### §2 Trabalhos Relacionados e Estado da Arte

[TODO]
- **RAG**: Lewis et al. 2020 (origem); Gao et al. 2024 (survey).
- **GraphRAG Microsoft**: Edge et al. 2024 (community summaries).
- **LightRAG**: Guo et al. 2024 (low-latency, dual-level).
- **HippoRAG**: Gutiérrez et al. 2024 (OpenIE + PageRank).
- **Legal domain**: precedência em IR legal; redes de citação jurídica (Cross & Spriggs 2010).

### §3 Metodologia

[TODO]
- Arquitetura do sistema (3 modos canônicos via α/β).
- Formulação matemática da combinação `α·vet + β·grafo`.
- Cache determinístico (SHA-256) para reprodutibilidade.

### §4 Materiais e Métodos

[TODO]
- Dataset: 54 perguntas anotadas (categoria=legislacao) em `data/raw/testes-rag.csv`.
- Métricas: F1 de citações (parser regex), latência p50/p95, coverage.
- Hipóteses: H1 (híbrido > vector em média), H2 (grafo vence em norm_ref).
- Config experimental: LLM `inception/mercury-2:nitro`, top_k=5, bge-m3.

### §5 Resultados

[TODO — popular com `data/eval/results/results.md` e figuras]
- Tabela primária: 3 modos × {precision, recall, F1, latência, coverage}.
- Curva F1 vs α (ablação 6 pontos).
- Heatmap F1 por (categoria, modo).
- Análise topológica: degree distribution, PageRank, comunidades.

### §6 Discussão

[TODO]
- Quando o grafo ajuda (norm_ref, artigo).
- Quando atrapalha (tema amplo, baixa especificidade).
- Comparação com literature (Microsoft GraphRAG, LightRAG).

### §7 Conclusões e Impacto

[TODO]
- Resposta à RQ.
- Limitações (parser de citações, dataset modesto, LLM variance).
- Trabalho futuro (community summaries, retrieval iterativo).

### §8 Reprodutibilidade (Apêndice)

[TODO]
- Link para repo + tag git.
- Comandos para reproduzir (3 linhas).
- Cache SHA-256 para auditabilidade.
- `data/eval/graph_analysis_report.md` (relatório topológico completo).

## Figuras (a serem geradas via `python scripts/run_evaluation.py --report-only`)

- `f1_vs_alpha.png` — curva principal
- `recall_vs_precision.png` — scatter por modo
- `heatmap_f1.png` — categoria × modo
- `degree_distribution.png` — lei de potência
- `communities_2d.png` — PCA sobre ementa embeddings
- `bridge_norms.png` — top-5 betweenness

## Bibliografia Mínima (15 refs)

1. Lewis et al. 2020 — RAG original
2. Gao et al. 2024 — RAG survey
3. Edge et al. 2024 — GraphRAG Microsoft
4. Guo et al. 2024 — LightRAG
5. Gutiérrez et al. 2024 — HippoRAG
6. BGE-M3 paper (Chen et al. 2024)
7. neo4j-graphrag library
8. LangChain / LangGraph docs
9. OpenRouter (mercury-2)
10. Cross & Spriggs 2010 — Citation networks in law
11. Newman 2010 — Networks: An Introduction (textbook)
12. Clauset et al. 2009 — Power-law distributions
13. Blondel et al. 2008 — Louvain
14. Page et al. 1999 — PageRank
15. Brandes 2001 — Betweenness centrality

## Cronograma de escrita (sugestão)

| Dia | Tarefa |
|---|---|
| 1 | §1 + §2 (1.5k palavras) |
| 2 | §3 + §4 (1.5k palavras) |
| 3 | §5 (gerar tabelas/figuras; 1.0k palavras) |
| 4 | §6 + §7 (1.0k palavras); revisão geral; compilar PDF |
| 5 | Buffer; ajustar para 8 páginas; adicionar refs |
