# Tabela Primária — Métricas por Modo de Retrieval

Cada linha agrega todas as perguntas (com réplicas) sob um modo. Métricas: precision/recall/F1 (citações) + latência (s) + coverage.

| Modo | n | Precision (μ ± σ) | Recall (μ ± σ) | F1 (μ ± σ) | Latência p50 (s) | Latência p95 (s) | Coverage | Error rate |
|---|---|---|---|---|---|---|---|---|
| retrieval_only | 486 | 0.102 ± 0.239 | 0.195 ± 0.389 | 0.122 ± 0.264 | 3.00 | 13.27 | 20.8% | 0.0% |

## Tabela por Categoria de Pergunta

| Categoria | Modo | n | F1 (μ) | Precision (μ) | Recall (μ) |
|---|---|---|---|---|---|
| legislacao | retrieval_only | 486 | 0.122 | 0.102 | 0.195 |