# Implementação e evidências — 27/11/2026

## Escopo aplicado

- `tests/normative_emissao_fixtures.py`: contextos de base e temporário exclusivo, fixture `tmp_path` importada somente nos dois módulos sintéticos que desviavam o destino, helper de snapshot externo.
- `tests/conftest.py`: preparação autouse restrita aos arquivos `test_normative_cluster_emissao*`, criando a base mesmo quando não existe no CI; não muda o `tmp_path` dos demais módulos.
- `test_normative_cluster_emissao_{sintetica,integracao_sintetica}.py`: importação da fixture local, mantendo todos os casos e asserções existentes.
- `test_normative_cluster_emissao_{leitor,integracao_nucleo}.py`: skip só quando `NORMATIVE_SNAPSHOT` não está no ambiente; caminhos configurados continuam sendo lidos/validados, sem dado fabricado.
- `tests/test_normative_emissao_fixtures.py`: 6 regressões de criação, limpeza, preservação da base compartilhada, raiz padrão e ausência/presença de variável de snapshot.

`base.mkdir(parents=True, exist_ok=True)` prepara a base; `TemporaryDirectory` remove somente a árvore exclusiva criada pelo helper. A base compartilhada só recebe `rmdir` se este contexto a criou e estiver vazia. Não se remove recursivamente `/tmp/opencode` ou conteúdo alheio. Nenhuma edição em produção, CI, requirements ou `.planning/`.

## Verificações locais

Interpretador: `/home/frederico/workspace/legia-graphrag/.venv/bin/python` no worktree 136, Linux, Python 3.12.3/pytest 9.0.3. Sem instalação, nova venv ou provisão Neo4j.

1. `PYTHONPATH=src <interpretador> -m pytest tests/test_normative_emissao_fixtures.py tests/test_normative_cluster_emissao_sintetica.py::test_excecao_interna_convertida_e_copia_removida -q -rs` → **8 passed em 0,06 s**, incluindo os 2 casos OSError/ValueError reproduzidos.
2. `PYTHONPATH=src <interpretador> -m pytest tests/test_normative_cluster_emissao_integracao_nucleo.py tests/test_normative_cluster_emissao_leitor.py tests/test_normative_cluster_emissao_sintetica.py tests/test_normative_cluster_emissao_integracao_sintetica.py tests/test_normative_cluster_emissao_materializacao.py -q -rs` → **194 passed / 11 skipped em 0,32 s**. Os 11 skips são exclusivamente `insumo externo ausente: NORMATIVE_SNAPSHOT nao configurado`; as 18 falhas sintéticas anteriores passam sem relaxar a guarda.

## Integridade

Comparação byte a byte de blobs `6084b15:<path>` com o worktree passou. Hashes antes = depois:

| Objeto | SHA-256 |
|---|---|
| v1 | `17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261` |
| v2 | `c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba` |
| léxico | `54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7` |
| stopwords efetivas (189 entradas, 1136 bytes em memória) | `9be1ef71969d341eaf98c20d1addcbd94b1e239e696637501c18ecd052fdbe51` |

Também preservado o fonte `stopwords.py`: `360f0cbaa84906c56e4d562f6afd44eb8c0e3c1d6255731e08b51827bd353ef4`. `git diff bc9b9e0 -- src/ .github/ requirements.txt .planning/` vazio; `git diff --check` aprovado.

## Suíte completa

Comando: `PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/ -q -rs`. O único acréscimo ao comando obrigatório é `-rs`, para listar motivos dos skips sem selecionar/excluir testes. Log local: `/tmp/opencode/normative-harness-fixed-pytest.log`.

**Resultado final: exit 0, 2545 casos = 2527 passed + 0 failed + 18 skipped; 475 subtests passed, 8 warnings, 73,64 s.** Os 6 casos a mais que na execução anterior são as novas regressões do helper, todos aprovados; as 18 falhas sintéticas foram corrigidas do lado de teste, e os 11 casos de snapshot externo continuam coletados e condicionados, não removidos.

Skips por motivo, conforme `-rs`:

