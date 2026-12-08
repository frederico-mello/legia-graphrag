# Runbook da cadeia D3: L0 → contêiner efêmero + fachada C2 → L1 assinado

Procedimento operacional da change `d3-provenance-chain-provisioning` (tarefa 4.1). Fontes normativas: `openspec/changes/d3-provenance-chain-provisioning/design.md` (decisões 1–9 e respostas do pesquisador a P1–P10) e `specs/d3-provenance-chain/spec.md`. Código: `src/normative_cluster/cadeia_d3/`.

Este runbook não contém credenciais, senhas, chaves nem caminhos reais de L0 ou de pacotes. Onde um valor depende de decisão ainda não tomada, o texto traz o marcador **`PENDENTE`** com a pergunta de origem, e nenhum valor é presumido.

## 0. Estado deste runbook

| Parte | Estado em 29/11/2026 |
|---|---|
| Recibos, emissor, assinatura, comparador, verificador | Implementados e testados em fixtures (grupos 1 e 2). |
| Contêiner efêmero, fachada C2 e ciclo completo | Implementados e exercitados com **servidor fictício** (grupo 3): banco sintético criado em Neo4j 2026.04.0 e restaurado em 2026.10.1, sem rede. |
| Restauração de L0 por dump e por backup full online (P2) | Exercitada em **ensaio sintético A/B/C** em 01/12/2026 (seção 3.4): `load --from-stdin` de dump e de backup full online, e `load --from-path` do mesmo backup, com as imagens fixadas 2026.04.0 → 2026.10.1. Não exercita o ciclo da cadeia com backup nem a origem real. |
| Captura e emissão reais (seção 5 de `tasks.md`) | **Não executadas.** Nenhum L0 real existe. Dependem das pendências abaixo e de autorização datada do pesquisador. |

Pendências que bloqueiam a execução real (nenhuma é resolvida aqui):

| Marcador | O que falta | Origem |
|---|---|---|
| `PENDENTE-P2` | Janela da captura; autorização datada por captura; conferência, na documentação da edição e versão instaladas, de que o backup online existe. Se não existir, a questão volta ao pesquisador — o dump offline **não** é assumido como substituto. O ensaio sintético da seção 3.4 mostra o backup full online funcionando na **imagem oficial** 2026.04.0 Enterprise com licença `evaluation`; isso **não** é a conferência da instalação do Neo4j Desktop da origem e não a substitui. | P2 |
| `PENDENTE-P2-ARTEFATO` | **Reduzido em 01/12/2026 pelo ensaio sintético A/B/C (seção 3.4).** Comprovado, só para as imagens e digests fixados (origem 2026.04.0, runtime 2026.10.1) e banco sintético: dump restaurado por `load --from-stdin`; backup **full** online restaurado por `load --from-stdin` (o mesmo comando do ciclo, `conteiner._SH_RESTAURAR`) e por `load --from-path`; em todos, banco `read-only`/`online`, escrita recusada e conteúdo, tipo e direção da aresta preservados. **Continua pendente:** o ciclo completo (`ciclo.py`: portões do store, C1–C12, recibos, comparador) nunca recebeu um backup como L0 — o critério de recusa ainda se chama `artefato_nao_e_dump_do_banco_neo4j`; backup diferencial ou cadeia de backups não foi testado; nada foi homologado contra a origem real (Neo4j Desktop); nenhum L1 foi emitido. Tem de ser resolvido antes da tarefa 5.1 pela rota Avell, junto com a conferência de P2. | P2 e grupo 3 |
| `PENDENTE-P4` | Algoritmo, validade, local de guarda da chave primária e do certificado de revogação, e quem pode assinar. | P4 |
| `PENDENTE-P10` | Caminho do diretório privado, prazo de retenção e quem tem acesso. | P10 |
| `PENDENTE-RECIBO-L0` | O esquema de `recibo-l0.json` não tem campo próprio, nem validação, para as declarações obrigatórias de P3 (seção 2.4). Hoje elas só cabem como texto em `limitacoes`. | P3 |
| `PENDENTE-4.2` | Registro do fingerprint confiável e da chave pública em `docs/ops/` (ato do pesquisador). | P5, tarefa 4.2 |

## 1. Papéis

| Papel | Quem | O que faz |
|---|---|---|
| Executor da captura | O pesquisador (P1) | Captura L0 na origem e emite `recibo-l0.json`. É quem pode sustentar as declarações sobre a origem. |
| Operador da cadeia | Quem roda o ciclo no host do contêiner | Roda o ciclo duas vezes sobre o mesmo L0 e compara. Não tem credencial da origem. |
| Signatário | `PENDENTE-P4` | Confere o atestado exibido e assina, fora do contêiner. |
| Verificador | Qualquer terceiro com o pacote, os recibos e a chave pública | Recomputa a cadeia (seção 6). |

Agentes automáticos não capturam L0, não aceitam licença, não assinam e não registram fingerprint.

## 2. Captura de L0

### 2.1 Rota Avell: origem e host (P1)

P1/P2 originais e as pendências de backup online se aplicam a esta rota. A alternativa aprovada está na seção 2.5.

