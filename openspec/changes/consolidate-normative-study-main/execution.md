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
