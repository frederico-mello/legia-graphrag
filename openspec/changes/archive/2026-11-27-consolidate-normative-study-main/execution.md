# Execução local — 27/11/2026

## Autorização e refs

Orquestrador 133 autorizou somente 1.2–1.4 e 2.1–2.5 no worktree/branch existentes. Nenhum push, PR, merge remoto, retomada empírica ou atualização de Project/issues foi autorizado. 1.1 e 3.x permanecem pendentes.

- Base: `6084b15d7f95283841c8f4bddda8daf34321f232`.
- HEAD documental inicial: `20fd8a2c3a4cfce757d3aa32010f5dfffb0c30b4`.
- `origin/main` incorporável: `d58c363242f7b11abdb6d0ff66c9c2fc495dc8af`.
- D6: 2 changes locais listadas, sendo estudo hibernado e consolidação ativa; 1 macro-change ativa. AO registra apenas worker 136 em engenharia ativa, com orquestrador 133 idle: 1 worktree de engenharia em execução (2 contando orquestrador). Há 74 worktrees registradas no Git, majoritariamente históricas; não foram equiparadas a trabalho simultâneo, removidas ou encerradas.

## Manifesto antes da integração

Extração read-only de blobs com `git show 6084b15:<path>`, SHA-256 via Python `hashlib`, constantes extraídas com `ast.literal_eval` sem importar código do estudo. Todos os três hashes de arquivos conferem com as respectivas constantes da mesma base.

| Caminho na base | Bytes | SHA-256 antes |
|---|---:|---|
| `src/normative_cluster/congelado/regras_v1.md` | 114472 | `17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261` |
| `src/normative_cluster/congelado/regras_v2.md` | 224545 | `c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba` |
| `src/normative_cluster/lexico_busca.json` | 4384 | `54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7` |
| `src/normative_cluster/stopwords.py` | 3309 | `360f0cbaa84906c56e4d562f6afd44eb8c0e3c1d6255731e08b51827bd353ef4` |

**Stopwords: arquivo-fonte não é a serialização efetiva.** Na base não há `.txt` versionado: `src/normative_cluster/stopwords.py::conteudo_stopwords_efetivas` define `stopwords_efetivas.txt` como 189 palavras em ordem, uma por linha, UTF-8 com LF final. A serialização foi calculada apenas em memória a partir da tupla literal da base: 1136 bytes, SHA-256 `9be1ef71969d341eaf98c20d1addcbd94b1e239e696637501c18ecd052fdbe51`, igual a `STOPWORDS_EFETIVAS_SHA256` em `congelamento.py`. Nenhum arquivo congelado foi gerado ou regravado.

## Integração e conferência depois do merge

Após o commit local de preflight `a3c76e6`, a prévia `git merge-tree --write-tree HEAD origin/main` retornou árvore `71a28ee20516443e7ba3e6e8b67f4b39f475d195`, sem conflitos. `git merge --no-edit origin/main` usou ort e criou `6c8dd0588b2aa3745faa520b4cdac330f89601ab`, sem conflitos, rebase ou cherry-pick. As duas verificações `git merge-base --is-ancestor` para `6084b15` e `d58c363` retornaram sucesso, preservando as duas histórias e os 34 commits exclusivos de main.

Comparação direta com `git show 6084b15:<path>` e bytes do worktree pós-merge passou para os quatro arquivos; a serialização efetiva das stopwords também foi comparada em memória.

| Objeto | SHA-256 depois | Comparação antes/depois |
|---|---|---|
| v1 | `17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261` | bytes idênticos |
| v2 | `c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba` | bytes idênticos |
| léxico | `54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7` | bytes idênticos |
| `stopwords.py` | `360f0cbaa84906c56e4d562f6afd44eb8c0e3c1d6255731e08b51827bd353ef4` | bytes idênticos |
| stopwords efetivas | `9be1ef71969d341eaf98c20d1addcbd94b1e239e696637501c18ecd052fdbe51` | bytes idênticos |

`git ls-tree -r --name-only d58c363 .planning/` lista os 12 arquivos e `git diff d58c363 HEAD -- .planning/` é vazio. Nenhum foi removido ou reescrito.

`git diff 6084b15 HEAD -- openspec/changes/study-normative-text-communities/` é vazio. A reconciliação mecânica conserva o documento vivo em vez de sobrepô-lo com o main local antigo: `regras.md:26–28` mantém (iii) executado, fim liberado apenas tecnicamente e 0.1 fechada; `:513–535` mantém F0.1–F0.3 conformes; `:550–583` mantém X e conferência repetida 13/13. `git show 4021a36` confirma a ativação histórica da v2 e a ressalva contra execução empírica/publicação. As notas históricas de preparações anteriores não foram reescritas como se fossem estado atual. `docs/ops/README.md` conserva hibernação e D10; nenhuma retomada, sorteio ou julgamento foi realizado.

