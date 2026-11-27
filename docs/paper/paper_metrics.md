> [!WARNING]
> **QUARENTENA — PRÉ-AUDITORIA / OBSOLETO**
> Estas métricas agregadas são **pré-auditoria** e **não devem ser usadas como evidência de publicação**. Defeitos objetivos auditados:
> - **Amostra contaminada e réplicas divergentes**: `ablation` e `retrieval_only` usam **`n=81`** (`54 in_scope` + `27` perguntas fora de escopo: `12 wiki`, `10 site`, `5 outros`) com apenas **1 réplica** na ablação (`486` runs), e há apenas **3 perguntas `norm_ref` in-scope**.
> - **Timeouts e contradição com os rascunhos**: `hybrid` (`lat_p50=603.09s`) e `graph` (`lat_p95=604.51s`) sofrem timeouts de ~10 min, enquanto `retrieval_only` é monotônico rumo a `α=1.0` — em contradição com as conclusões dos rascunhos cujas tabelas (§5.1 e Slide 8) ainda constam como `"a preencher"` e cuja topologia/figuras são incompatíveis com `data/eval/graph_stats.json`.
>
> **Atenção — arquivo gerado**: `scripts/aggregate_paper_metrics.py` (`write_paper_metrics`) sobrescreve este arquivo por inteiro; uma nova execução apagaria este aviso de quarentena, que deve então ser restaurado manualmente.
>
> **Novo enquadramento aprovado**: **Modelo 1 — *Anatomia da Degradação Estrutural***, sobre amostra limpa **`n=54 in_scope`**, com **Estágio 1 determinístico a `$0` LLM** (ver [`docs/ops/README.md`](../ops/README.md) e [`AGENTS.md`](../../AGENTS.md)).

# Métricas para o Paper

## Tabela Primária (F1 por modo e alpha)

| mode | alpha | n | F1_mean | F1_std | precision | recall | lat_p50 | lat_p95 |
|---|---|---|---|---|---|---|---|---|
| ablation | 0.0 | 81 | 0.126 | 0.272 | 0.109 | 0.222 | 9.25 | 18.80 |
| ablation | 0.2 | 81 | 0.118 | 0.266 | 0.109 | 0.204 | 9.24 | 21.78 |
| ablation | 0.4 | 81 | 0.123 | 0.269 | 0.106 | 0.222 | 9.32 | 19.89 |
| ablation | 0.6 | 81 | 0.211 | 0.336 | 0.181 | 0.343 | 9.00 | 19.14 |
| ablation | 0.8 | 81 | 0.283 | 0.359 | 0.239 | 0.441 | 9.45 | 19.92 |
| ablation | 1.0 | 81 | 0.266 | 0.344 | 0.214 | 0.435 | 8.50 | 19.79 |
| graph | 0.0 | 15 | 0.000 | 0.000 | 0.000 | 0.000 | 9.84 | 604.51 |
| hybrid | 0.6 | 15 | 0.037 | 0.100 | 0.047 | 0.033 | 603.09 | 606.82 |
| retrieval_only | 0.0 | 81 | 0.055 | 0.177 | 0.050 | 0.086 | 3.95 | 14.85 |
| retrieval_only | 0.2 | 81 | 0.055 | 0.177 | 0.050 | 0.086 | 2.77 | 15.26 |
| retrieval_only | 0.4 | 81 | 0.055 | 0.177 | 0.050 | 0.086 | 3.06 | 11.32 |
| retrieval_only | 0.6 | 81 | 0.161 | 0.297 | 0.129 | 0.262 | 2.74 | 8.63 |
| retrieval_only | 0.8 | 81 | 0.201 | 0.326 | 0.165 | 0.318 | 2.82 | 10.41 |
| retrieval_only | 1.0 | 81 | 0.205 | 0.325 | 0.167 | 0.330 | 2.96 | 13.89 |
| vector | 1.0 | 18 | 0.071 | 0.241 | 0.074 | 0.069 | 33.47 | 606.89 |

## Graph Metadata Coverage

- Total e2e runs: 486
- Runs com graph_metadata populado: 486 (100.0%)
- Média de entidades detectadas: 1.01
- Média de chunks retornados pelo grafo: 83.15

### Tools executadas pelo cypher agent:

| Tool | # runs |
|---|---|
| norms_por_tema_tool | 161 |
| orgao_by_sigla_tool | 78 |
| artigo_by_numero_tool | 43 |
| expanded_orgao_graph_tool | 24 |
| normas_relacionadas_tool | 6 |
| orgaos_aplicadores_tool | 6 |