- A origem é a instância principal: o DBMS do Neo4j Desktop no host Avell, servidor Neo4j 2026.04.0. Ela foi criada em 28/11/2026 e populada pelo pesquisador por **restauração** do backup de 18/11 (`neo4j-completo-verificado-20261118.tar.gz`, SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`).
- O executor do dump é o próprio pesquisador.
- O contêiner da cadeia roda no mesmo host Avell, com Docker 29.10.1.

Como origem e contêiner estão no mesmo host, vale uma regra sem exceção: **nenhum passo deste runbook depois da captura se conecta à origem**. O contêiner não tem rede, e a fachada roda em namespace próprio em que o loopback do host não existe (seção 3.2). O diretório de dados do Neo4j Desktop nunca é lido, copiado nem montado pela cadeia.

### 2.2 Requisitos do método (decisão 1)

Em qualquer rota, a captura:

- não escreve dados nem esquema na origem; não cria usuários, papéis ou projeções;
- produz **um arquivo** transacionalmente consistente contendo **somente** o banco `neo4j` — sem `system`, autenticação, certificados, configuração, plugins ou logs;
- registra o instante do retrato e a fonte dessa informação;
- é coberta por uma autorização datada do pesquisador, uma por captura.

O tar completo do DBMS (como o arquivo de 18/11) **não** é L0: traz `system` e autenticação da origem. O ciclo recusa artefato que não seja o dump do banco `neo4j`.

Na rota Avell, método, janela e comando da captura: **`PENDENTE-P2`** e **`PENDENTE-P2-ARTEFATO`**. Este runbook não traz comando de captura enquanto isso não for decidido. Os comandos `neo4j-admin database backup`/`dump` que aparecem no ensaio da seção 3.4 rodam só contra a origem **sintética** dentro de contêiner sem rede; não são comando de captura e nunca apontam para a origem real.

### 2.3 Depois da captura

1. Calcular o SHA-256 e o tamanho do arquivo, por quem capturou e por quem recebe; os dois valores têm de coincidir.
2. Guardar o arquivo fora do repositório, em **`PENDENTE-P10`**. Não renomear nem reescrever.
3. Conferir, pelo executor, que a instância usada para a captura tem as mesmas contagens antes e depois (tarefa 5.1).

### 2.4 `recibo-l0.json`

Emitido pelo executor no ato da captura e nunca reescrito. Campos (esquema fechado; ver `recibos.py`): `schema_version`, `classe_dado` (`origem` para dado real), `l0` (`id`, `sha256`, `bytes`), `instante_retrato_utc` (`valor`, `fonte`), `origem` (`instancia`, `banco`, `versao_servidor`, `edicao`, `formato_store`), `metodo` (`procedimento`, `ferramenta`, `versao_ferramenta`), `executor`, `autorizacao` (`referencia`, `data`), `estado_origem` (`online`, `parado` ou `backup_preexistente`), `limitacoes`.

- Sem credencial, sem URI com usuário, sem caminho absoluto: o validador recusa.
- `l0.id` no padrão `l0-AAAAMMDD-<12 hex iniciais do SHA-256>`.
- `origem.formato_store` é o formato **observado na origem**. O ciclo compara com o formato do store restaurado e recusa se diferirem.

**Declarações obrigatórias (P3, decisão do pesquisador em 29/11/2026).** O recibo L0 da rota Avell tem de declarar:

1. que a instância de origem foi restaurada em 28/11/2026 a partir do backup de 18/11 (SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`);
2. que a custódia anterior a esse backup não foi estabelecida;
3. que o conteúdo já foi analisado no ensaio exploratório.

`PENDENTE-RECIBO-L0`: o esquema atual não tem campo próprio para essas declarações e o validador não as exige. Elas cabem como três textos em `limitacoes` (verificado: o validador aceita, inclusive o SHA-256), mas isso depende de quem redige o recibo. Enquanto o esquema não mudar, o signatário confere a presença das três declarações antes de assinar (seção 5.1).

Conferência do recibo, sem abrir L0 em servidor algum:

```bash
python - <<'EOF'
from pathlib import Path
from src.normative_cluster.cadeia_d3 import recibos
recibo = recibos.validar_recibo_l0(Path("<recibo-l0.json>").read_bytes())
recibos.conferir_l0(Path("<l0>"), recibo)   # recusa link, arquivo não regular, tamanho ou SHA-256 divergente
print(recibo["l0"], recibo["limitacoes"])
EOF
```

### 2.5 Alternativa: novo dump a partir do tar de 18/11/2026