## Suíte completa

Comando vigente em `.github/workflows/tests.yml`: `PYTHONPATH=src python -m pytest tests/ -q`. Neste shell `python` não existe; execução equivalente realizada com `PYTHONPATH=src python3 -m pytest tests/ -q`, sem filtros nem exclusões. Ambiente: Linux, Python 3.12.3, pytest 9.2.0. Log local em `/tmp/opencode/normative-consolidation-pytest.log`.

**Resultado real: exit 2, 28 erros durante coleta, 1,84 s.** Dependências ausentes: `gradio`, `langgraph`, `neo4j`, `sklearn`. Nenhum teste executado; 0 aprovados e 0 falhas de asserção observadas, sem contagem de skips emitida pelo pytest nessa interrupção (não equivale a declarar suíte sem skips). Entre os 28 módulos com erro há 18 módulos normativos, que não chegaram à execução. Não foi instalada dependência, provisionada instância ou alterado código para forçar aprovação. A tarefa 2.5 permanece desmarcada por bloqueio ambiental; não reutilizar as contagens históricas do commit de ativação como resultado desta execução.

## Pausa e validação

7 tarefas concluídas: 1.2, 1.3, 1.4, 2.1, 2.2, 2.3 e 2.4. 2.5 bloqueada no ambiente; 1.1 sem autorização e 3.1–3.3 fora do escopo autorizado (sem PR, não há check remoto a verificar). Nenhum push, PR, merge remoto, atualização de Project/issues, arquivamento ou execução empírica foi realizado. Somente o merge local trouxe código/testes já presentes em main; não houve edição manual nessas áreas.

`openspec validate consolidate-normative-study-main --strict` passou após a integração; `skip_specs: true` aceito sem deltas. A change permanece ativa e não é declarada concluída nem apta à publicação.

## Reexecução com ambiente existente

Orquestrador autorizou usar somente o interpretador já instalado do checkout principal, sem instalar pacotes, criar venv ou provisionar Neo4j. Executado **no worktree 136**:

```bash
PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/ -q
```

Ambiente confirmado: Linux, Python 3.12.3, pytest 9.0.3, gradio 6.12.0, langgraph 1.2.0, neo4j 6.1.0, scikit-learn 1.8.0. Log: `/tmp/opencode/normative-consolidation-venv-pytest.log`.

**Resultado: exit 1; 2539 casos = 2503 passed + 29 failed + 7 skipped; 475 subtests passed; 8 warnings; 78,82 s.** Não houve erro de coleta ou importação nesta execução. Os 475 subtestes são contagem separada, não somados aos 2539 casos.

### (a) Incompatibilidade entre testes e código do branch — 18 falhas

O resultado observado é `EmissaoRecusada('raiz de prova invalida')`, antes das etapas que esses testes pretendem exercitar. Fixtures/mocks redirecionam `TemporaryDirectory` para `tmp_path`, que nesta execução ficou em `/tmp/pytest-of-frederico/pytest-40/...`; a guarda de `src/normative_cluster/emissao.py:153–157` exige raiz estritamente sob `/tmp/opencode`. Não é ausência de pacote nem servidor Neo4j. É incompatibilidade do contrato código/testes do branch com o comando padrão; não se conclui que a guarda deva ser relaxada. Sem correção nem reexecução com parâmetros que ocultem o resultado.

Lista completa (cada combinação de parâmetros corresponde a um caso):

| Módulo em `tests/` | Teste / parâmetros | Casos | Motivo observado |
|---|---|---:|---|
| `test_normative_cluster_emissao_integracao_sintetica.py` | `test_integracao_lexico_real` | 1 | recusa de raiz antes de materializar fixture |
| `test_normative_cluster_emissao_integracao_sintetica.py` | `test_recusas_integradas[lexico]` | 1 | esperava “emissao recusada apos criacao”, recebeu “raiz de prova invalida” |
| `test_normative_cluster_emissao_sintetica.py` | `test_excecao_interna_convertida_e_copia_removida[OSError, ValueError]` | 2 | causa esperada não alcançada; `__cause__` é None |
| `test_normative_cluster_emissao_sintetica.py` | `test_falha_limpeza_diagnosticada_sem_mascarar_erro[False, True × isolada, consumidor, interna]` | 6 | recusa antecipada substitui exceção/cadeia esperada de limpeza ou consumidor |
| `test_normative_cluster_emissao_sintetica.py` | `test_diagnostico_adversarial_preserva_erro_e_residuo[isolada, consumidor × add_note, str, ambos]` | 6 | recusa antecipada impede diagnóstico/cadeia da exceção esperada |
| `test_normative_cluster_emissao_sintetica.py` | `test_handler_falho_nao_mascara_excecao_primaria[consumidor, interna]` | 2 | recusa antecipada em lugar da exceção primária/cause esperada |

