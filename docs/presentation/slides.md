# Slides — Legia GraphRAG (estrutura)

> **Status**: Esqueleto. Você (Frederico) vai preencher o conteúdo.
> **Formato sugerido**: PDF exportado de LaTeX Beamer ou Markdown + Marp.

## Estrutura (12 slides)

### Slide 1 — Título + Problema
- **Título**: "GraphRAG jurídico: impacto da estrutura de grafo no retrieval de legislação"
- **Subtítulo**: Estudo empírico com a base UNESP
- **Autor**: Frederico + Prof. Didier (orientador)
- **Problema em 1 frase**: "RAG vetorial responde perguntas literais; GraphRAG pode responder perguntas estruturais — mas isso foi avaliado empiricamente?"

### Slide 2 — Por que GraphRAG para legislação?
- Legislação é relacional: normas alteram/revogam/substituem outras
- Temas agrupam normas correlatas
- Órgãos aplicam normas
- "Sem grafo, perdemos essas conexões"
- Comparação visual: 1 chunk vs 1 subgrafo

### Slide 3 — Arquitetura (diagrama)
- Diagrama de [`docs/architecture.md`](../architecture.md)
- 3 camadas: ingestão / retrieval / avaliação

### Slide 4 — Schema do grafo (com números reais)
- 26k Normas, 256k Chunks, 28 Temas, 14 Órgãos
- ~700k relacionamentos
- HAS_ARTIGO, BELONGS_TO, REGULAMENTA, MENTIONS, ...
- Vector index: 1024d (bge-m3)

### Slide 5 — Análise topológica
- Degree distribution (lei de potência?)
- Top-10 PageRank (normas-autoridade)
- Top-10 Betweenness (normas-ponte)
- "Comparação com redes de citação jurídica"

### Slide 6 — Comunidades detectadas
- N comunidades (Louvain, modularidade X)
- Top-3 comunidades por tamanho, com temas dominantes
- "Cluster 0: ensino de graduação (45 normas, temas: estágio, matrícula)"

### Slide 7 — Metodologia experimental
- Dataset: 54 perguntas anotadas (categoria=legislacao)
- 3 modos canônicos + 6 alphas × 3 réplicas = 540 runs canônicos + 360 ablação
- LLM: inception/mercury-2:nitro
- Métrica primária: F1 de citações (parser regex)
- Métrica secundária: latência p50/p95

### Slide 8 — Resultados: tabela ablação
- Tabela com 3 modos canônicos (vector, hybrid, graph) × métricas
- Sublinhar vencedor por métrica

### Slide 9 — Resultados: curva F1 vs α
- Gráfico de linha com α no X, F1 no Y
- Identificar ponto de inflexão (α ótimo)
- "α=0.6 default vs α*=0.4 ótimo"

### Slide 10 — Casos qualitativos
- Caso 1: vetor vence (ex: pergunta semântica ampla)
- Caso 2: grafo vence (ex: norma específica por número)
- Caso 3: híbrido ótimo (ex: pergunta com ambas dimensões)
- Mostrar pergunta, ground truth, saídas dos 3 modos

### Slide 11 — Limitações e trabalho futuro
- Parser de citações (perde implícitas)
- Dataset modesto (54 perguntas in-scope)
- LLM variance (mitigado por 3 réplicas)
- Grafo corrompido por múltiplas migrações (rebuild necessário)
- Trabalho futuro: community summaries, retrieval iterativo, fine-tuning

### Slide 12 — Conclusão + Reprodutibilidade
- Resposta à RQ: "Sim, grafo ajuda em X% dos casos, especialmente norm_ref"
- Repo: github.com/.../legia-graphrag (tag: paper-experiment-v1)
- Comandos: `pip install -r requirements.txt && python main.py migrate && python scripts/run_evaluation.py --full`
- QR code do repo

## Layout sugerido

- **Beamer** (LaTeX) com tema SBC
- **Marp** (Markdown → PDF) com tema customizado
- **Reveal.js** (HTML) se quiser interatividade
- Figuras PNG vetoriais (matplotlib com `dpi=300` para impressão)