1. Antes de operar, obter autorização datada do pesquisador para restaurar e capturar. Localizar cópia acessível de `neo4j-completo-verificado-20261118.tar.gz`, sem publicar caminho privado, e conferir SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66` **antes de restaurar**. Parar se não houver cópia acessível ou se o hash divergir. Uma cópia candidata de 4.441.271.110 bytes foi conferida no CPU-524 em modo somente leitura; ainda é preciso conferir a cópia efetivamente usada.
2. O pesquisador restaura o tar apenas como insumo em instância descartável isolada dos serviços ativos, sem conexões ou volumes compartilhados com o Avell. Gera um **novo dump só de `neo4j`**, sem `system`, autenticação, certificados, configuração, plugins ou logs. O tar nunca entra como L0; a instância de captura não é o contêiner C2. Aplicar a conferência independente de bytes e SHA-256, a guarda e a conferência de contagens da seção 2.3.
3. Para o instante do retrato, usar a evidência já apurada **sem restauração**: `logs/debug.log` interno do tar verificado, banco `neo4j`, `All transactions are closed` em `2026-11-18 03:00:14.440+0000` e checkpoint de desligamento concluído em `2026-11-18 03:00:14.947+0000`, txId e append index `677161`. Registrar `instante_retrato_utc.valor` como `2026-11-18T03:00:14Z` (precisão de segundos) e `fonte` como o checkpoint de desligamento desse log. Não é a hora do commit nem a do dump. Na futura verificação autorizada, recomenda-se conferir a última transação do store com o checkpoint e apurar qualquer divergência antes de aceitar a proveniência.
4. O pesquisador emite `recibo-l0.json` no ato, sem ampliar o esquema v1 da seção 2.4: `classe_dado` = `origem`; `estado_origem` = `backup_preexistente`; `origem.instancia` = ID lógico da instância restaurada, não Avell; banco, versão do servidor, edição e formato do store conforme observados. Preencher `metodo` com procedimento, ferramenta e versão, `executor`, `autorizacao` com referência e data reais e `l0.id`, `l0.bytes` e `l0.sha256` do **novo dump**.
5. Em `limitacoes`, declarar a referência e o SHA-256 do tar, a hora UTC da geração do novo dump, a custódia anterior não estabelecida, a análise exploratória prévia e a ausência de comprovação sobre mudanças posteriores no Avell. Não presumir datas, nem incluir caminhos absolutos, segredos ou credenciais. O signatário confere essas declarações manualmente.
6. **Limpeza da captura, em sucesso ou falha.** Ao encerrar qualquer tentativa, inclusive se a restauração for parcial ou o dump falhar, o pesquisador para e remove a instância descartável e remove todo o armazenamento temporário extraído para ela, inclusive `system` e dados de autenticação. Confere que a instância e o armazenamento extraído não existem mais. Remove apenas os recursos identificados da tentativa: preserva o tar original e o L0 válido retido, guardados separadamente do armazenamento temporário. Se não puder confirmar a limpeza, registra o bloqueio e não inicia outra tentativa nem passa à emissão até resolvê-lo. A limpeza do C2 (seção 8) não cobre a instância de captura.

O aceite do retrato não é autorização datada para restaurar, capturar ou emitir, nem autoriza a tarefa 5.2 do Estágio 1. A emissão requer autorização própria e todos os portões das seções seguintes. A [#498](https://github.com/frederico-mello/legia-graphrag/issues/498) permanece separada: registrar a referência do L1 específico, verificar assinatura e proveniência e registrar autorização expressa antes da tarefa 5.2 do Estágio 1. Isso não se confunde com a tarefa 5.2 desta change, que executa a cadeia D3 sem assinar.

## 3. Contêiner efêmero

### 3.1 Antes da cadeia: imagem e licença

- **Imagem fixada por digest.** `neo4j@sha256:3483f2c9b28f7b9a0114e7942a1df11ed2d40728ed0b4435254dfb8ef029e65b` — imagem oficial `neo4j:2026.10.1-enterprise` (linux/amd64), obtida uma única vez em 29/11/2026. O digest está em `conteiner.DIGEST_FIXADO` e vai ao recibo C2.
- **Obter a imagem é etapa separada e anterior**, feita pelo operador com rede, uma vez, sem login e sem credenciais. Conferir o digest informado pelo runtime contra o valor acima. **A cadeia nunca faz `pull`**: se a imagem não estiver no host, o ciclo recusa (`conteiner/imagem_fixada_ausente_no_host`) e para.
- **Licença (P6).** Enterprise com licença `evaluation`, runtime 2026.10.1. O aceite dos termos é **ato do pesquisador no momento da execução**; nenhum registro em repositório o substitui. O ciclo exige que o operador declare `aceite_licenca="evaluation"` e recusa qualquer outro valor (inclusive `commercial`). O prazo da licença de avaliação precisa cobrir captura, emissão e reempacotamento.
- **Runtime.** Docker 29.10.1 no host Avell (P1). Os comandos ficam concentrados em `conteiner.py`.
- **Espaço.** O ciclo mede o espaço livre do volume de trabalho antes de restaurar e recusa se for menor que o maior entre 8 × o tamanho de L0 e 2 GiB. O fator é uma heurística ainda não calibrada com o L0 real; antes da tarefa 5.2, conferir o espaço livre contra o tamanho do store de origem.

### 3.2 O que o ciclo faz (decisões 2 e 3)

Cada tentativa usa contêiner, volume de trabalho e diretório de saída novos:

1. Confere autorização de emissão, autorização das escritas de manutenção (P7) e aceite de licença. Sem elas, nada é criado.
2. Valida o recibo L0 e confere os bytes de L0 (SHA-256 **antes**).
3. Confere que a imagem fixada está no host; reserva o diretório de saída (que não pode existir).
4. Cria o volume de trabalho e o contêiner: `--pull never`, `--network none`, nenhuma porta, L0 montado **somente leitura**, raiz do sistema de arquivos somente leitura, sem capacidades.
5. Confere o ambiente criado, por inspeção e de dentro: só `lo`, nenhuma porta, L0 `ro`, imagem igual à fixada. Qualquer diferença recusa **antes** de restaurar.
6. Grava a configuração efetiva (banco `neo4j` em `server.databases.read_only`; escuta só em `127.0.0.1`; HTTP, HTTPS, backup e métricas desligados; importação por URL de arquivo desligada) e registra seu SHA-256.
7. Restaura L0 na cópia de trabalho; recusa artefato que não seja o dump do banco `neo4j` ou que traga outro banco.
8. `neo4j-admin database check`; estado do store **antes** (formato, última transação, `recoveryRequired`).
9. Inicia o servidor dentro do contêiner.
10. Inicia a **fachada C2** em processo próprio, que se isola em namespace de rede novo só com `lo` e fala com o loopback da instância por uma ponte de `exec` (entrada e saída padrão). Não há endereço padrão nem leitura de variáveis `NEO4J_*`.
    - Administrador da instância descartável: confirma `online` e `read-only`, remove os privilégios padrão, cria o leitor, coleta bancos, privilégios do papel e versão. Não lê o grafo.
    - Leitor `legia_leitura`: `ACCESS`, `MATCH`, `SHOW CONSTRAINT` no banco `neo4j`.
    - Sondagem de escrita: instrução fixa tentada pelo leitor; o servidor tem de recusar.
    - Coleta: identidade do leitor em uma sessão de leitura; dados em **uma única transação de leitura**; consultas da lista fechada; C1–C12.
11. Encerra o servidor; estado do store **depois**; log do banco `neo4j` sem migração nem recuperação.
12. Destrói contêiner e volume e confere que nada da tentativa permanece.
13. Confere os bytes de L0 de novo (SHA-256 **depois**); monta `recibo-c2.json`, `l1.json` e publica o pacote **não assinado**.

As senhas do administrador e do leitor são geradas pela fachada, vivem só na memória daquele processo e nunca são gravadas. As escritas de manutenção do Neo4j (checkpoint de fechamento, metadados) acontecem **somente** na cópia de trabalho, que é destruída (P7).

### 3.3 Comando

```bash
python - <<'EOF'
from pathlib import Path
from src.normative_cluster.cadeia_d3.ciclo import executar_ciclo
pacote = executar_ciclo(
    perfil="d3",
    l0=Path("<l0>"),
    recibo_l0=Path("<recibo-l0.json>"),
    destino=Path("<diretório de saída novo, fora do repositório>"),
    commit_emissor="<SHA de 40 hex do commit em uso>",
    autorizacao_emissao={"referencia": "<referência à autorização do pesquisador>", "data": "<AAAA-MM-DD>"},
    autorizacao_manutencao={"referencia": "<referência à resposta a P7>", "data": "<AAAA-MM-DD>"},
    aceite_licenca="evaluation",          # declarado por quem aceitou os termos no momento da execução
    base_sha256_esperada="<SHA-256 da base D11 externa>",
)
print(pacote)
EOF
```

O ciclo só termina de dois modos: imprime o diretório do pacote, ou encerra com `cadeia D3 recusada: <elo>/<critério>` (seção 8). Não há opção de prosseguir.

### 3.4 Ensaio sintético de restauração de L0 (P2)

Teste reproduzível do formato do artefato (`PENDENTE-P2-ARTEFATO`), com **banco sintético** (dois nós `:Norma` e uma aresta `REVOGA`) e Neo4j Enterprise nativo. Não usa dado real, não se conecta à origem nem a qualquer servidor do host, não baixa imagem e não grava artefato fora de volumes descartáveis. Código: `tests/cadeia_d3_ensaio_load.py`; teste nativo: `tests/test_cadeia_d3_ensaio_load_docker.py`; testes offline: `tests/test_cadeia_d3_ensaio_load.py`.

**Aceite explícito por execução.** `LEGIA_ENSAIO_ACEITE=evaluation` só pode ser declarado por quem aceitou pessoalmente, para aquela execução, a licença de avaliação das imagens 2026.04.0 e 2026.10.1 Enterprise. Sem esse valor exato, o teste nativo é pulado **antes de qualquer chamada ao Docker** e o módulo de linha de comando recusa. `tests.yml` não define a variável: o CI offline nunca inicia Enterprise.

Pré-requisitos: Docker local (socket Unix; o harness ignora `DOCKER_CONTEXT` e `DOCKER_HOST` do operador em todas as chamadas, inclusive na conferência de pré-requisitos e de sobras, com código de saída conferido) e as duas imagens já presentes por digest (`DIGEST_ORIGEM` e `conteiner.DIGEST_FIXADO`).

```bash
LEGIA_ENSAIO_ACEITE=evaluation PYTHONPATH=src python -m pytest \
    tests/test_cadeia_d3_ensaio_load_docker.py -v -s
