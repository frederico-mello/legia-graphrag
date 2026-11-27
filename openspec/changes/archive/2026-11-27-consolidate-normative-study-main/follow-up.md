# Follow-up pós-merge — 27/11/2026

- PR #466 mergeada em `bcff67c70133ccc5cc178f3bbc98a6b13c8b5bbb`, base deste follow-up. `tests.yml` verde em 4m6s no run `46049808525` (head `e049f41`); check final da PR também SUCCESS (run `46050488990`).
- CLI executado após merge: `openspec archive consolidate-normative-study-main --yes` e `openspec archive fix-normative-suite-test-harness --yes`, ambos com status Complete.
- `openspec validate --archived --strict`: ambos os novos arquivos aprovados. Três falhas históricas fora do escopo: `2026-06-30-fast-retrieval-eval` (1 tarefa), `2026-07-01-add-inception-llm-provider` (1) e `2026-07-25-graphrag-paper-evaluation` (11).
- `openspec validate --all --strict`: 14 aprovados, 1 falha preexistente em `corpus-statistics` (textos longos tratados como warnings/strict). Nenhuma correção fora do escopo.
- Suíte: `PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/ -q -rs`: **2528 passed, 18 skipped, 485 subtests passed, 8 warnings, 66,87 s**, zero falhas.
- Project 35 consultado: #452–#455 permanecem A Fazer. Publicação não comprova todos os critérios das issues; sem alteração de status ou datas. Fase 2 pronta para planejamento, não concluída.
- Sorteio, julgamentos humanos, 2.7/2.8/2.9 e D10 continuam pendentes; Frente B não retomada. D10 bloqueia somente 4.6 conforme regras, sem nova decisão aqui.
- Nenhuma alteração de código, testes, CI ou bytes congelados; mudanças restritas a planejamento e arquivamento documental.
