## Why

O harness de avaliação atual do `graphrag-paper-evaluation` executa 810 runs com LLM completo (keywords + retrieval + answer generation via OpenRouter), levando 8,5 min/run = **~5 dias para completar** a avaliação completa. Isso é inviável para um prazo de 1 semana. A pergunta científica principal — "qual α maximiza a qualidade do retrieval?" — pode ser respondida sem o LLM, medindo apenas a qualidade das normas recuperadas por cada configuração.

## What Changes

- **NEW** Script `scripts/build_norma_lookup.py`: faz uma única query Cypher para ler o primeiro chunk (split=0) de cada Norma, parseia o cabeçalho longo (ex: "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982") para extrair (tipo, número, ano) canônico, e persiste um mapa `id_norma → Citation` em JSON (`data/eval/norma_lookup.json`). ~30s, uma vez só, idempotente.

- **NEW** Método `evaluate_retrieval_only()` no `harness.py` ou em script separado: para cada (pergunta, α), executa o retrieval pipeline SEM o step de LLM (apenas sanitize + extract entities + retrieve), mapeia `chunk.norma_id` → `Citation` via lookup, compara com ground truth, e salva métricas (recall/precision/F1 + latency). Sem custo de OpenRouter, sem variância de LLM.

- **MODIFY** Parser de citações em `src/evaluation/metrics.py`: estende os regexs para reconhecer formato longo (`RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982`), mantendo compatibilidade com formato curto (`Res 9/2024`). Adiciona ~4 patterns por tipo de norma (um para formato longo, mantendo o curto existente).

- **NEW** Script `scripts/run_retrieval_eval.py`: CLI que dispara a avaliação retrieval-only com flags `--alphas` (default 6 pontos) e `--in-scope-only`. Gera CSV + Markdown + figuras (f1_vs_alpha) ao final.

- **MODIFY** O `run_evaluation.py --full` existente: opcionalmente chama o retrieval-only primeiro para obter a curva F1-vs-α rapidamente, depois executa apenas os 3 modos canônicos com LLM (1 réplica cada, 162 runs) para medir qualidade da resposta final. Assim o experimento completo vai de 810 runs (5 dias) para 162 runs (~14h com 1 worker, ou ~3h com 5 workers + keyword LLM barato).

## Capabilities

### New Capabilities
- `fast-retrieval-eval`: avaliação retrieval-only do GraphRAG que mede F1 de citações de normas recuperadas sem chamar o LLM, usando um lookup pré-computado `id_norma → Citation`. Permite varredura completa de 6 valores de α em ~5 minutos (54 perguntas × 6 alphas × ~1s/run), sem custo de API e sem variância de LLM.

### Modified Capabilities
Nenhuma. Não existem specs anteriores em `openspec/specs/` para modificar.

## Impact

**Código novo**:
- `scripts/build_norma_lookup.py`: constrói lookup `id_norma → Citation` (~30s)
- `scripts/run_retrieval_eval.py`: CLI para avaliação retrieval-only
- `src/evaluation/harness.py`: adiciona método `run_retrieval_only()`

**Código modificado**:
- `src/evaluation/metrics.py`: adiciona patterns de formato longo ao parser de citações
- `scripts/run_evaluation.py`: integração opcional com retrieval-only via flag `--retrieval-only`

**Dados novos**:
- `data/eval/norma_lookup.json`: mapa id_norma → Citation (26.485 entradas, ~1 MB)

**Dependências novas**: Nenhuma (usa regex stdlib + Neo4j driver existente).

**Riscos**:
- Cobertura do lookup: ~30% das normas não têm cabeçalho parseável no primeiro chunk (pag-*, normas sem header). Nesses casos, o match será por fuzzy-search no ementa em vez de por header. Impacto: falsos negativos no recall.
- Artigos implícitos: o ground truth contém "art 11" em algumas entradas, mas o retrieval-only não tem como verificar artigos específicos (apenas normas). Impacto: recall ligeiramente subestimado.