| Casos | Origem | Motivo |
|---:|---|---|
| 11 | `tests/normative_emissao_fixtures.py:44`, chamados pelos 10 parâmetros de `test_vertical_registro_vivo` e `test_snapshot_integral` | insumo externo ausente: NORMATIVE_SNAPSHOT nao configurado |
| 1 | `tests/test_normative_cluster_leitura_segura.py:72` | modo dos ancestrais externos nao integra o contrato |
| 5 | `_pytest/unittest.py:502` (skips de integração existentes) | Neo4j local indisponível |
| 1 | `tests/test_vector_retriever.py` | teste de integração: requer Neo4J autenticado e Ollama em rede local |

**Ressalva explícita sobre a meta de skips:** 17 são insumo externo/infra; 1 é skip histórico de contrato, não Neo4j nem falta de insumo. Ele já existia antes da correção e foi preservado sem ampliar o escopo; não foi removido nem rotulado como infraestrutura para artificialmente cumprir a meta. Nenhum novo skip sintético introduzido. Os 8 warnings são os 6 avisos de Gradio theme/launch e os 2 avisos runpy já observados anteriormente.

## Fechamento local

Tarefa 2.5 da consolidação marcada após zero falhas; 1.1 e 3.x continuam desmarcadas por falta de autorização de publicação. Ambas changes permanecem ativas até o fluxo pós-merge autorizado. Nenhum push/PR/merge remoto, pacote instalado, snapshot fabricado ou servidor provisionado.

## Follow-up de review da PR #466

Após autorização posterior de publicação, a PR foi aberta para main. O review `PRRT_kwDORlYhpM684Vwv` apontou que imports analíticos em `src/normative_cluster/__main__.py` impediam `versoes` de emitir o diagnóstico documentado em ambiente incompleto. Autorização específica do orquestrador 133 (`session-send:79745e44-b48f-41cd-b258-212d32319cb1`) permite alterar exclusivamente esse arquivo de produção e seu teste de versões; a guarda e demais produção permanecem fora do escopo.

Operadores e exceções de comparação, vetorização, viabilidade e preparação de relações agora são importados nos seus handlers, depois de `parse_args`. Assim `versoes`, ajuda global e ajuda dos subcomandos não precisam importar bibliotecas analíticas. Não há contrato novo: restaura-se diagnóstico de dependência ausente com código 2 já documentado, portanto `skip_specs: true` continua válido.

Regressão de subprocesso inicia um interpretador novo, instala um bloqueador real de imports para sklearn/numpy/scipy/networkx/pandas (sem stubs ou módulos pré-carregados), simula metadados ausentes de scikit-learn e executa o entrypoint via `runpy`. Confere código 2 e diagnóstico sem traceback para `versoes --json`, e código 0 para as seis ajudas, sem tentar importar análise. Não depende de sklearn instalado. `test_normative_cluster_versoes.py` e `test_normative_cluster_cli.py`: **23 passed, 17 subtests passed em 0,63 s** no interpretador existente.

Conforme orientação posterior, registrar evidência no thread, mas deixar sua resolução ao revisor; não resolver automaticamente.

## Follow-up de CI: NetworkX 3.7 e pytest 9.2.0

Runs `46040962261` e `46044035684` falharam nos mesmos 5 casos. No segundo (head `8842b86`): **5 failed, 2523 passed, 18 skipped, 482 subtests passed, 57,43 s**. Não confundir sucesso local com aprovação do head no runner.

### Causa demonstrada de cada falha fstat

Diagnóstico independente antes da correção: pytest **9.2.0** carregado de sua instalação existente, dependências da venv do usuário apenas em leitura; as quatro injeções originais reproduziram **4 failed e 1 error de captura subsequente, 2,14 s**. Um plugin temporário de `sys.setprofile` (fora do repositório) registrou a pilha em cada entrada dos mocks, sem substituir sua lógica. Artefatos locais: `/tmp/opencode/pr466-fstat-probe.log` e `/tmp/opencode/pr466-fstat-call-provenance-before.json`.

O novo `FDCapture.snap()` em pytest 9.2.0 executa `os.fstat(self.tmpfile.fileno()).st_size` antes de ler a captura; pytest 9.0.3 não fazia essa chamada. O monkeypatch global continuava ativo no fim da fase call, antes do teardown da fixture monkeypatch. Por isso atingia também o fd de captura **6**, que não era o fd-alvo da operação. Não é inferência sobre Python ou sobre a guarda:

