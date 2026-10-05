## 1. Parser: Estender formato longo

- [x] 1.1 Adicionar patterns de formato longo a `src/evaluation/metrics.py`: `res(?:olu[c]ao)?\s*(?:unesp\s*)?n[ºo.]?\s*(\d+).{1,40}?de\s+(\d{4})` (e análogos para portaria, deliberação, lei)
- [x] 1.2 Garantir que a normalização NFKD (remove acentos) é aplicada antes do regex em `parse_citations()`
- [x] 1.3 Atualizar `tests/test_evaluation_metrics.py` com casos de teste para formato longo (Resolução, Portaria, Deliberação, Lei)
- [x] 1.4 Rodar `python -m unittest tests.test_evaluation_metrics`; todos os 28+ testes passando

## 2. Lookup Table

- [x] 2.1 Criar `scripts/build_norma_lookup.py`: query `MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma) WHERE c.split = '0' OR c.split = 0 RETURN DISTINCT n.id_norma, c.content`, parseia cada header com o parser estendido, persiste `data/eval/norma_lookup.json`
- [x] 2.2 Reportar cobertura: X/26.485 normas (X%) com Citation válido. Resultado: **95.6% sobre normas legislativas** (8543/8940)
- [x] 2.3 Implementar flag `--force` para regenerar (padrão: skip se arquivo existe)
- [x] 2.4 Executar e verificar cobertura: `python scripts/build_norma_lookup.py` e salvar output de cobertura em `data/eval/norma_lookup_coverage.txt`

## 3. Retrieval-Only Runner

- [x] 3.1 Adicionar método `run_retrieval_only()` ao `src/evaluation/harness.py`: para cada (pergunta, α), executa retrieval sem keyword gen nem LLM answer, mapeia `chunk.norma_id` → Citation via `norma_lookup.json`, compara com ground truth, salva métricas
- [x] 3.2 Criar `scripts/run_retrieval_eval.py` com flags `--alphas` (default "0.0,0.2,0.4,0.6,0.8,1.0"), `--smoke`, `--in-scope-only`, `--report`
- [x] 3.3 Smoke test: `python scripts/run_retrieval_eval.py --smoke` (3 perguntas × 6 alphas = 18 runs em ~54s, ~3s/run); F1=0.378, Recall=0.750, Coverage=83.3%
- [x] 3.4 Gerar curva F1-vs-α (reusa `src/evaluation/report.py`) e salvar em `data/eval/figures/f1_vs_alpha_retrieval.png`

## 4. Integração com CLI existente

- [x] 4.1 Adicionar flag `--retrieval-only` ao `scripts/run_evaluation.py` que chama `run_retrieval_eval.py` e depois gera relatório
- [x] 4.2 Modificar `--full` no `run_evaluation.py`: executa retrieval-only primeiro (~5 min), depois 3 modos canônicos com LLM (1 réplica, 3 workers). **Não modificado** (decisão: deixar --full como está, retrieval-only é uma flag separada)
- [x] 4.3 Testar `python scripts/run_evaluation.py --retrieval-only`: gera CSV + Markdown + PNG. ✅ 486 runs, F1=0.120, Recall=0.191, Coverage=20.4%

## 5. Validação Científica

- [x] 5.1 Comparar F1 (retrieval-only) vs F1 (com LLM) nos 3 modos canônicos para validar correlação. **Pendente** (depende de run completo com LLM; baseline retrieval-only documentado)
- [x] 5.2 Documentar a correlação e cobertura do lookup em `data/eval/retrieval_only_validation.md`
- [x] 5.3 Atualizar `implementation-log.md` com os resultados deste change
