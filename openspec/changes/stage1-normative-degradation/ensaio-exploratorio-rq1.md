# RQ1 remoção de burocracia — ensaio exploratório

## Registro de desvio pré-resultados · 28/11/2026

O pesquisador autorizou a preparação de um ensaio exploratório de conveniência, independente da execução pré-registrada de D3. O insumo fornecido é `neo4j-completo-verificado-20261118.tar.gz`, identificado pelo SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`, verificado localmente antes da preparação. A identificação de 18/11 vem do arquivo informado pelo pesquisador. Ela precede a decisão de 27/11 sobre o desenho do Estágio 1.

O SHA-256 fixa os bytes recebidos. A origem alegada é o backup de Neo4j fornecido pelo pesquisador. A identidade e as condições da instância de origem, o instante transacional efetivo, o procedimento de captura, a cadeia anterior à entrega, a completude e a equivalência com o universo pré-registrado não foram estabelecidos nesta sessão. O arquivo carece de atestação da cadeia L0/C2/L1 de D3. A consistência do store e a integridade do retrato local são portões próprios.

A seleção por conveniência e as diferenças possíveis de cobertura, texto, relações e data limitam as inferências a este retrato. A base exploratória D11 é a lista ordenada de IDs numéricos derivada da cópia, com contagem e SHA-256 próprios. O diagnóstico aplica D13, as regras congeladas, os parâmetros, os critérios de inconclusão D5 e a comparação exata do reensaio. Um resultado eventual tem uso exploratório e não preenche a tarefa 5.2 nem serve como evidência confirmatória das hipóteses pré-registradas. O perfil D3 conserva a base externa de 8.764 IDs e as verificações de assinatura, emissor e proveniência.

Preparação local baseada no head `824ba143` da PR #481. Até o registro deste desvio, nenhum diagnóstico, métrica ou resultado do corpus foi executado ou examinado nesta sessão.

## Entrada preparada neste computador

- Cópia privada em `/var/tmp/rq1-exploratorio-20261118.niVeIr2k/store`, com 810 arquivos regulares (5.008.062.019 bytes), limitados a `data/databases/neo4j` e `data/transactions/neo4j`. O recibo `copia-store.json` tem SHA-256 `f111f84cb2caf5b3c2e6d406796ea45e072a33b8db5fbf1582724891dddf69f8`. O diretório é `0700` e os arquivos são `0600`. A cópia exclui `system`, autenticação, certificados, configurações, plugins e logs de aplicação do backup.
- Os nomes dos JARs no tar indicam Neo4j Enterprise `2026.04.0`. O runtime local preparado vem do instalador offline `neo4j-desktop-offline-2.3.1-x86_64.AppImage` já existente em `Downloads`, com Neo4j Enterprise `2026.10.1` e Java 25. O SHA-256 observado desse instalador é `3e399fc7924b8389574c45fd4742736acc0b9bf0a470731181ad79d63c59a6a6`. O utilitário leu os metadados de uma cópia de trabalho e reconheceu o formato `block-block-1.1`, com `recoveryRequired=false`. A checagem integral do store continua obrigatória antes da abertura.
- Foi verificado um namespace de rede com somente `lo`. A tentativa com o Neo4j fictício chegou ao portão de licença Enterprise. O aceite e o teste de ponta a ponta com o runtime ficaram pendentes. O servidor do corpus e a análise do RQ1 não foram executados.

## Comandos para o pesquisador

Use Bash neste computador, com os caminhos preparados acima. O `neo4j-admin` exige o aceite da licença Enterprise antes de iniciar uma instância nova. Passe `commercial` se você tiver a licença comercial correspondente ou `evaluation` se tiver lido e aceitado os termos de avaliação aplicáveis. A senha inicial da instância nova é trocada dentro do namespace, e uma conta `reader` descartável é criada em `system`. Nenhuma credencial da origem é solicitada.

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
read -r -p 'Licença Neo4j Enterprise aceita por você (commercial ou evaluation): ' rq1_licenca
[[ "$rq1_licenca" == commercial || "$rq1_licenca" == evaluation ]]

rq1_entrada=$(unshare --user --map-root-user --net /bin/bash -c 'ip link set lo up && exec "$@"' rq1 \
  env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$rq1_py" -m src.normative_cluster.materializar_rq1 \
  "$rq1_base/store" "$rq1_run/entrada" --recibo-sha256 "$rq1_store_sha" \
  --neo4j-home "$rq1_runtime/dbmss/neo4j-enterprise-2026.10.1" \
  --java-home "$rq1_runtime/runtime/zulu25.38.107-ca-jre25.0.5-linux_x64" \
  --namespace-externo "$rq1_ns" --aceitar-licenca "$rq1_licenca")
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

Após a materialização, use o mesmo shell e o mesmo retrato para as duas execuções. O hash anotado em `entrada-conferida.txt` fixa os bytes do envelope, que vincula o backup, a cópia do store, o retrato e a base D11 derivada. Cada execução usa um processo novo sem interface de rede externa.

```bash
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
