# RQ1 remoção de burocracia — ensaio exploratório

## Registro de desvio pré-resultados · 28/11/2026

O pesquisador autorizou a preparação de um ensaio exploratório de conveniência, independente da execução pré-registrada de D3. O insumo fornecido é `neo4j-completo-verificado-20261118.tar.gz`, identificado pelo SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`, verificado localmente antes da preparação. A identificação de 18/11 vem do arquivo informado pelo pesquisador. Ela precede a decisão de 27/11 sobre o desenho do Estágio 1.

O SHA-256 fixa os bytes recebidos. A origem alegada é o backup de Neo4j fornecido pelo pesquisador. A identidade e as condições da instância de origem, o instante transacional efetivo, o procedimento de captura, a cadeia anterior à entrega, a completude e a equivalência com o universo pré-registrado não foram estabelecidos nesta sessão. O arquivo carece de atestação da cadeia L0/C2/L1 de D3. A consistência do store e a integridade do retrato local são portões próprios.

A seleção por conveniência e as diferenças possíveis de cobertura, texto, relações e data limitam as inferências a este retrato. A base exploratória D11 é a lista ordenada de IDs numéricos derivada da cópia, com contagem e SHA-256 próprios. O diagnóstico aplica D13, as regras congeladas, os parâmetros, os critérios de inconclusão D5 e a comparação exata do reensaio. Um resultado eventual tem uso exploratório e não preenche a tarefa 5.2 nem serve como evidência confirmatória das hipóteses pré-registradas. O perfil D3 conserva a base externa de 8.764 IDs e as verificações de assinatura, emissor e proveniência.

Preparação local baseada no head `824ba143` da PR #481. Até o registro deste desvio, nenhum diagnóstico, métrica ou resultado do corpus foi executado ou examinado nesta sessão.

## Entrada preparada neste computador

- Cópia privada em `/var/tmp/rq1-exploratorio-20261118.niVeIr2k/store`, com 810 arquivos regulares (5.008.062.019 bytes), limitados a `data/databases/neo4j` e `data/transactions/neo4j`. O recibo `copia-store.json` tem SHA-256 `f111f84cb2caf5b3c2e6d406796ea45e072a33b8db5fbf1582724891dddf69f8`. O diretório é `0700` e os arquivos são `0600`. A cópia exclui `system`, autenticação, certificados, configurações, plugins e logs de aplicação do backup.
- Os nomes dos JARs no tar indicam Neo4j Enterprise `2026.04.0`. O runtime local preparado vem do instalador offline `neo4j-desktop-offline-2.3.1-x86_64.AppImage` já existente em `Downloads`, com Neo4j Enterprise `2026.10.1` e Java 25. O SHA-256 observado desse instalador é `3e399fc7924b8389574c45fd4742736acc0b9bf0a470731181ad79d63c59a6a6`. O utilitário leu os metadados de uma cópia de trabalho e reconheceu o formato `block-block-1.1`, com `recoveryRequired=false`. A checagem integral do store continua obrigatória antes da abertura.
- Foi verificado um namespace de rede com somente `lo`. A tentativa com o Neo4j fictício chegou ao portão de licença Enterprise. O teste de ponta a ponta com o runtime permanece pendente. O servidor do corpus e a análise do RQ1 não foram executados.

## Aceite de licença e retomada da tarefa 6.3

Em 28/11/2026, o pesquisador escolheu e aceitou a licença Neo4j Enterprise `evaluation` na conversa com o Maestro. Na retomada, o volume de `/var/tmp` tinha 11.255.775.232 bytes disponíveis, 744.224.768 bytes abaixo do mínimo de 12 GB. Na retomada seguinte, a medição confirmou 21.265.526.784 bytes livres e permitiu testar a fixture. Com `evaluation`, o `database check` da fixture passou, mas os hashes antes e depois do ciclo de abertura, coleta e fechamento em modo somente leitura registraram alterações em arquivos do store, incluindo `block.metadata.db`, e no log transacional `checkpoint.0`. A exportação também parou antes de C1–C12: o leitor não tinha acesso a `SHOW ROLE reader PRIVILEGES`, e a consulta dos privilégios da própria conta, testada apenas na fixture, não podia compartilhar a transação com `SHOW CONSTRAINTS`. A tarefa 6.3 fica bloqueada. O store real permaneceu fechado.

## Diagnóstico na fixture nativa

Duas cópias de trabalho independentes do mesmo banco fictício passaram no `neo4j-admin database check` e em C1–C12 com o Neo4j Enterprise 2026.10.1. O leitor descartável tem acesso somente a `neo4j`, com `ACCESS`, `MATCH` e `SHOW CONSTRAINT`. O administrador da instância descartável coleta metadados em sessões separadas. O leitor confirma a própria identidade numa sessão e extrai os dados numa única transação de leitura em outra. No manifesto offline, omitir a hora variável e usar o ID físico de destino para relações temáticas evita incorporar a hora da exportação e o UUID do novo banco.

- As duas materializações produziram SHA-256 de envelope idêntico, `e7f89b0628f7ac92cdc5bae1096dfc95a80e16e1b2d2016cbeee7d830e4804c2`. Base D11 fictícia de 3 IDs, SHA-256 `52f18e8900c0128fc860c6c08c7a58ad9a393dcdec95fc6c2be5af7846dcce68`. Cópias em `/var/tmp/rq1-fixture-rnyjkj1r` e `/var/tmp/rq1-fixture-49ivwj9w`.
- Antes da abertura e após o encerramento, `neo4j-admin database info` mostrou `block-block-1.1` (introduzido em 5.14.0), `lastCommittedTransaction=14` e `recoveryRequired=false`. Na abertura e antes do fechamento, a consulta retornou 6 nós (3 `Norma` e 3 `Chunk`) e 3 relações. Os logs do banco `neo4j` registraram checkpoint de encerramento no mesmo txId 14 e não indicaram recuperação ou migração de formato. A mensagem de migração encontrada refere-se à inicialização do estado de cluster da instância descartável.
- O ciclo criou ou alterou 77 arquivos da cópia. Os 53 em `profiles/` eram arquivos de perfil de page cache. Nos outros 24, o `checkpoint.0` corresponde ao checkpoint de encerramento registrado. As alterações em `block.metadata.db`, arquivos de IDs, contagens, índices, esquema e demais arquivos internos são consistentes com manutenção de abertura e fechamento. Os logs e as contagens não atribuem individualmente cada alteração, nem demonstram estabilidade física das páginas do store.
- A descrição de `server.databases.read_only` embutida no `neo4j-configuration-2026.10.1.jar` especifica que o parâmetro impede consultas de escrita nos bancos listados. O servidor reportou `read-only` para `neo4j` e recusou `CREATE` na fixture com `WriteOnReadOnlyAccessDatabase`.
- Uma terceira fixture, com `db.memory.pagecache.warmup.enable=false`, eliminou as 53 alterações de perfis e preservou as contagens e o hash do envelope. Os 24 arquivos restantes continuaram mudando. A configuração padrão foi preservada. Um volume montado em modo somente leitura poderia impedir fisicamente as escritas, mas sua capacidade de iniciar o servidor não foi verificada. Usar uma cópia descartável que aceite o checkpoint depende de decisão expressa do pesquisador. A fixture, criada com 2026.10.1, não estabelece a compatibilidade do store real de 2026.04.0.

O pesquisador autorizou na conversa as escritas de manutenção do Neo4j exclusivamente na cópia descartável. O store de referência deve ser preservado. Recuperação ou migração do banco `neo4j` interrompe a materialização. A execução do ensaio continua a cargo do pesquisador.

## Entrada materializada e conferida

A tarefa 6.3 foi concluída em uma cópia descartável, em namespace com apenas loopback e com licença `evaluation`. O `database check` e C1–C12 passaram. O formato `block-block-1.1`, a última transação `677161` e o estado `recoveryRequired=false` coincidiram antes e depois do ciclo. O log do banco `neo4j` não indicou recuperação ou migração, e os hashes do store de referência conferiram com seu recibo.

- Diretório privado: `/var/tmp/rq1-resultados.LWzQLdUf`.
- Pacote: `/var/tmp/rq1-resultados.LWzQLdUf/entrada/normative-cluster-comparison/exploratorio-rq1-backup-20261118`.
- SHA-256 de `exploratorio-rq1-entrada.json`: `ca2d3bca6290cdd47a1064a7fb3e7eacb1cd9b44c34892579998700807682432`. O arquivo `entrada-conferida.txt` guarda o hash e o caminho do pacote.
- Base D11 derivada: 8.764 IDs, SHA-256 `566cc5a8571b28d533a71eac30ad11386a9a460e59f0b435f2ab6896ef1d1142`.

O envelope, o manifesto e os três arquivos materializados tiveram seus hashes conferidos. A execução do ensaio e do reensaio permanece a cargo do pesquisador.

## Comandos para o pesquisador

A entrada acima já está pronta. O bloco de materialização documenta o procedimento caso seja necessário gerar outra entrada. Use Bash neste computador. O `neo4j-admin` exige o aceite da licença Enterprise antes de iniciar uma instância nova. Use `--aceitar-licenca evaluation`, conforme o aceite registrado. A senha inicial da instância nova é trocada dentro do namespace, e uma conta `reader` descartável é criada em `system`. Nenhuma credencial da origem é solicitada.

### Materializar e conferir a entrada

```bash
set -euo pipefail
umask 077
cd /home/frederico/.ao/data/worktrees/legia-graphrag/legia-graphrag-165
rq1_py=/home/frederico/workspace/legia-graphrag/.venv/bin/python
rq1_base=/var/tmp/rq1-exploratorio-20261118.niVeIr2k
rq1_runtime="$rq1_base/runtime/resources/offline"
rq1_run=$(mktemp -d /var/tmp/rq1-resultados.XXXXXXXX)
rq1_store_sha=f111f84cb2caf5b3c2e6d406796ea45e072a33b8db5fbf1582724891dddf69f8
rq1_ns=$(readlink /proc/self/ns/net)