```

A mesma matriz roda também por `LEGIA_ENSAIO_ACEITE=evaluation PYTHONPATH=src python -m tests.cadeia_d3_ensaio_load` (código de saída 0 só se A, B e C passarem). Capturar stdout/stderr apenas localmente; não versionar logs brutos nem os artefatos binários.

| Passo | Imagem | O que é conferido |
|---|---|---|
| Origem | 2026.04.0 | Kernel `2026.04.0`/`enterprise`; grava o grafo sintético; **backup full online** (`database backup --type=full`, servidor no ar); para o servidor; `dump --to-stdout`. |
| A | 2026.10.1 | Dump por `load --from-stdin`. |
| B | 2026.10.1 | Backup full por `load --from-stdin` (comando do ciclo). |
| C | 2026.10.1 | Os **mesmos bytes** do backup de B, gravados sem permissão de escrita no volume e restaurados por `load --from-path`; SHA-256 no caminho igual antes e depois do `load`. |

Em cada braço: contêiner `--network none` só com `lo`, sem porta publicada, `--pull never`, sem capacidades, raiz somente leitura; kernel `2026.10.1`/`enterprise` (linha `Neo4j Kernel` de `dbms.components()`); banco `neo4j` `read-only`/`online`; sondagem de escrita recusada **especificamente** por modo somente leitura (`Neo.ClientError.General.WriteOnReadOnlyAccessDatabase` ou GQLSTATUS `42N18` com `read-only database` — erro genérico, de privilégio ou de conexão não conta); exatamente dois nós `["Norma"]` com os IDs esperados e uma única aresta `fixture-1 -[:REVOGA]-> fixture-2` (tipo e direção), sem nó da sondagem; SHA-256 da entrada igual antes e depois; B e C com o mesmo SHA-256, igual ao do backup extraído. Contêiner e volume de cada passo levam `legia.d3.fixture=1` e `legia.d3.load=<nome>`, são removidos pelo nome e conferidos vazios **também quando um passo falha**: cada remoção e cada conferência isolam suas exceções (inclusive timeout), há até três rodadas de remoção e conferência, e sem ausência confirmada o passo falha explicitamente com os nomes a remover, preservando o erro original; falha em um braço não interrompe os outros, mas reprova o resultado.

**Cobertura nativa versus offline.**

- *Nativa* (só com aceite, Docker e imagens): compatibilidade real do Neo4j — backup online, dump, os três caminhos de `load`, abertura em 2026.10.1, modo somente leitura, recusa da escrita e conteúdo restaurado.
- *Offline* (`tests.yml`, sem Docker): só o harness — recusa sem aceite sem tocar no Docker, daemon local forçado, canais de cada braço (A/B por stdin, C por caminho com os mesmos bytes), limpeza e conferência de sobras em falha (inclusive timeout de `docker rm`, conferência impossível e log indisponível), rótulos e isolamento na linha de comando, classificação da recusa específica, filtro do kernel, conteúdo/tipo/direção e agregação de falhas. **Não evidencia compatibilidade do Neo4j.**

**Resultado em 01/12/2026.** Duas execuções nativas consecutivas sobre o código desta seção, uma por cada forma de comando, ambas com A, B e C aprovados e limpeza conferida (nenhum contêiner, volume ou rede com os rótulos do ensaio ao fim). Docker 29.10.1, imagens `neo4j@sha256:18c99b99084b3a21603616ab4e73a884067f87ce3ab6b155f210d716f472ae32` (2026.04.0) e `neo4j@sha256:3483f2c9b28f7b9a0114e7942a1df11ed2d40728ed0b4435254dfb8ef029e65b` (2026.10.1), ambas linux/amd64. Os SHA-256 de dump e backup **mudam entre execuções** (o artefato registra instantes da própria execução); dentro de cada execução, B e C receberam bytes idênticos e todos os hashes ficaram iguais antes e depois. A limpeza em falha também foi exercitada nativamente com imagem ausente e com falha injetada após a criação do contêiner, sem iniciar o servidor. Os logs brutos ficaram fora do repositório.

**O que o ensaio não é:** não homologa a origem real (Neo4j Desktop no Avell) nem a disponibilidade do backup online nela; não cobre backup diferencial nem cadeia de backups; não passa o backup pelo ciclo completo nem emite L1; não substitui as tarefas 5.1 e 5.2, que seguem abertas.

## 4. Emissão e reempacotamento

1. Rodar o ciclo (seção 3.3) → pacote A.
2. Rodar o ciclo **de novo**, sobre o mesmo L0, o mesmo recibo, o mesmo commit e o mesmo ambiente Python, com diretório de saída diferente → pacote B. É outro contêiner e outro volume.
3. Comparar:

```bash
python - <<'EOF'
from pathlib import Path
from src.normative_cluster.cadeia_d3.comparador import comparar_empacotamentos
print(comparar_empacotamentos(Path("<pacote A>"), Path("<pacote B>")))
EOF
```

A comparação é exata sobre `l1.json`, `manifest.json`, os três JSONL e `recibo-c2.json`. Qualquer diferença é falha de aceite e bloqueia a assinatura. Ficam fora, por contrato, `l1.json.sig` e `recibo-operacional.json` (relógio, host, operador, identificadores e caminhos).

O reempacotamento serve para provar igualdade de bytes. **Só o pacote A é assinado.**

## 5. Assinatura

### 5.1 Conferências do signatário antes de assinar

1. **Declarações do recibo L0 (P3).** Conferir em `recibo-l0.json` as três declarações da seção 2.4 para o Avell ou todas as declarações da seção 2.5 para a alternativa.
2. **Verificação do `snapshot_id` (P3).** Na rota Avell, o `snapshot_id` do pacote deve ser igual ao do ensaio exploratório, `snap-e00a2751f046cf19`, se nada foi escrito na instância desde a restauração de 28/11/2026. **Diferença não é recusa automática**: significa escrita posterior à restauração e exige uma declaração do pesquisador que a explique, registrada antes da assinatura. Sem a declaração, não se assina. Na alternativa do tar, comparar com a mesma referência antes de assinar e exigir explicação do pesquisador se divergir, sem atribuir a diferença a escrita posterior no Avell. Esta verificação é manual: o código da cadeia não a faz.

```bash
python - <<'EOF'
import json
from pathlib import Path
print(json.loads(Path("<pacote A>/l1.json").read_bytes())["c2"]["snapshot_id"])
EOF
```

3. **Desvio no Estágio 1.** O terceiro acréscimo da decisão de P3 é um desvio registrado na change `stage1-normative-degradation`, por outra PR. Este runbook apenas o cita; nada daquela change é editado aqui.

### 5.2 Chave e fingerprint

- A chave é a do emissor do projeto (P4): chave nova e dedicada, com primária só de certificação guardada fora do host e subchave de assinatura com validade. Algoritmo, validade, guarda e signatário: **`PENDENTE-P4`**.
- O fingerprint confiável da chave **primária** é exigido por **duas fontes** que concordem (P5): o registro versionado em `docs/ops/` (**`PENDENTE-4.2`**) e uma segunda fonte, conferida no momento da execução. A chave pública vem de arquivo indicado pelo operador; chave que viaja só dentro do pacote não é âncora de confiança.
- A chave privada **nunca** entra no contêiner nem em artefato da cadeia. A assinatura acontece depois da destruição da instância e não precisa de rede.
- O chaveiro é sempre um diretório indicado explicitamente; o chaveiro padrão do usuário não é usado.

### 5.3 Comando

```bash
python - <<'EOF'
from pathlib import Path
from src.normative_cluster.cadeia_d3.assinatura import assinar