Essas 18 falhas mantêm bloqueada a aprovação de 2.5. Não foram diagnosticadas além da evidência estática mínima necessária à classificação e não foram corrigidas.

### Limitação adicional de ambiente: snapshot externo — 11 falhas

Não confundir esta pré-condição com dependência Python ou Neo4j vivo:

| Módulo em `tests/` | Teste / parâmetros | Casos | Motivo |
|---|---|---:|---|
| `test_normative_cluster_emissao_integracao_nucleo.py` | `test_vertical_registro_vivo[positivo, ausente, incompleto, identidade, hash, decisao, escrita, releitura, x-divergente, lexico]` | 10 | `KeyError: 'NORMATIVE_SNAPSHOT'` em linha 140 antes da operação testada |
| `test_normative_cluster_emissao_leitor.py` | `test_snapshot_integral` | 1 | precondição explícita: NORMATIVE_SNAPSHOT deve apontar para snapshot existente; receita no início do próprio teste |

Nenhum snapshot foi preparado nem variável foi inventada nesta execução.

### (b) Neo4j vivo / infraestrutura

Nenhuma das 29 falhas acima é falha de conexão com servidor Neo4j. `tests/test_vector_retriever.py::test_vector_retriever_search` tem skip explícito de integração por exigir Neo4j autenticado e Ollama em rede local. O relatório `-q` informou 7 skips totais, sem seus IDs/motivos individuais; não atribuir todos eles a Neo4j nem inventar lista completa. Por exemplo, também há skip explícito de contrato para ancestral externo em `test_normative_cluster_leitura_segura.py`. Nenhum servidor foi provisionado.

### (c) Dependências Python

As ausências gradio/langgraph/neo4j/sklearn bloquearam a primeira tentativa com Python de sistema (28 erros de coleta, listados no log anterior). Na reexecução com a venv existente: **zero erros de dependência observados**. Isso não converte a primeira tentativa em sucesso nem as 29 falhas atuais em falhas de pacote.

### Estado após reexecução

2.5 foi executada integralmente, mas permanece desmarcada quanto ao critério de sucesso por falhas (a), conforme ordem de parar e relatar sem corrigir código. Mantidas 7/12 tarefas aprovadas. 1.1 e 3.x continuam sem autorização de publicação; não há PR/check remoto. Evidências de integridade e merge anterior permanecem válidas, sem nova integração ou alteração de congelados.

## Estado atual — harness corrigido sob nova autorização

O usuário autorizou a change `fix-normative-suite-test-harness` no mesmo branch, sem publicação. Foram corrigidos apenas os testes: preparação de `/tmp/opencode` mesmo em runner limpo, temporários exclusivos sob a base permitida e skip explícito dos 11 casos com `NORMATIVE_SNAPSHOT` não configurado. A guarda de produção, todas as asserções sintéticas existentes e os bytes congelados ficaram intactos. Nenhum snapshot foi inventado.

Regressões do helper e os dois casos OSError/ValueError reproduzidos: **8 passed em 0,06 s**. Cinco módulos de emissão: **194 passed / 11 skipped em 0,32 s**.

Suíte completa real no worktree 136:

```bash
PYTHONPATH=src /home/frederico/workspace/legia-graphrag/.venv/bin/python -m pytest tests/ -q -rs
```

**Exit 0; 2545 casos: 2527 passed, 0 failed, 18 skipped; 475 subtests passed; 8 warnings; 73,64 s.** `-rs` só acrescenta motivos ao relatório, sem filtros. Ambiente igual à reexecução anterior com venv: Python 3.12.3/pytest 9.0.3, sem instalação. Log `/tmp/opencode/normative-harness-fixed-pytest.log`.

Skips: 11 por NORMATIVE_SNAPSHOT ausente; 5 por “Neo4j local indisponível”; 1 em `test_vector_retriever_search` por Neo4j/Ollama; 1 histórico em `test_cadeia_substituida_recusada[modo-ancestral]` por “modo dos ancestrais externos nao integra o contrato”. Esse último é de contrato, não infraestrutura; preservado, não mascarado ou removido para cumprir artificialmente a meta de skips externos. Os 7 skips históricos continuam, somente os 11 de insumo externo são novos.

**Integridade reconfirmada antes do fechamento:** v1 `17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261`; v2 `c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba`; léxico `54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7`; stopwords efetivas `9be1ef71969d341eaf98c20d1addcbd94b1e239e696637501c18ecd052fdbe51`. Fonte stopwords.py também byte-idêntico. Diff da correção em produção, CI, requirements e `.planning/` vazio.