| Teste | Injeção alcançada por `capture.py:595` | Exceção que escapou |
|---|---|---|
| `test_fstat_falha_sem_vazar[True]` | `falha(fd=6)`, modo persistente | `OSError: fstat falhou` |
| `test_descritores_fechados_sem_chmod_ou_vazamento[fstat]` | `fstat_spy(fd=6)`; arquivo de captura também é regular | `OSError: SEGREDO-CONTROLE` |
| `test_fstat_falho_fecha_fd` | `falhar(*a)` chamado por `FDCapture.snap`, fora de `_ler` | `RuntimeError: bug fstat` |
| `test_fstat_falha_fecha_fd` | `falhar(_fd=6)` chamado por `FDCapture.snap`, fora de `DiretorioExecucao.ler` | `OSError: falha sintetica` |

Pilha comum real (fase de captura pós-call, não corpo da operação nem teardown de sua fixture):

```text
mock de fstat em tests/test_normative_cluster_*.py
_pytest/capture.py:595 FDCapture.snap
_pytest/capture.py:712 readouterr
_pytest/capture.py:809 read_global_capture
_pytest/capture.py:873 item_capture
contextlib.py:144 __exit__
_pytest/capture.py:905 pytest_runtest_call
```

Correção somente em testes: usar `SimpleNamespace` como proxy de `os` no namespace de **emissao**, **fontes_leitura**, **leitura_local** (dono da função `_ler` importada pelo leitor) e **diretorio**, respectivamente. O `os` global permanece original, comprovado por asserções de identidade; fechamento, contagem de fds, sanitização e tratamento de resíduos continuam verificados. Não se remove asserção, captura ou teste e não se altera produção.

Após a correção, o mesmo diagnóstico com pytest 9.2.0 e rastreamento produziu **5 passed em 1,94 s** (incluindo a guarda de comunidades): **11 chamadas nos mocks, todas vindas dos operadores-alvo; zero chamadas vindas de `_pytest/capture.py`**. Pilha pós-fix no arquivo `/tmp/opencode/pr466-fstat-call-provenance.json`.

### Causa do teste de comunidades

`networkx>=3.0` permite 3.7, instalado no runner, cujo caso sem arestas não levanta mais a exceção que o teste assumia. O teste foi substituído por verificação do contrato do estudo: modularidade e Louvain não são chamados com `m=0`, e o resultado continua inconclusivo mesmo se a biblioteca retornasse 0, 1 ou NaN. Nenhum pin/lockfile foi aplicado; RISK-05 (reprodutibilidade das dependências sem limite superior) continua decisão do usuário.

### Ambiente descartável e verificação integral

`python3 -m venv /tmp/ci-env` e `/tmp/ci-env/bin/python -m pip install -r requirements.txt pytest` iniciados fora do repositório, sem modificar a venv do usuário. A instalação inclui downloads CUDA transitivos de torch, sem mudar requirements para evitá-los. Resultados integrais serão registrados após a instalação e execução, sem estimar aprovação.

Com as cinco correções somente em testes aplicadas, suíte integral na venv **inalterada do usuário** (`PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/ -q -rs`): **2528 passed, 0 failed, 18 skipped, 485 subtests passed, 8 warnings, 60,79 s** (2546 casos, exit 0). Os motivos dos 18 skips permanecem os mesmos (11 snapshot, 5 Neo4j local, 1 Neo4j/Ollama, 1 contrato ancestral externo).

Verificação exploratória adicional (pytest 9.2.0 sobre dependências existentes, não apresentada como venv CI completa): os corpos dos 2528 testes passaram, mas houve 13 erros de teardown no módulo de materialização. Outros mocks globais desse mesmo módulo (`os.open`/`os.close`) atingiam a limpeza de `tempfile` antes da restauração, pelo mesmo problema de alcance da injeção. A fixture autouse **local a esse módulo** agora fornece um proxy compartilhado somente entre teste e operador de emissão. `tempfile`, captura do pytest e `os` global mantêm suas implementações reais; os testes continuam injetando e verificando os mesmos erros no operador. Essa extensão de isolamento não altera produção nem contorna cleanup. Log histórico: `/tmp/opencode/pr466-pytest92-full-diagnostic.log` (2528 passed, 18 skipped, 13 errors, 56,05 s).

Após isolamento integral do módulo, duas execuções completas concorrentes confirmaram ausência também de erros de teardown:

