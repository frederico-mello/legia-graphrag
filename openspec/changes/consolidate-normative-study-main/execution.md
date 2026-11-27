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