def confirmar(atestado):
    for chave, valor in atestado.items():
        print(f"{chave}: {valor}")
    return input("Atesto exatamente isto (digite: atesto): ") == "atesto"

print(assinar(
    Path("<pacote A>"),
    reempacotamento=Path("<pacote B>"),
    gnupg_home=Path("<chaveiro do emissor>"),
    chave_local="<fingerprint da chave que assina>",
    chave_publica=Path("<chave pública registrada>"),
    fontes_fingerprint=(Path("<fingerprint versionado>"), Path("<fingerprint da segunda fonte>")),
    base_sha256="<SHA-256 da base D11 externa>",
    confirmar=confirmar,
))
EOF
```

A etapa confere os elos do pacote, compara com o reempacotamento, exige que a chave local tenha o fingerprint primário registrado, exibe o que será atestado (`l0_id`, `l0_sha256`, `snapshot_id`, `c2_id`, hash do recibo L0, instante do retrato, contagens, hash do envelope), reconfere, gera **uma** assinatura binária destacada e só declara sucesso depois de `entrada_l1.ler_l1` aceitar o pacote. Em qualquer falha a assinatura é descartada.

**Uma assinatura por L1.** Pacote já assinado é recusado. O Estágio 1 registra o hash da assinatura recebida e exige igualdade entre reensaios.

## 6. Verificação por terceiros

De posse do pacote, dos recibos que o acompanham, da chave pública e do fingerprint por duas fontes:

```bash
python - <<'EOF'
from pathlib import Path
from src.normative_cluster.cadeia_d3.verificador import verificar_cadeia
print(verificar_cadeia(
    Path("<pacote>"),
    chave_publica=Path("<chave pública registrada>"),
    fontes_fingerprint=(Path("<fingerprint versionado>"), Path("<fingerprint da segunda fonte>")),
    # l0=Path("<l0>"),   # opcional: quem tem o artefato também confere os bytes
))
EOF
```

O verificador recomputa `assinatura → l1.json → c2.id → recibo-c2.json → recibo-l0.json → l0.sha256` e `l1.json → manifest.json → três JSONL`, sem precisar de L0. Um recibo trocado muda `c2.id` e é detectado.

O que a verificação estabelece: que o detentor da chave do emissor atestou aquele L1 como produzido a partir daquele L0, e que nenhum arquivo mudou depois. O que ela **não** estabelece: que as declarações do executor sobre a origem são verdadeiras. O recibo L0 é uma declaração.

## 7. Chave do emissor: geração, rotação e revogação

- **Geração e guarda.** `PENDENTE-P4`. Este runbook não traz comando de geração de chave enquanto algoritmo, validade e guarda não forem definidos.
- **Registro.** `PENDENTE-4.2`: fingerprint primário e chave pública versionados em `docs/ops/`, por PR do pesquisador, e conferidos contra a segunda fonte a cada execução.
- **Rotação.** Nova subchave de assinatura sob a mesma chave primária; reexportar a chave pública e substituir o arquivo registrado, por PR. O fingerprint primário não muda, de modo que pacotes anteriores continuam verificáveis.
- **Revogação.** Emitir o certificado de revogação (da subchave ou da primária), incorporá-lo à chave pública, reexportá-la e substituir o arquivo registrado. **A revogação só tem efeito quando o arquivo de chave pública em uso pelo operador é atualizado**: o consumidor importa a chave de um arquivo para um chaveiro isolado e temporário e não consulta servidor de chaves. Avisar quem usa o arquivo antigo.
- **Troca da chave primária.** Muda a âncora de confiança: novo fingerprint, nas duas fontes, por decisão do pesquisador. Pacotes assinados com a chave anterior passam a depender do registro histórico do fingerprint antigo.
- **Comprometimento.** Revogar, registrar a data e reavaliar todo pacote assinado desde a data provável do comprometimento.

## 8. Lista de recusas

Toda recusa encerra a tentativa, não publica pacote, não gera assinatura, destrói a instância e deixa só o diagnóstico `cadeia D3 recusada: <elo>/<critério>`, sem valores da origem nem caminhos. O que fazer é sempre o mesmo: **parar, corrigir a causa e começar uma tentativa nova** (contêiner, volume e diretório novos). Não existe modo "continuar mesmo assim".

| Elo | Critérios |
|---|---|
| `autorizacao` | `emissao_sem_autorizacao_datada`, `escritas_de_manutencao_sem_autorizacao_datada` |
| `l0` | `recibo_ausente`, `recibo_incompleto.*`, `recibo_campo_invalido.*`, `recibo_com_campo_extra`, `recibo_com_credencial`, `recibo_com_caminho_absoluto`, `recibo_nao_canonico`, `link_simbolico`, `arquivo_nao_regular`, `artefato_ausente`, `artefato_ilegivel`, `alterado_durante_leitura`, `tamanho_divergente`, `sha256_divergente`, `espaco_nao_medido`, `espaco_insuficiente_para_a_copia_de_trabalho`, `artefato_nao_e_dump_do_banco_neo4j`, `conteudo_alem_do_banco_neo4j` |
| `conteiner` | `licenca_nao_aceita`, `digest_da_imagem_diferente_do_fixado`, `imagem_fixada_ausente_no_host`, `imagem_sem_digest`, `pull_nao_desligado`, `rede_alem_de_loopback`, `opcao_proibida`, `subcomando_fora_da_lista_fechada`, `alvo_fora_da_cadeia`, `rotulo_reservado_a_cadeia`, `interface_de_rede_alem_de_loopback`, `porta_publicada`, `l0_nao_montado_somente_leitura`, `montagem_fora_da_definicao`, `endurecimento_ausente`, `diretorio_de_saida_existente`, `diretorio_de_saida_invalido`, `diretorio_de_trabalho`, `volume_de_trabalho_nao_criado`, `conteiner_nao_criado`, `conteiner_nao_inspecionavel`, `configuracao_nao_gravada`, `runtime_indisponivel` |
| `limpeza` | `instancia_ou_volume_remanescente`, `remanescentes_nao_conferidos`, `runtime_indisponivel` — ver *Falha de limpeza*, abaixo |
| `store` | `database_check_falhou`, `recuperacao_necessaria`, `formato_diferente_do_declarado_no_recibo_l0`, `formato_do_store_divergente`, `ultima_transacao_divergente`, `migracao_ou_recuperacao_do_banco`, `log_do_banco_ausente`, `estado_do_store_ilegivel`, `servidor_nao_encerrou` |
| `servidor` | `servidor_nao_iniciou`, `servidor_nao_respondeu`, `banco_nao_online_read_only`, `privilegios_do_leitor`, `sondagem_de_escrita_aceita`, `sondagem_de_escrita_inconclusiva` |
| `fachada` | `isolamento_de_rede_indisponivel`, `interface_de_rede_alem_de_loopback`, `consulta_fora_da_lista_fechada`, `coleta_fora_de_transacao_de_leitura_unica`, `verificacao_c1_c12`, `credencial_nas_saidas`, `erro_de_acesso`, `metadados_do_administrador_invalidos`, `observacoes_da_fachada_invalidas`, `processo_da_fachada_falhou` |
| `l1` | `perfil_invalido`, `perfil_incompativel_com_a_classe_do_dado`, `perfil_incompativel_com_a_fonte`, `envelope_*`, `c2_id_divergente_do_recibo`, `congelamento_divergente_das_copias_locais`, `base_d11_divergente_da_esperada`, `manifesto_*`, `snapshot_divergente_do_manifesto`, `instante_divergente_do_recibo_l0`, `arquivo_divergente_do_manifesto` |
| `c2` | `recibo_*`, `recibo_l0_divergente`, `l0_divergente_do_envelope`, `snapshot_divergente_do_envelope`, `manifesto_divergente_do_envelope`, `servidor_divergente_do_manifesto` |
| `pos_coleta` | `l0_sha256_divergente`, `l0_tamanho_divergente` e demais critérios de L0, com o prefixo `l0_` |
| `reprodutibilidade` | `divergencia_entre_empacotamentos`, `arquivo_ausente`, `empacotamentos_no_mesmo_diretorio`, `diretorio_inacessivel` |
| `assinatura` | `pacote_ja_assinado`, `chave_com_fingerprint_primario_nao_registrado`, `chave_local_indisponivel`, `atestado_nao_confirmado`, `pacote_alterado_entre_conferencia_e_assinatura`, `falha_ao_assinar`, e os critérios do consumidor para assinatura em modo texto, não destacada, múltipla, expirada ou revogada |
| `emissor` | `fingerprint_exige_duas_fontes`, `fontes_do_fingerprint_nao_independentes`, `fingerprint_divergente_entre_fontes`, `fingerprint_invalido`, `fonte_do_fingerprint_ilegivel`, `falha_interna.*` |
| `autoverificacao` | o pacote assinado não passa em `entrada_l1.ler_l1` |

**Falha de limpeza.** Depois de qualquer tentativa, com sucesso ou recusa, o ciclo remove o contêiner e o volume de trabalho e **confere** que nada com o rótulo da tentativa permanece; se algo restar ou a conferência não puder ser feita, tenta de novo. Persistindo, a tentativa termina em `limpeza/<critério>`, e a mensagem traz os nomes a remover e a recusa que encerrou a tentativa, quando houve:

```text
cadeia D3 recusada: limpeza/instancia_ou_volume_remanescente [recursos a remover: d3-efemero-<id>, d3-trabalho-<id>] [recusa original: store/database_check_falhou]
```

Isso é mais grave que a recusa original: pode haver, no host, um servidor e um volume com o conteúdo de L0 restaurado. O operador remove **manualmente e pelo nome exato** o contêiner e o volume indicados, confere que não existem mais, e só então trata a recusa original. Nunca usar remoção ampla (`prune`) nem tocar recurso com outro nome. Nenhuma tentativa nova começa antes disso.

Recusas que este runbook acrescenta e que **não** são automáticas, por dependerem de conferência humana: ausência das declarações exigidas para a rota no recibo L0 (seção 5.1, item 1) e `snapshot_id` diferente do esperado sem declaração do pesquisador (seção 5.1, item 2).

## 9. Guarda (P10)

L0, pacotes e recibos ficam em diretório local privado, fora do Git, com retenção definida pelo pesquisador. Caminho, prazo e acesso: **`PENDENTE-P10`**. L0 contém o corpus completo e os pacotes contêm texto das normas: nenhum deles vai para o repositório. Os hashes de L0, do envelope e da assinatura são anotados no registro de entrega (tarefa 5.5).

## 10. Revisão cruzada com a spec

| Requisito da spec | Onde este runbook o cobre | Observação |
|---|---|---|
| Captura L0 sem mutação da origem | 2.1–2.5 | Para o Avell: método e comando: `PENDENTE-P2`. Formato do artefato: `PENDENTE-P2-ARTEFATO`, reduzido pelo ensaio sintético da seção 3.4 (restauração de dump e de backup full online; ciclo completo com backup e origem real pendentes). Declarações de P3: `PENDENTE-RECIBO-L0`. |
| Contêiner efêmero isolado e somente leitura | 3.1–3.3 | Exercitado com servidor fictício. |
| Fachada C2 de menor privilégio | 3.2, passo 10 | Lista fechada, uma transação de leitura para os dados, C1–C12. |
| Somente leitura conferido antes da coleta | 3.2, passo 10 | Estado, privilégios efetivos e sondagem vão ao recibo C2. |
| Pacote L1 compatível com o consumidor existente | 3.3, 5.3 | Autoverificação por `ler_l1` na assinatura. |
| Proveniência encadeada e verificável em cada elo | 6 | `c2.id` derivado do recibo C2. |
| Conteúdo fixado pelo recibo C2 | 3.1, 3.2 (passos 6, 8, 11, 13) | Digest da imagem, configuração, versão, `snapshot_id`, manifesto; instante do recibo L0. |
| Assinatura GPG por emissor de fingerprint fixado | 5, 7 | Parâmetros da chave: `PENDENTE-P4`. Registro: `PENDENTE-4.2`. |
| Recusa explícita sem saída parcial | 8 | Sem opção de prosseguir. |
| Empacotamento reprodutível | 4 | Comparação exata; assinatura e recibo operacional fora. |
| Separação entre a cadeia D3 e o caminho exploratório | 2.2, 3.3 | `d3` só sai do ciclo completo sobre L0 com recibo; o tar de 18/11 e o pacote exploratório não são reenvelopados nem reassinados. A coincidência esperada de `snapshot_id` (5.1) é verificação, não reuso. |
| Invariantes para pacotes adicionais do mesmo retrato | — | Fora do procedimento atual (P9): só o pacote do Estágio 1 é emitido. Um pacote adicional terá de usar o mesmo L0, o mesmo recibo L0, a mesma fachada e o mesmo emissor. |