- Venv inalterada do usuário / pytest 9.0.3: **2528 passed, 0 failed, 0 errors, 18 skipped, 485 subtests, 8 warnings, 92,32 s**. Log `/tmp/opencode/pr466-user-venv-isolated.log`.
- Diagnóstico com pytest 9.2.0 e dependências existentes: **2528 passed, 0 failed, 0 errors, 18 skipped, 485 subtests, 8 warnings, 91,24 s**. Log `/tmp/opencode/pr466-pytest92-full-isolated.log`. Esta segunda execução comprova compatibilidade do harness com o pytest novo, mas não substitui o ambiente descartável com todas as dependências atualizadas.

A primeira instalação integral descartável terminou com **exit 2**, `ReadTimeoutError` de `files.pythonhosted.org`, antes de instalar os pacotes (ambiente ainda com 16 MB). Não foi execução de teste nem defeito do branch. Retentativa autorizada da mesma instalação com `--timeout 120 --retries 5`, reaproveitando cache, sem pins, índices alternativos, alteração de requirements ou da venv do usuário; log `/tmp/opencode/pr466-ci-env-install-retry.log`.

A retentativa **concluiu com exit 0**. Ambiente `/tmp/ci-env` confirmado: Python 3.12.3, NetworkX **3.7**, pytest **9.2.0**, Gradio 6.32.0, NumPy 2.5.5, scikit-learn 1.9.1 e Neo4j 6.4.1. A versão patch do Python local difere da 3.12.16 do runner; não se afirma identidade completa do host.

Reprodução original também nesse ambiente, sem desfazer alterações enquanto a suíte final roda: extraídos **somente os cinco módulos originais de `8842b86`** por `git archive` para diretório exclusivo em `/tmp/opencode/pr466-baseline-7XAik8`, mantendo imports da produção do worktree. Com `-x --tb=long -rA`, NetworkX reproduz `ZeroDivisionError not raised`: **1 failed em 1,07 s**. Os quatro testes fstat originais executados separadamente com `--tb=long -rA` e o plugin de perfil reproduzem **4 failed em 1,94 s**; pilhas dos quatro passam por `/tmp/ci-env/.../_pytest/capture.py:595 snap → readouterr → read_global_capture`, confirmando novamente captura pós-call, antes do teardown, não falha do código que deveria capturar a exceção. Logs `/tmp/opencode/pr466-ci-env-baseline-{x,fstat}.log` e proveniência `/tmp/opencode/pr466-ci-env-baseline-fstat-provenance.json`.

Os **cinco casos corrigidos** no worktree, com o mesmo interpretador e `-x --tb=long -rA`: **5 passed em 1,68 s**. Log `/tmp/opencode/pr466-ci-env-five-fixed.log`. Suíte integral descartável iniciada com `PYTHONPATH=src /tmp/ci-env/bin/python -m pytest tests/ -q -rs`, sem filtros, resultados a seguir.

**Resultado integral final no `/tmp/ci-env`: exit 0, 2546 casos = 2528 passed + 0 failed + 18 skipped; 0 errors, 485 subtests passed, 8 warnings, 59,49 s.** Log `/tmp/opencode/pr466-ci-env-full-fixed.log`. Junto à execução final da venv do usuário (2528 passed, 18 skipped, 485 subtests, 92,32 s), satisfaz a validação nas duas venvs sem instalar nada na venv do usuário. Skips e avisos mantêm os motivos já discriminados. Fica pendente apenas aprovação do novo head no `tests.yml` remoto; não declarar CI verde antes de seu resultado.

## Resultado remoto confirmado

Commit `e049f41316ea4980483c2f9b188250fe076d7021` publicado na PR #466. **Run `46049808525` do workflow Tests (`tests.yml`) concluído com success**: único check `pytest`, iniciado 18:29:10Z, concluído 18:33:16Z, **4m06s**. URL: https://github.com/frederico-mello/legia-graphrag/actions/runs/46049808525/job/140678037544.

Log real do runner: **2528 passed, 0 failed, 18 skipped, 485 subtests passed, 8 warnings, 61,72 s**. O tempo da suíte não é a duração total do job. Nenhum outro check apareceu nesse SHA. Correções de review/CI e verificação nas duas venvs concluídas; este registro e os checkboxes são follow-up documental sem código, cujo CI será reconfirmado. Resolução do thread continua com o revisor e merge não está autorizado.
