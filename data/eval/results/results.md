# Tabela Primária — Métricas por Modo de Retrieval

Cada linha agrega todas as perguntas (com réplicas) sob um modo. Métricas: precision/recall/F1 (citações) + latência (s) + coverage.

| Modo | n | Precision (μ ± σ) | Recall (μ ± σ) | F1 (μ ± σ) | Latência p50 (s) | Latência p95 (s) | Coverage | Error rate |
|---|---|---|---|---|---|---|---|---|
| ablation | 101 | 0.378 ± 0.411 | 0.507 ± 0.482 | 0.411 ± 0.415 | 603.34 | 606.75 | 55.4% | 0.0% |
| graph | 15 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 9.84 | 604.23 | 0.0% | 0.0% |
| hybrid | 15 | 0.047 ± 0.131 | 0.033 ± 0.085 | 0.037 ± 0.097 | 603.09 | 606.30 | 13.3% | 0.0% |
| retrieval_only | 486 | 0.100 ± 0.238 | 0.191 ± 0.386 | 0.120 ± 0.262 | 2.68 | 9.58 | 20.4% | 0.0% |
| vector | 18 | 0.074 ± 0.237 | 0.069 ± 0.233 | 0.071 ± 0.234 | 29.86 | 606.21 | 11.1% | 0.0% |

## Tabela por Categoria de Pergunta

| Categoria | Modo | n | F1 (μ) | Precision (μ) | Recall (μ) |
|---|---|---|---|---|---|
| legislacao | retrieval_only | 486 | 0.120 | 0.100 | 0.191 |
| outros | ablation | 101 | 0.411 | 0.378 | 0.507 |
| outros | graph | 15 | 0.000 | 0.000 | 0.000 |
| outros | hybrid | 15 | 0.037 | 0.047 | 0.033 |
| outros | vector | 18 | 0.071 | 0.074 | 0.069 |