rq1_entrada=$(unshare --user --map-root-user --net /bin/bash -c 'ip link set lo up && exec "$@"' rq1 \
  env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$rq1_py" -m src.normative_cluster.materializar_rq1 \
  "$rq1_base/store" "$rq1_run/entrada" --recibo-sha256 "$rq1_store_sha" \
  --neo4j-home "$rq1_runtime/dbmss/neo4j-enterprise-2026.10.1" \
  --java-home "$rq1_runtime/runtime/zulu25.38.107-ca-jre25.0.5-linux_x64" \
  --namespace-externo "$rq1_ns" --aceitar-licenca evaluation)
read -r rq1_entrada_sha rq1_pacote <<< "$rq1_entrada"
[[ "$rq1_entrada_sha" =~ ^[0-9a-f]{64}$ && -d "$rq1_pacote" ]]
printf '%s\n' "$rq1_entrada" > "$rq1_run/entrada-conferida.txt"
printf 'Execução local em %s\n' "$rq1_run"
```

O comando confere o recibo e os arquivos de origem da cópia local, verifica uma cópia de trabalho e roda `neo4j-admin database check`. Ele só exporta se o banco estiver online em modo somente leitura e se a exportação passar por C1–C12. O processo descarta sua instância de trabalho ao terminar. Se a licença, o isolamento, a integridade ou a abertura falhar, pare nessa etapa. A preparação não autoriza migração, recuperação ou alteração das políticas de segurança do host. Cada tentativa deve usar um diretório `rq1_run` novo.

Se precisar repetir somente a cópia seletiva porque o diretório temporário foi limpo, use o tar original em modo de leitura. O comando devolve o SHA-256 do recibo. Use um destino novo fora do Git e mantenha ao menos 12 GB livres para as duas cópias de trabalho e as saídas. Para reconstituir o runtime, extraia do AppImage só `bin`, `lib`, `licenses`, `LICENSE.txt` e o Java com o comando abaixo.

```bash
umask 077
rq1_base=$(mktemp -d /var/tmp/rq1-exploratorio-20261118.XXXXXXXX)
rq1_store_sha=$(python3 -m src.normative_cluster.backup_rq1 \
  /home/frederico/Downloads/neo4j-completo-verificado-20261118.tar.gz "$rq1_base/store")
rq1_app=/home/frederico/Downloads/neo4j-desktop-offline-2.3.1-x86_64.AppImage
printf '%s  %s\n' 3e399fc7924b8389574c45fd4742736acc0b9bf0a470731181ad79d63c59a6a6 "$rq1_app" | sha256sum -c -
rq1_dist=resources/offline/dbmss/neo4j-enterprise-2026.10.1
unsquashfs -no-xattrs -no-progress -o 188392 -d "$rq1_base/runtime" "$rq1_app" \
  "$rq1_dist/bin" "$rq1_dist/lib" "$rq1_dist/licenses" "$rq1_dist/LICENSE.txt" \
  resources/offline/runtime/zulu25.38.107-ca-jre25.0.5-linux_x64
printf 'Cópia em %s, recibo %s\n' "$rq1_base" "$rq1_store_sha"
```

### Rodar o ensaio e o reensaio

Use a entrada já conferida para as duas execuções. O hash anotado em `entrada-conferida.txt` fixa os bytes do envelope, que vincula o backup, a cópia do store, o retrato e a base D11 derivada. Cada execução usa um processo novo sem interface de rede externa.

```bash
set -euo pipefail
umask 077
cd /home/frederico/.ao/data/worktrees/legia-graphrag/legia-graphrag-165
rq1_py=/home/frederico/workspace/legia-graphrag/.venv/bin/python
rq1_run=/var/tmp/rq1-resultados.LWzQLdUf
read -r rq1_entrada_sha rq1_pacote < "$rq1_run/entrada-conferida.txt"
[[ "$rq1_entrada_sha" == ca2d3bca6290cdd47a1064a7fb3e7eacb1cd9b44c34892579998700807682432 && -d "$rq1_pacote" ]]

rq1_offline() {
  unshare --user --map-root-user --net \
    env -i PATH=/usr/bin:/bin LANG=C.UTF-8 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    "$rq1_py" -m src.normative_cluster.stage1 "$@"
}

rq1_offline executar-exploratorio "$rq1_pacote" "$rq1_run/analise" a \
  --envelope-sha256 "$rq1_entrada_sha"
rq1_offline executar-exploratorio "$rq1_pacote" "$rq1_run/analise" b \
  --envelope-sha256 "$rq1_entrada_sha"
rq1_bundles="$rq1_run/analise/normative-cluster-comparison"
rq1_offline comparar "$rq1_bundles/exploratorio-rq1-a" "$rq1_bundles/exploratorio-rq1-b" \
  > "$rq1_run/comparacao.sha256"
```

Os produtos têm prefixo `exploratorio-rq1-`. O manifesto registra o SHA-256 do backup, a origem da base D11, a ausência de atestação D3 e o inventário dos produtos. O relatório declara o escopo exploratório. Se D5 indicar inconclusão, o motivo fica registrado e ARI/NMI e o nulo por permutação ficam indisponíveis. Mantenha a entrada e as saídas no diretório local privado.

## Diagnóstico pós-resultados · 28/11/2026

**Classificação: defeito de integração na comparação com a Frente B.** O Estágio 1 aplica o critério de evidência à direção recebida. Falta a etapa histórica que traduzia a direção física do grafo para a semântica antes da elegibilidade. Isso explica a divergência de procedimento. O número de arestas que passariam no retrato exploratório depois dessa etapa não foi medido.

- O commit local `b940c47` introduziu `normalizar_direcao_relacoes`. Na tag `archive-normative-study-2026-11-27-base-wt107` (`d470ec9`), `src/normative_cluster/relacoes.py:342–396` testa a mesma regra de evidência nos dois sentidos e inverte apenas se ela sustentar exclusivamente o sentido inverso. Uma anotação passiva no texto da norma alterada ou revogada gera fisicamente `norma citante → norma citada`, enquanto o critério semântico espera `alteradora/revogadora → alvo`. A CLI histórica chama o normalizador antes de `derivar_registros` e documenta o resultado em `viabilidade.json.normalizacao_direcao` (`src/normative_cluster/__main__.py:708–722` na tag).
- O registro da execução em `7a60432:openspec/changes/study-normative-text-communities/proposal.md:28–34` e `d470ec9:openspec/changes/study-normative-text-communities/tasks.md:174` atribui as 42 arestas elegíveis e os 74 IDs comparáveis da `captura-2026-11-26f` a 42 inversões com evidência, zero diretas, zero ambíguas, 95 sem evidência e dois extremos não candidatos. Os julgamentos 2.8–2.9 ainda estavam em aberto. O índice da tag `archive-normative-study-2026-11-27` (`c39a5a1`, `HIBERNATION_INDEX.md:6`) preserva a referência. As tags consultadas registram o resultado, sem o `viabilidade.json` da captura para confronto dos 42 casos individuais.
- Os commits da rodada histórica `b940c47`, `ac11601` e `7a60432` antecedem a emissão da v3 (`6449755`). Em `7a60432:src/normative_cluster/congelamento.py:83–85`, a regra ativa era v2. O manifesto do bundle A também confirma v2 e registra v1 como histórica. O campo `versao: regras-v1` dos 139 registros é uma constante legada de `src/normative_cluster/relacoes.py:56,302`, já presente em `b940c47`. É uma inconsistência de rotulagem e não seleciona a regra executada.
- No código do bundle (`e4fa5cc`), `src/normative_cluster/stage1.py:74–89` leva a entrada exploratória ao mesmo `analisar_l1` do Estágio 1. Em `src/normative_cluster/diagnostico_normativo.py:100–111`, a chamada de `derivar_registros` recebe as direções cruas. A igualdade do multiconjunto de `(origem, destino, tipo)` entre a entrada e as 139 linhas derivadas confirma essa passagem. O critério 4 procura voz ativa no texto da origem e passiva no texto do destino e requer o par dirigido e o tipo exatos (`src/normative_cluster/relacoes.py:159–176,242–279`; `src/normative_cluster/congelado/regras_v2.md:398–416`). A recusa de voz e a resolução de referência continuam aplicáveis. D13 atua na auditoria do corpus, que tem a mesma contagem histórica de 8.458. O grafo já estava vazio antes do filtro de vetores zero.
- Os dois extremos tinham `full_text` não vazio nos 81 casos de `voz_nao_coberta` e nos 9 de `sem_evidencia_textual`. No bundle A, as linhas 1 e 7 apontam para janelas `full_text` cujos offsets coincidem exatamente com a entrada. São casos de particípio sem agente introduzido pelo padrão passivo, que o detector abstém (`src/normative_cluster/tabela.py:227–258`). Na linha 29 os textos dos dois extremos existem (943 e 2.104 caracteres) e a evidência é nula. Já na linha 123 a janela registrada coincide com o trecho passivo no texto do destino, mas o registro permanece sem uma janela que sustente aquele par dirigido e tipo. `sem_evidencia_textual` é residual e pode ocorrer com texto e janela disponíveis. O extrator procura em `full_text` e usa chunks individuais só na ausência desse campo (`src/normative_cluster/janelas.py:55–69`). A leitura não encontrou indício de perda de texto, erro no tipo ou fallback necessário nesses dois grupos.
- As contagens conferem com a Frente B: 26.485 nós Norma, 8.764 IDs numéricos, 139 relações (134 `REVOGA` e 5 `ALTERA`), 25 autorrelações, 114 pares não autorrelativos distintos e 159 extremos. O snapshot exploratório `snap-e00a2751f046cf19` difere do histórico `snap-16fcf34640a0d31f`; igualdade de totais não estabelece igualdade de conteúdo ou de pares individuais. No bundle A, o denominador 109 da concordância conta somente pares não autorrelativos com ambos os extremos em `U_corpus`. Os 916 pares textuais ausentes desse conjunto não entram no grafo (`src/normative_cluster/diagnostico_normativo.py:42–60`).

O diagnóstico foi feito por leitura de tags, código, bundle A e pacote de entrada. A atribuição causal exata das recusas individuais e o contraste entre esparsidade real e artefato de extração permanecem indeterminados.

## Rodada pós-correção de direção

A correção foi aprovada depois dos resultados e está registrada em `design.md`. Ela atua na análise, depois da validação da entrada. **A entrada já conferida e seu envelope podem ser reutilizados sem rematerialização.** O bundle de saída usa schema 2 e inclui `exploratorio-rq1-normalizacao_direcao.json` no inventário de hashes. As contagens se referem às relações cruas de entrada.

```bash
set -euo pipefail
umask 077
cd /home/frederico/.ao/data/worktrees/legia-graphrag/legia-graphrag-165
rq1_py=/home/frederico/workspace/legia-graphrag/.venv/bin/python
rq1_run=/var/tmp/rq1-resultados.LWzQLdUf
read -r rq1_entrada_sha rq1_pacote < "$rq1_run/entrada-conferida.txt"
[[ "$rq1_entrada_sha" == ca2d3bca6290cdd47a1064a7fb3e7eacb1cd9b44c34892579998700807682432 && -d "$rq1_pacote" ]]
rq1_pos=$(mktemp -d "$rq1_run/analise-pos-correcao.XXXXXXXX")

rq1_offline() {
  unshare --user --map-root-user --net \
    env -i PATH=/usr/bin:/bin LANG=C.UTF-8 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    "$rq1_py" -m src.normative_cluster.stage1 "$@"
}

rq1_offline executar-exploratorio "$rq1_pacote" "$rq1_pos" pos-correcao-a \
  --envelope-sha256 "$rq1_entrada_sha"
rq1_offline executar-exploratorio "$rq1_pacote" "$rq1_pos" pos-correcao-b \
  --envelope-sha256 "$rq1_entrada_sha"
rq1_bundles="$rq1_pos/normative-cluster-comparison"
rq1_offline comparar "$rq1_bundles/exploratorio-rq1-pos-correcao-a" \
  "$rq1_bundles/exploratorio-rq1-pos-correcao-b" > "$rq1_pos/comparacao.sha256"
printf 'Rodada pós-correção em %s\n' "$rq1_pos"
```
