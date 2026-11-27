# Tasks

## 1. Harness de emissão

- [x] 1.1 Criar fixtures de base/temporários sob `/tmp/opencode`, ajustar mocks de emissão e verificar criação a partir de base ausente, limpeza própria e os dois casos de `test_excecao_interna_convertida_e_copia_removida`; registrar comando e resultado. Verificação: `PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/test_normative_emissao_fixtures.py tests/test_normative_cluster_emissao_sintetica.py::test_excecao_interna_convertida_e_copia_removida -q -rs`: 8 passed em 0,06 s (6 regressões de helper e os 2 casos OSError/ValueError).
- [x] 1.2 Condicionar os 11 testes de snapshot externo com skip explícito só para variável ausente, mantendo validação de insumo informado; verificar módulos afetados com motivos dos skips e registrar resultado. Verificação: os 5 módulos de emissão (integracao_nucleo, leitor, sintetica, integracao_sintetica, materializacao) passaram com 194 passed/11 skipped em 0,32 s, todos os skips com “insumo externo ausente: NORMATIVE_SNAPSHOT nao configurado”; regressão do helper confirma que caminho informado inexistente continua gerando FileNotFoundError, sem fabricação ou skip.

## 2. Integração e evidências

- [x] 2.1 Executar suíte completa com interpretador existente e listar total/passed/failed/skipped e motivos; verificar 0 falhas sem mascarar novos problemas e registrar em implementation.md. Verificação: 2545 casos = 2527 passed + 0 failed + 18 skipped, 475 subtests passed, 8 warnings, 73,64 s; motivos completos em implementation.md. Só os 11 skips de snapshot foram introduzidos; os 7 históricos foram preservados.
- [x] 2.2 Conferir quatro hashes congelados e diff sem produção/CI/.planning, validar ambas changes com `--strict`, atualizar execution.md da consolidação e marcar 2.5 somente se houver 0 falhas; verificar commit local restrito aos testes/artefatos autorizados. Verificação: hashes e bytes idênticos a 6084b15, diff em src/.github/requirements/.planning vazio; ambas validações strict e diff-check aprovados. execution.md atualizado, 2.5 marcada com suíte exit 0; alterações locais restritas a testes e artefatos das duas changes.

## 3. Follow-up da PR #466

- [x] 3.1 Atender review PRRT_kwDORlYhpM684Vwv com imports analíticos lazy no CLI e regressão em subprocesso para código 2/diagnóstico e ajuda sem dependências; verificar testes de versões/CLI e publicar resposta, deixando resolução ao revisor. Evidência: commit `8842b86` publicado, 23 passed/17 subtests em 0,63 s; resposta https://github.com/frederico-mello/legia-graphrag/pull/466#discussion_r4722298161.
- [x] 3.2 Reproduzir as cinco falhas do CI, demonstrar fase/pilha dos quatro mocks fstat, corrigir somente testes e verificar cinco casos no ambiente descartável com pytest 9.2.0/NetworkX 3.7; registrar em implementation.md sem pin de dependências. Evidência: snapshots imutáveis dos cinco testes de `8842b86` via git archive fora do repo reproduzem 1 failed com -x (NetworkX) e 4 failed separados com rastreamento, todos fstat escapando em FDCapture.snap pós-call; cinco testes corrigidos no worktree passam em 1,68 s no `/tmp/ci-env`.
- [x] 3.3 Rodar suíte integral no ambiente descartável e na venv existente, conferir hashes, validar, commitar/publicar testes e verificar `tests.yml` do novo head; registrar contagens e conclusão/duração reais, sem merge. Evidência: ambas venvs com 2528 passed/0 failed/errors/18 skipped, 485 subtests (59,49 s descartável; 92,32 s usuário); commit de testes `e049f41` publicado. Run `46049808525` no mesmo SHA: success, job 4m06s; runner 2528 passed/18 skipped/485 subtests em 61,72 s. Hashes preservados e ambas strict aprovadas. Fechamento somente documental terá check reconfirmado antes de merge; merge não autorizado.

## Workflow follow-up

- Sem push, PR, merge remoto ou arquivamento nesta execução; publicação depende de autorização explícita. Arquivar após merge autorizado.