**2.5 marcada após 0 falhas: 8/12 tarefas concluídas.** Os bloqueios anteriores de 2.5 são histórico superado por esta execução, não apagado. 1.1 e 3.x permanecem pendentes; nenhuma publicação, merge remoto, arquivamento, alteração de Project/issues ou retomada da Frente B.

## Autorização posterior de publicação — 27/11/2026

Usuário autorizou, via orquestrador 133 (`session-send:0d5ca4d2-6af0-47e2-97e1-77a008117098`), push do branch `openspec/consolidate-normative-study-main` e abertura de PR diretamente para `main`. 1.1 marcada; esta é a PR de consolidação, substituindo a orientação inicial de eventual PR documental empilhada. **Merge não autorizado**: não marcar 3.3, não arquivar nem atualizar acompanhamento pós-merge. Registros anteriores de publicação bloqueada são históricos.

Evidência local usada na PR: 2527 passed, 0 failed, 18 skipped, 475 subtests, **73,64 s**, conforme log desta sessão. A duração 71,51 s mencionada no pedido posterior não foi medida por este worker e não substitui o resultado registrado.

Push realizado e PR **#466** aberta: https://github.com/frederico-mello/legia-graphrag/pull/466, base `main`, head `openspec/consolidate-normative-study-main`. Head inicial publicado `25280b4b99af59a2be0e3f99b93c2affc216c040`; este registro de 3.1 será publicado como follow-up documental no mesmo branch. Aguardando checks no head final; 3.2 ainda pendente e 3.3 sem autorização.

## Checks da PR e correções autorizadas

- Head `4759faa`: run `46040962261`, `pytest` **failure**, job 4m56s. Suíte: 5 failed, 2522 passed, 18 skipped, 475 subtests passed, 129,64 s.
- Follow-up autorizado de review no CLI: `8842b867a5b3027679ebfde07da93218f7e2fd58`, publicado, operadores analíticos lazy e regressão em subprocesso. Thread respondido e deixado ao revisor, não resolvido pelo worker.
- Head `8842b86`: run `46044035684`, **failure**, mesmas 5 falhas; suíte 5 failed, 2523 passed, 18 skipped, 482 subtests passed, 57,43 s. A nova regressão CLI passou.

As cinco falhas são NetworkX 3.7 (teste pressupunha ZeroDivisionError interno) e quatro mocks globais de fstat capturando o próprio `FDCapture.snap` do pytest 9.2.0 pós-call, antes de restauração da fixture. Causas/pilhas e correções restritas aos testes estão em `fix-normative-suite-test-harness/implementation.md`; validação integral no ambiente descartável em curso. 3.2 continua **desmarcada**; nenhuma autorização de merge foi concedida.

Correção de CI concluída somente nos testes: proxy `os` nos namespaces dos operadores, preservando fechamento/não vazamento, sem interferir com captura e cleanup do framework. Teste de comunidades verifica a guarda m=0 sem depender de um detalhe do NetworkX. Reprodução dos cinco testes originais por `git archive` no ambiente descartável confirma 1 falha NetworkX e 4 falhas fstat com pilha/fase; os cinco corrigidos passam.

Validação integral após correções:

| Ambiente | Passed | Failed / errors | Skipped | Subtests | Duração |
|---|---:|---:|---:|---:|---:|
| `/tmp/ci-env`, requirements sem pins extras, pytest 9.2.0 / NetworkX 3.7 | 2528 | 0 / 0 | 18 | 485 | 59,49 s |
| Venv original do usuário, pytest 9.0.3 / NetworkX 3.6.1 | 2528 | 0 / 0 | 18 | 485 | 92,32 s |

Quatro hashes congelados permanecem idênticos aos valores anteriores, fonte stopwords também; nenhuma mudança de guarda, requirements, `.planning/`, Project/issues ou merge. 2.5 permanece marcada por sucesso das suítes; 3.2 aguarda novo run remoto. A única mudança de produção desse follow-up é a correção CLI já autorizada e publicada em `8842b86`; as cinco correções de CI não editam `src/`.

## Gate remoto aprovado

Head de código `e049f41316ea4980483c2f9b188250fe076d7021`: workflow Tests (`tests.yml`), run `46049808525`, único check `pytest` **success** em **4m06s** (18:29:10Z–18:33:16Z). Runner: **2528 passed, 0 failed, 18 skipped, 485 subtests passed, 8 warnings, 61,72 s**. https://github.com/frederico-mello/legia-graphrag/actions/runs/46049808525/job/140678037544.

3.2 marcada com evidência verificável, perfazendo 11/12 tarefas da consolidação. Este fechamento é somente documental e terá seu check reconfirmado após push; não altera testes nem produção. **3.3 permanece desmarcada: merge NÃO autorizado.** PR #466 segue OPEN, mergedAt null, sem arquivamento ou atualização pós-merge. Thread de review respondido, resolução deixada ao revisor conforme última instrução.
