# Tasks

## 1. Harness de emissão

- [x] 1.1 Criar fixtures de base/temporários sob `/tmp/opencode`, ajustar mocks de emissão e verificar criação a partir de base ausente, limpeza própria e os dois casos de `test_excecao_interna_convertida_e_copia_removida`; registrar comando e resultado. Verificação: `PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/test_normative_emissao_fixtures.py tests/test_normative_cluster_emissao_sintetica.py::test_excecao_interna_convertida_e_copia_removida -q -rs`: 8 passed em 0,06 s (6 regressões de helper e os 2 casos OSError/ValueError).
- [x] 1.2 Condicionar os 11 testes de snapshot externo com skip explícito só para variável ausente, mantendo validação de insumo informado; verificar módulos afetados com motivos dos skips e registrar resultado. Verificação: os 5 módulos de emissão (integracao_nucleo, leitor, sintetica, integracao_sintetica, materializacao) passaram com 194 passed/11 skipped em 0,32 s, todos os skips com “insumo externo ausente: NORMATIVE_SNAPSHOT nao configurado”; regressão do helper confirma que caminho informado inexistente continua gerando FileNotFoundError, sem fabricação ou skip.

## 2. Integração e evidências

- [x] 2.1 Executar suíte completa com interpretador existente e listar total/passed/failed/skipped e motivos; verificar 0 falhas sem mascarar novos problemas e registrar em implementation.md. Verificação: 2545 casos = 2527 passed + 0 failed + 18 skipped, 475 subtests passed, 8 warnings, 73,64 s; motivos completos em implementation.md. Só os 11 skips de snapshot foram introduzidos; os 7 históricos foram preservados.
- [x] 2.2 Conferir quatro hashes congelados e diff sem produção/CI/.planning, validar ambas changes com `--strict`, atualizar execution.md da consolidação e marcar 2.5 somente se houver 0 falhas; verificar commit local restrito aos testes/artefatos autorizados. Verificação: hashes e bytes idênticos a 6084b15, diff em src/.github/requirements/.planning vazio; ambas validações strict e diff-check aprovados. execution.md atualizado, 2.5 marcada com suíte exit 0; alterações locais restritas a testes e artefatos das duas changes.

## Workflow follow-up

- Sem push, PR, merge remoto ou arquivamento nesta execução; publicação depende de autorização explícita. Arquivar após merge autorizado.
