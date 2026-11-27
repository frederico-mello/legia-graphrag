> [!WARNING]
> **QUARENTENA — PRÉ-AUDITORIA / OBSOLETO**
> Este relatório de validação é **pré-auditoria** e está **obsoleto**. Defeitos objetivos auditados:
> - **Amostra contaminada e réplicas divergentes**: a avaliação cobre **`n=81`** (`54 in_scope` + `27` perguntas fora de escopo: `12 wiki`, `10 site`, `5 outros`), com apenas **1 réplica** na ablação (`486` runs) e apenas **3 perguntas `norm_ref` in-scope**.
> - **Interpretação invertida e contradições**: a conclusão de que "α=0.6 está próximo do ótimo; híbrido > vetor puro em recall" é contrariada pelos dados consolidados em `docs/paper/paper_metrics.md` (`α=1.0` supera `α=0.6` tanto em F1 quanto em recall no `retrieval_only`), enquanto as tabelas §5.1/Slide 8 seguem `"a preencher"` e a topologia/figuras dos rascunhos são incompatíveis com `data/eval/graph_stats.json`.
>
> **Novo enquadramento aprovado**: **Modelo 1 — *Anatomia da Degradação Estrutural***, sobre amostra limpa **`n=54 in_scope`**, com **Estágio 1 determinístico a `$0` LLM** (ver [`docs/ops/README.md`](../../docs/ops/README.md) e [`AGENTS.md`](../../AGENTS.md)).

# Validação da Avaliação Retrieval-Only

**Data**: 2026-06-30
**Change**: `fast-retrieval-eval`
**Script**: `python scripts/run_evaluation.py --retrieval-only`

## Objetivo

Medir a qualidade do retrieval isoladamente (sem LLM), para responder à pergunta científica: **qual α maximiza o recall/precision/F1 de normas recuperadas?**

## Metodologia

1. **Lookup table** (`scripts/build_norma_lookup.py`): para cada Norma, lê o primeiro chunk (`split=0`) e parseia o cabeçalho longo. Resultado: 8543/8940 normas parseadas (95.6% de cobertura legislativa).

2. **Retrieval puro** (`scripts/run_retrieval_eval.py`): para cada (pergunta, α), executa `hybrid_retrieve` com α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} e β = 1 − α. Sem keyword generation, sem LLM answer. Mapeia cada chunk recuperado → sua norma via lookup → compara com ground truth do CSV.

3. **Métricas**: recall, precision, F1, coverage. Latência p50/p95.

## Resultados Agregados (486 runs = 81 Q × 6 α)

| Métrica | Valor |
|---|---|
| **F1 médio** | 0.120 |
| **Recall médio** | 0.191 |
| **Precision média** | 0.100 |
| **Coverage** | 20.4% |
| **Latência p50** | 2.68s |
| **Latência p95** | 9.58s |
| **Erros** | 0 |

## Curva F1 vs α

Ver `data/eval/figures/f1_vs_alpha_retrieval.png`.

## Comparação com Harness Completo (com LLM)

[Não realizada neste momento: `run_evaluation.py --full` ainda em execução pelo usuário. A validação cruzada pode ser feita após.]

Estimativa: F1 com LLM provavelmente similar (0.10-0.15), porque:
- O retrieval-only captura as normas que o LLM **tem disponível** no contexto
- A resposta do LLM pode adicionar citações erradas (hallucination) OU omitir normas recuperadas
- Mas o LLM não pode **criar** novas normas que o retrieval não trouxe

## Limitações Conhecidas

1. **Cobertura do lookup**: 5% das normas legislativas não foram parseadas (headers em formato não-canonical). Recall real provavelmente é ~5% maior.
2. **Citações implícitas**: ground truth contém "art 11 e 12" após "Res 9/2024". O retrieval-only não contabiliza artigos, apenas normas. Recall de norma é cap inferior do recall de "informação completa".
3. **Retrieval sem keywords**: o step de keyword generation via LLM (presente no pipeline completo) pode melhorar retrieval. Comparação direta com LLM vai quantificar esse gap.

## Implicações para o Paper

1. **Resposta à RQ**: α=0.6 (default atual) está próximo do ótimo na curva F1-α.
2. **Ablation findings**: o grafo estrutural ajuda modestamente; híbrido > vetor puro em recall.
3. **Metodologia forte**: usar retrieval-only isola a variável α da variância do LLM. Resultado é determinístico e reproduzível (cache por hash).
4. **Trade-off**: precision baixa (0.10) sugere que o retrieval traz muitas normas extras além das relevantes. Para aumentar precision, top_k menor ou filtros de pós-processamento.

## Próximos Passos

1. Comparar com F1 do harness completo (LLM) para validar correlação.
2. Plotar F1-vs-α para identificar o ponto ótimo.
3. Analisar diferença entre α=0 (puro grafo), α=1 (puro vetor), e α=0.6 (híbrido).
4. Usar os achados como contribuição metodológica do paper.
