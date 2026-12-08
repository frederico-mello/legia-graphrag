# Design

## Context

`docs/ops/README.md`, §1, fixa D3 como fluxo único de leitura do grafo: `Dump L0 → Contêiner efêmero RO + fachada C2 → Pacotes L1 assinados GPG`. Esta D3 operacional não é a D3 histórica de representação textual de `regras.md`.

O que já existe em `main` (`7e882af`):

- **Consumidor do L1** (`src/normative_cluster/entrada_l1.py`, contrato documentado em `openspec/changes/stage1-normative-degradation/design.md`, seção *Contrato do adaptador offline no Apply*). Ele é a referência normativa deste design.
- **Contrato de retrato** (`contrato.py`, `exportacao.py`, `validacao_retrato.py`, `acesso.py`): `manifest.json` mais três JSONL, verificações C1–C12, lista fechada de consultas, perfil de leitura `legia_leitura`, transação de leitura única, `snapshot_id` derivado do conteúdo.
- **Caminho local do ensaio exploratório** (`backup_rq1.py`, `materializar_rq1.py`, `entrada_exploratoria.py`, relato em `openspec/changes/stage1-normative-degradation/ensaio-exploratorio-rq1.md`).
- **Trabalho anterior:** issue #453 (acesso somente leitura e retrato congelado da Frente B) e as branches `openspec/frozen-snapshot-c2-pipeline`, `openspec/preflight-structural-pilot-avell`, `openspec/provision-structural-pilot-reader` e `ao/avell-snapshot/root`. Em 28/11/2026 as quatro branches estavam **sem nenhum commit à frente de `main`**: não há desenho anterior da cadeia a reaproveitar.

O que **não** existe: qualquer definição escrita de "fachada C2", procedimento de captura de L0, emissor de `l1.json`, gestão da chave do emissor ou critérios de recusa do lado produtor.

Este design foi escrito por leitura de código e documentos. Nada foi executado contra Neo4j, origem, backups ou GnuPG. Afirmações sobre o comportamento do Neo4j vêm do relato do ensaio exploratório ou estão marcadas como hipótese a verificar.

### Lições do ensaio exploratório (que não é D3)

| Lição observada no ensaio | Uso neste design |
|---|---|
| Cópia seletiva só de `data/databases/neo4j` e `data/transactions/neo4j`, excluindo `system`, autenticação, certificados, configuração, plugins e logs | L0 contém somente o banco `neo4j` (decisão 1) |
| Abrir e fechar o banco, mesmo declarado somente leitura, altera arquivos do store (24 arquivos além dos perfis de page cache) | O store de referência nunca é aberto; só uma cópia de trabalho descartável (decisão 2) |
| `server.databases.read_only` fez o servidor reportar `read-only` e recusar `CREATE` | Camada lógica de somente leitura, conferida antes da coleta (decisão 2) |
| Leitor descartável com apenas `ACCESS`, `MATCH` e `SHOW CONSTRAINT`; metadados coletados pelo administrador da instância descartável em sessões separadas | Papéis da fachada C2 (decisão 3) |
| Namespace de rede só com `lo` | Isolamento de rede do contêiner (decisão 2) |
| Omitir a hora da exportação e usar o ID físico do nó de destino deu envelopes idênticos em duas materializações | Variante determinística da exportação (decisão 5) |
| `neo4j-admin database check`, formato do store, última transação e `recoveryRequired` conferidos antes e depois | Portões de integridade e critérios de recusa (decisão 7) |
| Portão de licença Enterprise e runtime 2026.10.1 sobre store 2026.04.0 | Decisões do pesquisador P6 e risco de compatibilidade |

O que falta ao ensaio para ser D3: identidade e condições da instância de origem, instante do retrato, procedimento de captura, atestação por emissor (GPG), envelope `l1.json` com `l0`/`c2`, e `ambiente: "origem"` no manifesto. O próprio relato do ensaio declara essas lacunas.

## Goals / Non-Goals

**Goals:** especificar os três elos com identidade e proveniência verificáveis em cada um; produzir exatamente o L1 que o consumidor existente valida; fixar garantias, critérios de recusa e reprodutibilidade; separar o testável em fixtures do que exige host real; explicitar o que é decisão do pesquisador.

**Non-Goals:** implementar ou provisionar qualquer coisa nesta entrega; redefinir o contrato L1; editar as changes dos Estágios 1 e 2, o pré-registro ou os congelados; executar 5.2 ou 3.1/3.2; reabilitar RBAC vivo na origem; definir o formato real do pacote do piloto do Estágio 2 (ver P9); decidir qualquer item da seção *Decisões do pesquisador*.

## Visão geral da cadeia

```text
[origem]            [host de captura]         [contêiner efêmero, só loopback]        [host do emissor]
instância Neo4j --> L0: l0.dump          --> cópia de trabalho descartável       --> L1: l1.json
(nunca mutada)      + recibo-l0.json         banco read-only, leitor mínimo          + l1.json.sig (GPG)
                    + SHA-256                fachada C2: consultas fechadas          + manifest.json
                                             C1–C12, recibo-c2.json                  + 3 JSONL
```

Artefatos por elo:

| Elo | Artefato | Natureza | Entra na comparação de reprodutibilidade |
|---|---|---|---|
| L0 | `l0.dump` (um arquivo) | bytes capturados uma vez | é a entrada fixa |
| L0 | `recibo-l0.json` | declaração do executor, emitida uma vez | é a entrada fixa |
| C2 | `recibo-c2.json` | determinístico, sem relógio nem caminhos | sim |
| L1 | `l1.json`, `manifest.json`, `normas.jsonl`, `relacoes_normativas.jsonl`, `relacoes_tema.jsonl` | determinísticos | sim |
| L1 | `l1.json.sig` | assinatura emitida uma única vez | não (carrega o instante da assinatura) |
| — | `recibo-operacional.json` | relógio, host, IDs do contêiner, operador, caminhos | não |

## Decisions

### 1. L0 é um único artefato do banco `neo4j`, com recibo de captura

L0 é **um arquivo** contendo somente o banco `neo4j`. O banco `system`, usuários, senhas, certificados, configuração, plugins e logs da origem ficam fora. `l0.sha256` no envelope é o SHA-256 dos bytes desse arquivo.

`recibo-l0.json` é emitido pelo executor no ato da captura e nunca reescrito. Campos: `schema_version`; `l0.id`; `l0.sha256` e tamanho em bytes; `instante_retrato_utc` (o instante a que o conteúdo se refere, com a fonte dessa informação); `origem` (identificador lógico da instância, nome do banco, versão e edição do servidor **como observadas na origem**, formato do store); `metodo` (qual procedimento e versão da ferramenta); `executor`; `autorizacao` (referência datada à autorização do pesquisador); `estado_origem` (se o banco estava online, parado ou era um backup preexistente); `limitacoes`. O recibo não contém credenciais, URI com senha nem caminhos absolutos.

`l0.id` segue o padrão que o consumidor aceita (`[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}`) e é um rótulo legível fixado no recibo, por exemplo `l0-AAAAMMDD-<12 hex iniciais do SHA-256>`.

Para o Avell, aplica-se P2: backup online condicionado à conferência da instalação e do artefato, sem substituição automática por dump offline. A alternativa de insumo preexistente abaixo não depende da captura no Avell. Em ambas, a captura não escreve dados, esquema, usuários, papéis ou projeções na origem, produz um artefato transacionalmente consistente e registra o instante do retrato.

O recibo L0 é uma **declaração**. A cadeia verifica bytes e vínculos; a veracidade do que o executor declara sobre a origem é atestada pela assinatura do emissor (decisão 6), não demonstrada criptograficamente.

Alternativa rejeitada: usar como L0 o tar completo do DBMS (como o arquivo de 18/11). Ele traz `system`, autenticação e configuração da origem para dentro da cadeia, sem necessidade.

#### Alternativa aprovada para o retrato de 18/11/2026

P1/P2 permanecem como caminho original do Avell; P3 abaixo preserva a decisão histórica. Nesta alternativa o tar completo é **somente insumo**, nunca L0. Localizar cópia acessível de `neo4j-completo-verificado-20261118.tar.gz` e conferir SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66` antes de restaurar. Parar se não houver cópia acessível ou se o hash divergir. Uma cópia candidata de 4.441.271.110 bytes foi conferida em modo somente leitura no CPU-524; isso não dispensa a conferência da cópia efetivamente usada. Não publicar seu caminho privado.

Com autorização datada, o pesquisador restaura o insumo apenas em instância descartável, isolada dos serviços ativos e sem conexão ou volumes compartilhados com o Avell. Nessa instância, gera **novo dump só do banco `neo4j`**, excluindo `system`, autenticação, certificados, configuração, plugins e logs. Somente o novo dump entra na cadeia como L0; o isolamento da restauração do tar não substitui o contêiner efêmero C2.

**Evidência já apurada sem restauração.** No `logs/debug.log` interno do tar verificado, para o banco `neo4j`, consta `All transactions are closed` em `2026-11-18 03:00:14.440+0000` e a conclusão do checkpoint de desligamento em `2026-11-18 03:00:14.947+0000`, com txId e append index `677161`. Para o recibo, usar `2026-11-18T03:00:14Z` (precisão de segundos, fonte: checkpoint de desligamento em `logs/debug.log`), não o horário de commit nem o da geração do dump. Na futura verificação autorizada, recomenda-se confrontar a última transação do store com o checkpoint e apurar qualquer divergência antes de aceitar a proveniência.

O pesquisador emite o recibo no ato, no esquema v1 fechado, com `classe_dado: origem`, `estado_origem: backup_preexistente`, `origem.instancia` igual ao ID lógico da instância restaurada (não Avell) e banco, versão, edição e formato do store observados. Registra método e ferramenta com versão, executor, autorização datada e `l0.id`, `l0.bytes` e `l0.sha256` do **novo dump**. Em `limitacoes`, registra referência e hash do tar, hora UTC da geração do dump, custódia anterior não estabelecida, análise exploratória prévia e ausência de comprovação sobre mudanças posteriores no Avell. Não presumir datas nem registrar segredos, credenciais ou caminhos absolutos.

O aceite do retrato não autoriza restaurar, capturar, emitir ou executar a tarefa 5.2 do Estágio 1. Mantêm-se a conferência independente do L0, todos os portões do store, C1–C12/D11, dois empacotamentos exatos, comparação manual pré-assinatura com `snap-e00a2751f046cf19` (divergência exige explicação do pesquisador, não prova escrita no Avell nesta rota), assinatura pelo responsável, fingerprint por duas fontes e guarda fora do Git. A [#498](https://github.com/frederico-mello/legia-graphrag/issues/498) exige referência ao L1 específico, verificação de assinatura e proveniência e autorização expressa e separada para a tarefa 5.2 do Estágio 1.

### 2. Contêiner efêmero: "RO" significa três camadas, e nenhuma delas é imutabilidade física da cópia de trabalho

O ensaio mostrou que o Neo4j escreve em arquivos do store ao abrir e fechar um banco, mesmo declarado somente leitura. Montar o store fisicamente somente leitura poderia impedir essas escritas, mas a capacidade de o servidor iniciar assim não foi verificada. O design não depende disso:

1. **L0 montado somente leitura.** O artefato entra no contêiner por montagem `ro`. Seu SHA-256 é conferido antes da restauração e de novo depois da destruição da instância. Divergência é recusa.
2. **Cópia de trabalho descartável.** A restauração de L0 é feita em volume efêmero interno ao contêiner. Só essa cópia é aberta. As escritas de manutenção do servidor (checkpoint de encerramento, metadados, arquivos de IDs, contagens, perfis de page cache) acontecem **somente** nela e são descartadas com ela. Elas são admitidas apenas com autorização do pesquisador (P7).
3. **Banco logicamente somente leitura.** O servidor é configurado com o banco `neo4j` em `server.databases.read_only`, e a fachada só coleta depois de confirmar que o servidor reporta o banco `online` e `read-only`.

Demais propriedades do contêiner:

- **Imagem fixada por digest**, registrada no recibo C2. Nenhum `pull` durante a execução; a imagem é obtida e conferida antes, em etapa separada.
- **Rede restrita a loopback.** O contêiner não tem interface além de `lo`. A fachada C2 roda no mesmo namespace de rede e fala Bolt por loopback. HTTP, HTTPS, backup e métricas do servidor ficam desligados; importação por URL de arquivo fica desligada.
- **Sem segredos da origem.** A instância efêmera cria seu próprio banco `system`. Senhas do administrador e do leitor são geradas na hora, vivem só em memória e nunca são gravadas em artefatos; a varredura de credenciais do contrato de retrato cobre as saídas.
- **Sem migração nem recuperação.** O formato do store, a última transação confirmada e `recoveryRequired=false` são conferidos antes da abertura e depois do fechamento. Se o servidor precisar recuperar ou migrar o banco `neo4j`, a cadeia para.
- **Efêmero de fato.** Cada tentativa usa contêiner, volume de trabalho e diretório de saída novos. Ao final, instância e volume são destruídos, com sucesso ou falha.

O que essas camadas **não** garantem: estabilidade física das páginas da cópia de trabalho. O que elas garantem: os bytes de L0 não mudam, nenhuma escrita de dados ou esquema é aceita, e a origem não participa.

Alternativa rejeitada: apontar o contêiner para a instância de origem ou para um volume compartilhado com ela. Viola "origem nunca mutada" pela mesma razão que o ensaio registrou alterações de store.

### 3. Fachada C2: o único cliente da instância efêmera

O repositório usa o nome "fachada C2" sem defini-lo. Este design adota a seguinte definição, **sujeita a confirmação do pesquisador (P8)**: C2 é a camada de mediação entre a instância efêmera e a emissão do L1 — o único processo que abre sessões no servidor efêmero.

Composição, toda reaproveitada de `acesso.py`/`exportacao.py`:

- **Papel administrativo local** (administrador da instância descartável): confirma estado `online`/`read-only`, remove os privilégios padrão, cria o leitor, coleta metadados (bancos existentes, privilégios do papel leitor, versão do servidor) em sessões separadas. Não lê o grafo.
- **Papel leitor** (`legia_leitura`): acesso só ao banco `neo4j`, com `ACCESS`, `MATCH` e `SHOW CONSTRAINT`. Confirma a própria identidade e extrai os dados em **uma única transação de leitura**, em sessão aberta em modo de leitura.
- **Lista fechada de consultas** (`acesso.CONSULTAS`): qualquer consulta fora da lista é recusada pela fachada antes de chegar ao servidor.
- **Verificações C1–C12** do contrato de retrato, aplicadas antes de qualquer arquivo ser publicado.
- **Sondagem de recusa de escrita:** antes da coleta, a fachada tenta, com o leitor, uma escrita inócua e exige que o servidor a recuse. Isso transforma em evidência registrada o que hoje `exportacao.LIMITACOES_FIXAS` declara como limitação não conferida. A sondagem é uma instrução fixa, declarada como item nomeado da própria fachada, e roda só contra a instância efêmera.

`recibo-c2.json` é serializado de forma canônica (`diretorio.serializar_json`) e contém apenas valores determinísticos: `schema_version`; `l0` (`id`, `sha256`); SHA-256 de `recibo-l0.json`; digest da imagem; versão, edição e formato de store **observados no servidor efêmero**; SHA-256 da configuração efetiva; última transação confirmada antes e depois; `recoveryRequired`; estado de acesso reportado; privilégios efetivos do leitor; nomes das consultas executadas; resultado da sondagem de escrita; resultado de C1–C12; `snapshot_id`; SHA-256 do `manifest.json`; commit e hash dos fontes do emissor. Não contém relógio, identificador de contêiner, nome de host nem caminhos.

Alternativa rejeitada: expor a instância efêmera a clientes analíticos por Bolt. O caminho analítico dos Estágios 1 e 2 lê arquivos L1, nunca um servidor.

### 4. O L1 emitido é exatamente o que `entrada_l1.ler_l1` valida

O contrato não é redefinido. O emissor produz, em um diretório:

- `l1.json`, serializado por `diretorio.serializar_json`, com **exatamente** estas chaves: `schema_version: "1"`, `perfil`, `l0: {id, sha256}`, `c2: {id, modo, l0_sha256, snapshot_id}`, `manifesto_retrato: {bytes, sha256}`. `c2.modo` é `"efemero_ro"`, `c2.l0_sha256` é igual a `l0.sha256`, `c2.snapshot_id` é o do manifesto. Tamanho máximo de 64 KiB.
- `l1.json.sig`: assinatura GPG **binária destacada** (classe `00`) sobre os bytes exatos de `l1.json`, com **uma única** assinatura, de no máximo 64 KiB.
- `manifest.json` no contrato de exportação v1, `estado: "concluido"`, `ambiente: "origem"` no perfil `d3`, declarando exatamente `normas.jsonl`, `relacoes_normativas.jsonl` e `relacoes_tema.jsonl` com hash, bytes e contagem de registros; bloco `congelamento` igual ao das cópias locais (regras v2 ativa, stopwords efetivas, léxico).
- Os três JSONL do contrato.

O consumidor fecha o conjunto de chaves de `l0` e de `c2`. O conjunto de chaves de topo do envelope não é fechado pelo código atual, mas este design **não** acrescenta chaves ali: fazê-lo seria redefinir o contrato por omissão do verificador.

**Encadeamento sem campo novo.** A proveniência estendida entra no envelope assinado pelo valor de `c2.id`, fixado como `"c2-" + SHA-256(recibo-c2.json)` (67 caracteres, dentro do padrão de identificador aceito). Como o recibo C2 fixa o hash do recibo L0, da imagem e da configuração, a assinatura sobre `l1.json` cobre toda a cadeia:

```text
assinatura GPG ─► l1.json ─► c2.id ─► recibo-c2.json ─► recibo-l0.json ─► l0.dump (via l0.sha256)
                     └─► manifesto_retrato.sha256 ─► manifest.json ─► hashes dos 3 JSONL
```

`recibo-l0.json` e `recibo-c2.json` acompanham o pacote como arquivos adicionais. O consumidor atual lê apenas os arquivos nomeados do contrato e os ignora; um auditor pode recomputar `c2.id` a partir deles.

**Onde ficam instante e versão do servidor:**

| Informação | Onde é registrada | Coberta pela assinatura por |
|---|---|---|
| Instante do retrato | `recibo-l0.json` e `data_utc` do manifesto (decisão 5) | `c2.id` e `manifesto_retrato.sha256` |
| Versão e edição do servidor de **origem** | `recibo-l0.json` (declarada pelo executor) | `c2.id` |
| Versão e edição do servidor **efêmero** | `manifest.json` (`origem.versao_servidor`, verificada por consulta) e `recibo-c2.json` | os dois caminhos |
| Hash do dump | `l1.json` (`l0.sha256`, `c2.l0_sha256`) | direta |
| Identidade do conteúdo | `snapshot_id` em `l1.json` e `manifest.json` | direta |

**Base D11.** O perfil `d3` do consumidor exige 8.764 IDs numéricos e o SHA-256 de uma lista **externa ao pacote**. O emissor não fornece essa referência. Ele calcula a contagem e o hash da base derivada do retrato, registra-os no recibo operacional e, quando o operador informa o hash esperado, recusa a emissão em caso de divergência — antes de assinar um pacote que o consumidor rejeitaria.

**Perfis.** `perfil: "d3"` só é emitido a partir de um L0 real pelo caminho completo. `perfil: "fixture"` só a partir de dados sintéticos, com `ambiente: "sintetico"`. O emissor recusa a combinação cruzada, preservando a regra do Estágio 1 de nunca apresentar dado sintético como empírico.

### 5. Variante determinística da exportação para `ambiente: "origem"`

Esta é a principal lacuna de implementação encontrada na leitura do código, e é do lado produtor:

- O perfil `d3` do consumidor exige `ambiente: "origem"` no manifesto.
- Em `exportacao._montar_manifesto`, todo ambiente diferente de `copia_offline` grava `data_utc` com o relógio da exportação. Dois empacotamentos teriam manifestos diferentes.
- Em `acesso.py`, só o ambiente `copia_offline` troca `elementId(b)` pelo ID físico em `extrair_relacoes_tema`. O relato do ensaio registra que o ID físico foi adotado para não incorporar ao retrato um identificador que varia entre instâncias. Como `snapshot_id` é calculado sobre o conteúdo, ele também variaria.
- O ambiente `copia_offline` é determinístico, mas é exatamente o que o perfil `d3` do consumidor recusa.

Decisão: a implementação futura acrescenta um **caminho de emissão D3** do lado produtor que (a) usa as mesmas consultas determinísticas do caminho offline, (b) grava `ambiente: "origem"`, significando "dado real da origem, lido pela cadeia D3", (c) preenche `data_utc` com `instante_retrato_utc` do recibo L0, nunca com o relógio da exportação, e (d) preenche `origem.host` com o identificador lógico fixo do endpoint de loopback da fachada, nunca com o host da instância de origem. O bloco `versoes` do manifesto depende do ambiente Python do emissor; por isso o emissor roda em ambiente fixado, registrado no recibo C2.

Nada disso altera o consumidor: ele confere `schema_version`, `estado`, `ambiente`, `snapshot_id`, `congelamento`, `arquivos`, `contagens` e `ids_nao_canonicos`, e não propaga os campos de host, acesso e versões.

A análise acima é de leitura de código. A primeira tarefa de implementação é reproduzi-la em fixture (tarefa 2.1) antes de fixar o desenho.

Alternativa rejeitada: fazer o consumidor aceitar um novo valor de `ambiente`. Redefine o contrato L1 e altera código do Estágio 1 já pré-registrado.

### 6. Assinatura, chave do emissor e fingerprint confiável

Requisitos decorrentes do que o consumidor verifica:

- Assinatura **binária destacada**, **única**, sobre os bytes de `l1.json`. Assinatura em modo texto, múltiplas assinaturas, assinatura expirada, chave expirada ou revogada são recusadas pelo consumidor.
- O consumidor compara o **fingerprint da chave primária** com o valor configurado pelo operador. Assinar com subchave é aceito desde que a primária corresponda. O design recomenda chave primária apenas de certificação, mantida fora do host do emissor, e subchave de assinatura com validade limitada.
- O consumidor importa a chave pública de um arquivo indicado pelo operador para um chaveiro isolado e temporário, sem servidor de chaves. Portanto a **chave pública** e o **fingerprint** precisam chegar ao operador por um canal independente do pacote. Chave que viaja só dentro do pacote não é âncora de confiança.

Separação de funções:

- A **chave privada nunca entra no contêiner** nem em artefato da cadeia. A assinatura é um passo posterior à destruição da instância, no host do emissor, sem necessidade de rede.
- Antes de assinar, o emissor reconfere os hashes do pacote e do recibo C2 e exibe ao signatário o que será atestado: `l0.id`, `l0.sha256`, `snapshot_id`, contagens e o hash do recibo L0.
- **Uma assinatura por L1.** Um reempacotamento do mesmo L0 serve para provar igualdade de bytes; ele não gera nova assinatura distribuída. O Estágio 1 registra o hash da assinatura recebida em seu manifesto e exige igualdade entre reensaios, o que pressupõe uma única assinatura canônica.

Ciclo de vida: geração e guarda (P4); registro do fingerprint e da chave pública (P5); rotação por nova subchave com reexportação da chave pública; revogação por certificado de revogação incluído na chave pública reexportada. Como o chaveiro do consumidor é isolado e não consulta servidores, a revogação só tem efeito quando o arquivo de chave pública em uso pelo operador é atualizado — o runbook deve dizer isso explicitamente.

O que a assinatura atesta: que o detentor da chave do emissor afirma que aquele L1 foi produzido pela cadeia a partir daquele L0. Ela não prova, por si só, que o procedimento foi seguido; os recibos e a reprodutibilidade (decisão 8) dão a parte verificável.

### 7. Critérios de recusa (falha fechada)

Toda recusa encerra a tentativa, não publica pacote aceito, não gera assinatura, destrói a instância e deixa diagnóstico sem valores da origem. Não há modo "continuar mesmo assim".

| Elo | Recusa quando |
|---|---|
| Autorização | não há autorização datada do pesquisador para a captura, para a emissão ou para as escritas de manutenção na cópia de trabalho |
| L0 | arquivo não regular, link simbólico ou modificado durante a leitura; SHA-256 diferente do recibo; recibo ausente, incompleto ou com credencial; conteúdo além do banco `neo4j`; espaço insuficiente para a cópia de trabalho |
| Contêiner | digest da imagem diferente do fixado; interface de rede além de loopback; L0 não montado somente leitura; diretório de saída já existente; licença não aceita explicitamente |
| Store | `database check` falha; `recoveryRequired` verdadeiro; migração ou recuperação do banco `neo4j`; formato do store ou última transação diferente entre antes e depois |
| Servidor | banco não reportado `online` e `read-only`; leitor com privilégio além de `ACCESS`, `MATCH`, `SHOW CONSTRAINT`; sondagem de escrita aceita pelo servidor |
| Fachada | consulta fora da lista fechada; sessão fora do modo de leitura; coleta em mais de uma transação de leitura; qualquer C1–C12 falha; credencial encontrada na varredura das saídas |
| L1 | envelope com chave fora do contrato ou acima de 64 KiB; `c2.id` diferente do hash do recibo C2; bloco de congelamento diferente das cópias locais; base D11 derivada diferente da esperada informada; perfil incompatível com a classe do dado |
| Pós-coleta | SHA-256 de L0 diferente depois da destruição da instância |
| Assinatura | chave do signatário com fingerprint primário diferente do registrado; assinatura não binária, não destacada ou múltipla; pacote alterado entre conferência e assinatura |
| Autoverificação | o pacote assinado não passa em `entrada_l1.ler_l1` com a chave pública e o fingerprint registrados |

A última linha fecha o ciclo: o emissor só declara sucesso depois de o próprio consumidor aceitar o pacote.

### 8. Reprodutibilidade do empacotamento

Dois empacotamentos independentes do **mesmo L0**, com o mesmo commit do emissor, a mesma imagem (digest), a mesma configuração e o mesmo ambiente Python, em contêineres, volumes e diretórios distintos, produzem SHA-256 idênticos para `l1.json`, `manifest.json`, os três JSONL e `recibo-c2.json`. A comparação é exata, sem tolerância. Diferença é falha de aceite e bloqueia a assinatura.

Ficam fora da comparação, por contrato: `l1.json.sig` (uma só, decisão 6) e `recibo-operacional.json` (relógio, host, identificadores do contêiner, operador, caminhos).

Fontes de não determinismo já identificadas e seu tratamento: relógio da exportação (decisão 5); identificadores de elemento dependentes da instância (decisão 5); versões de bibliotecas no manifesto (ambiente fixado); ordem de registros (serialização canônica e ordenação existentes em `contrato.py`); senhas geradas (nunca gravadas).

A reprodutibilidade é prometida para o mesmo L0 e o mesmo ambiente. Não se promete igualdade entre versões diferentes do servidor ou do emissor; nesses casos a comparação é informativa.

### 9. Estágio 2: mesmo retrato, mesma cadeia, formato do pacote em aberto

As tarefas 3.1/3.2 pedem execução "no mesmo retrato" com "pacotes L1 do fluxo D3 verificados". O harness (`src/evaluation/structural_pilot_bundle.py`, `structural_retrieval.py`) admite um bundle próprio (manifesto, unidades, livro de recibos com hash confiável obtido fora do pacote) e hoje só aceita a classe `synthetic`; `access_gate` nega toda leitura real com `offline_build_no_real_reader`.

Este design fixa as invariantes que qualquer pacote L1 adicional para o Estágio 2 terá de cumprir: derivar do **mesmo L0** e do **mesmo `snapshot_id`** do pacote do Estágio 1; ser produzido pela mesma fachada C2, com consultas em lista fechada; ser assinado pelo mesmo emissor; ter recibo C2 próprio encadeado ao mesmo recibo L0. O formato real desse pacote e o leitor real do harness não são definidos aqui (P9).

**Evidência e pendências para 3.1/3.2 (tarefa 6.2, conforme P9(a)).** Na base com #488 e #489, o runbook D3 registra apenas a emissão do pacote do Estágio 1; não há formato nem emissão do L1 específico do Estágio 2. No lado consumidor, `tests/test_structural_pilot_bundle.py` verifica que tanto a preparação quanto o replay recusam a entrada marcada como real com `offline_build_no_real_reader` mesmo com todos os demais campos de acesso preenchidos em fixture. O ensaio offline não substitui o leitor real nem verifica um L1 D3 para esse consumidor.

- **3.1 (piloto):** falta definir e emitir o pacote específico, e implementar no harness um leitor offline que verifique a assinatura e a cadeia L0/C2 antes de aceitar os dados do piloto, incluindo a identidade do retrato compartilhado. O pacote deve respeitar o requisito *Invariantes para pacotes adicionais do mesmo retrato* acima; o L1 do Estágio 1 não substitui esse pacote. Mesmo com essa integração, o piloto segue condicionado à autorização explícita registrada e à verificação do L1; roda em modo somente leitura, sem LLM, e registra o gate sem trocar perguntas ou ajustar o limiar.
- **3.2 (rodada completa):** herda a lacuna de entrada de 3.1 e só prossegue depois de o piloto passar no limiar, para a coorte autorizada e segundo o pré-registro. A entrega de D3 sozinha não libera nem comprova nenhuma das duas execuções.

## Notas do Apply — grupo 3 (29/11/2026)

O grupo 3 foi exercitado com **servidor fictício**: banco sintético criado em Neo4j 2026.04.0 Enterprise e restaurado em 2026.10.1, em contêineres sem rede. Nada abaixo foi exercitado com dado real. Os itens marcados **a conferir** são leituras que a implementação fez do texto das decisões e que cabe ao pesquisador confirmar ou corrigir; nenhum deles altera decisão por conta própria.

- **Runtime e imagem.** Docker 29.10.1. Imagem `neo4j@sha256:3483f2c9b28f7b9a0114e7942a1df11ed2d40728ed0b4435254dfb8ef029e65b` (oficial, `2026.10.1-enterprise`), obtida uma única vez, em etapa separada. Licença `evaluation` (P6), declarada por quem executa.
- **Onde roda a fachada — a conferir.** A decisão 2 diz que a fachada "roda no mesmo namespace de rede" da instância. A imagem oficial não tem Python, e instalar algo nela mudaria a imagem fixada. A implementação mantém o contêiner em `--network none` (só `lo`, nenhuma porta) e roda a fachada em **outro** namespace de rede, criado por ela mesma, também só com `lo`; os dois loopbacks são ligados por tubos de `exec` do runtime (entrada e saída padrão), sem socket no host. Preserva-se o que a decisão protege — nenhuma rota de rede até a origem ou para fora, nenhuma porta exposta — mas não a letra de "mesmo namespace". Como a origem escuta no loopback do próprio host (P1), a fachada no namespace do host seria pior: ali `127.0.0.1:7687` é a origem.
- **Uma única transação de leitura — a conferir.** O servidor real não deixa um comando administrativo (`SHOW CURRENT USER`) dividir a transação com a leitura do grafo, e o leitor de três privilégios não pode executar `SHOW ROLE … PRIVILEGES` nem `dbms.components()`. Como no ensaio exploratório, os metadados vêm do administrador da instância descartável, em sessões separadas (decisão 3); o leitor confirma a própria identidade em uma sessão de leitura e extrai **os dados** em uma única transação de leitura, em outra. O critério de recusa "coleta em mais de uma transação de leitura" é aplicado aos dados.
- **Formato do store contra o recibo L0.** Além de comparar antes e depois, o ciclo recusa quando o formato do store restaurado difere de `origem.formato_store` do recibo L0. É a forma nativa de detectar artefato trocado ou conversão de formato na restauração.
- **Migração e recuperação.** Conferidas por `recoveryRequired`, formato e última transação antes e depois, e pela ausência de menção a migração, atualização ou recuperação nas linhas do log do banco `neo4j`. As linhas do banco `system` não entram: ele é criado na hora pela instância descartável.
- **Compatibilidade de versão (3.8).** O banco fictício criado em 2026.04.0 abriu em 2026.10.1 sem migração: formato `block-block-1.1` e última transação iguais, e o banco manteve a versão de kernel com que foi criado. A fixture é pequena e foi criada pela imagem oficial, não pelo Neo4j Desktop da origem; o portão sobre o L0 real continua obrigatório (tarefa 5.2).
- **L0 é um dump — lacuna, reduzida em 01/12/2026.** A restauração implementada usa `neo4j-admin database load --from-stdin` (`conteiner._SH_RESTAURAR`). A resposta a P2 é backup online, cujo artefato tem outro formato. O ensaio sintético A/B/C (item seguinte) mostrou que o **mesmo comando** restaura um backup full online, e que `--from-path` também o restaura. Continua sem exercício o ciclo completo (`ciclo.py`) com um backup como L0 — portões do store, C1–C12, recibos e comparador; o critério de recusa ainda se chama `artefato_nao_e_dump_do_banco_neo4j` —, assim como backup diferencial ou cadeia de backups e qualquer contato com a origem real. A lacuna segue bloqueando a tarefa 5.1 pela rota Avell, junto com a conferência de P2.
- **Ensaio sintético A/B/C de restauração (01/12/2026).** Banco sintético (dois nós `:Norma`, uma aresta `REVOGA`) criado em contêiner sem rede com a imagem `DIGEST_ORIGEM` (2026.04.0 Enterprise), de onde saem um backup full online (`database backup --type=full`, servidor no ar) e, com o servidor parado, um dump. Em contêineres novos com `conteiner.DIGEST_FIXADO` (2026.10.1 Enterprise): **A** dump por `load --from-stdin`; **B** backup por `load --from-stdin`; **C** os mesmos bytes do backup por `load --from-path`. Licença `evaluation` aceita pelo pesquisador para este ensaio sintético com essas duas imagens; novas execuções exigem novo aceite explícito do operador (`LEGIA_ENSAIO_ACEITE=evaluation`), e o CI não o define. Conferido em cada braço: kernel 2026.10.1 Enterprise (linha `Neo4j Kernel` de `dbms.components()`, que também lista outros componentes), banco `read-only`/`online`, escrita recusada especificamente por modo somente leitura (GQLSTATUS `42N18`; o `cypher-shell` não exibiu o código `Neo.*`), nós, rótulos, tipo e direção da aresta, SHA-256 da entrada igual antes e depois, B e C com bytes idênticos, isolamento (`--network none`, só `lo`, sem porta) e limpeza conferida. Resultado: duas execuções nativas consecutivas (forma `pytest` e forma `python -m`), A, B e C aprovados nas duas e nada remanescente; os SHA-256 dos artefatos sintéticos mudam entre execuções (instantes registrados no próprio artefato), e por isso a igualdade B = C e a estabilidade antes/depois são conferidas dentro de cada execução. Uma tentativa anterior do mesmo ensaio havia parado por filtrar `dbms.components()` sem restringir ao kernel; o harness consolidado filtra por `Neo4j Kernel`. Teste: `tests/test_cadeia_d3_ensaio_load_docker.py` (nativo, com aceite) e `tests/test_cadeia_d3_ensaio_load.py` (offline, harness apenas); comando no runbook, seção 3.4. **Não é** homologação da origem real, nem prova de backup diferencial ou de cadeia de backups, nem emissão de L1; a tarefa 5.2 segue aberta.
- **Conteúdo além do banco `neo4j`.** Um dump contém um banco só. O ciclo recusa artefato que a restauração não aceite como dump do banco `neo4j` e confere que a cópia de trabalho só tem esse banco antes de abrir o servidor.
- **Espaço para a cópia de trabalho — a conferir.** Exige-se o maior entre 8 × o tamanho de L0 e 2 GiB livres no volume de trabalho. O fator é heurístico e não foi calibrado com o L0 real.
- **Autorização de P7.** A referência datada à autorização das escritas de manutenção é exigida antes de criar qualquer coisa e fica no recibo operacional (campo `autorizacao_manutencao`, fora da comparação).
- **Destruição conferida também na recusa.** Em sucesso ou em recusa, o ciclo remove a instância e o volume e confere que nada com o rótulo da tentativa permanece, com uma segunda tentativa. Se a destruição não puder ser confirmada (recurso remanescente, conferência impossível ou runtime indisponível), a tentativa termina em recusa do elo `limpeza`, que traz os nomes a remover e preserva a recusa original. Coberto com runtime simulado.
- **Tarefa 3.7.** Não executada: a resposta a P7 não a pediu.

## Modelo de ameaça e garantias

Ativos: integridade e disponibilidade da instância de origem; integridade do retrato analisado; validade do pré-registro; segredos (credenciais da origem, chave privada do emissor).

| Ameaça | Controle | Limite do controle |
|---|---|---|
| Escrita acidental na origem durante a leitura experimental | A origem só participa da captura de L0; toda leitura posterior é em cópia | A captura em si depende do método escolhido (P2) |
| Análise sobre retrato diferente do declarado | Hashes encadeados de L0 ao envelope; `snapshot_id` derivado do conteúdo; autoverificação | Não detecta captura incorreta declarada como correta |
| Pacote adulterado em trânsito ou em repouso | Assinatura sobre o envelope; hashes e tamanhos de cada arquivo conferidos antes da leitura | Depende de o operador usar o fingerprint obtido por canal independente |
| Troca do emissor por chave não confiável | Fingerprint primário fixado fora do pacote; chaveiro isolado, sem servidor de chaves | Comprometimento da chave privada |
| Exfiltração ou dependência externa no caminho analítico | Contêiner só com loopback; análise dos Estágios 1 e 2 lê arquivos, sem rede | Não cobre o host fora do contêiner |
| Privilégio excessivo do leitor | Leitor com três privilégios, banco read-only, lista fechada, sondagem de escrita | Papel administrativo local existe dentro da instância efêmera |
| Vazamento de credenciais nos artefatos | Nenhuma credencial da origem entra na cadeia; senhas efêmeras em memória; varredura das saídas | — |
| Alteração de L0 pelas escritas de manutenção | L0 montado `ro`, nunca aberto; hash conferido antes e depois | — |
| Resultado ajustado por recaptura seletiva | Uma autorização por captura, recibo L0 imutável, registro de toda tentativa no recibo operacional | Controle procedimental, não criptográfico |
| Imagem ou ferramenta trocada | Digest da imagem e hash da configuração no recibo C2 | Confiança no conteúdo da imagem fixada |

Fora do modelo: comprometimento do host de captura ou do emissor com privilégio de administrador; conluio do executor com o signatário; vulnerabilidades do Neo4j ou do GnuPG. A cadeia dá rastreabilidade e detecção de adulteração posterior, não prova de honestidade do executor.

**Garantias resumidas**

1. **Origem nunca mutada:** depois da captura, nenhum processo da cadeia tem credencial, rota de rede ou montagem que alcance a origem.
2. **Sem rede no caminho analítico:** contêiner restrito a loopback; consumo do L1 por arquivos.
3. **Menor privilégio:** leitor com `ACCESS`, `MATCH`, `SHOW CONSTRAINT` sobre um banco declarado somente leitura, atrás de lista fechada de consultas.

## Decisões do pesquisador

Nenhum item abaixo foi decidido neste design. As recomendações são sugestões técnicas; nenhuma resposta é assumida, e nenhum fato externo (inventário de hosts, licenças contratadas, chaves existentes) foi verificado.

**Respostas registradas (tarefa 0.1).** Em 29/11/2026, na conversa com o Maestro, o pesquisador respondeu a P5, P7, P8 e P9; cada resposta está anotada junto da pergunta, com as opções originais preservadas.

**Respostas registradas (tarefa 0.2).** Também em 29/11/2026, na conversa com o Maestro, o pesquisador respondeu a P1, P2, P3, P4, P6 e P10; cada resposta está anotada junto da pergunta. O complemento de P1 foi informado no mesmo dia e P3 foi reavaliada e mantida, com acréscimos (ver cada pergunta). Ficam **complementos pendentes** em P2, P4 e P10, e uma **condição** em P2, listados sob cada pergunta sem valor presumido. A tarefa 0.2 permanece desmarcada em `tasks.md`. Nenhuma etapa da seção 5 começa sem as decisões e autorizações aplicáveis; as pendências específicas do backup online no Avell não se aplicam à alternativa da decisão 1.

### P1. Qual instância e host é a origem, e quem executa o dump?

- **(a)** A instância principal no host Avell, com o próprio pesquisador como executor.
- **(b)** A mesma instância, com execução delegada a um agente sob supervisão e autorização por sessão.
- **(c)** Outra instância ou réplica designada pelo pesquisador.
- **Recomendação:** (a). O executor assina, por meio do recibo L0, declarações sobre a origem que só quem a opera pode sustentar; e o acesso de agentes à origem é justamente o que D3 retira do caminho. Também cabe ao pesquisador dizer em que host roda o contêiner (o mesmo da origem ou outro) e com qual runtime.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a).** A origem é a instância principal no host Avell, com o próprio pesquisador como executor do dump.
- **Complemento informado pelo pesquisador (29/11/2026, na conversa com o Maestro):**
  - A instância principal (origem) é o DBMS do Neo4j Desktop no host Avell, servidor Neo4j 2026.04.0.
  - Essa instância foi criada em 28/11/2026 e populada pelo próprio pesquisador por **restauração** do backup de 18/11 (`neo4j-completo-verificado-20261118.tar.gz`, SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`).
  - O contêiner da cadeia roda nesse mesmo host Avell, com o Docker já instalado (29.10.1).
  - Com isso o complemento de P1 está completo.

### P2. Qual método de captura, em que janela, com que autorização?

- **(a)** Backup online, sem parar a instância (depende da edição e da versão em uso).
- **(b)** Dump offline, com parada programada da instância durante a captura.
- **(c)** Reuso de um backup já existente (ver P3).
- **Recomendação:** (b) se a edição não oferecer backup online, com janela curta escolhida pelo pesquisador; (a) se oferecer. Em qualquer caso, autorização datada por captura, citada no recibo L0. A disponibilidade de cada método na versão instalada precisa ser conferida na documentação da versão antes de marcar a janela.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a).** Backup online, sem parar a instância. **Condição:** a disponibilidade do backup online na edição e na versão instaladas ainda precisa ser conferida na documentação antes de marcar a janela; se não houver, a questão volta ao pesquisador — a opção (b) **não** é assumida como substituta.
- **Pendente, ainda não informado pelo pesquisador (nenhum valor é presumido):** a janela da captura e a autorização datada por captura.
- **Informação de ensaio sintético (01/12/2026), não resposta:** o ensaio A/B/C (ver *Notas do Apply*) mostrou backup full online funcionando na imagem oficial `neo4j:2026.04.0-enterprise` com licença `evaluation` e o artefato restaurado em 2026.10.1. Isso **não** satisfaz a condição acima: a instalação da origem é o Neo4j Desktop, não a imagem, e a conferência na documentação da edição e versão instaladas continua pendente.

### P3. O backup de 18/11 pode servir de L0?

Registro histórico de 29/11/2026, preservado para a rota Avell. Para a alternativa aprovada, ver decisão 1: o tar serve como insumo, não como L0.

Fatos registrados no ensaio exploratório: o arquivo tem SHA-256 conhecido e dele foi derivada uma base de 8.764 IDs numéricos; ele precede a decisão de 27/11; identidade e condições da instância, instante transacional, procedimento de captura e cadeia anterior à entrega **não foram estabelecidos**; ele é um tar do DBMS completo, não só do banco `neo4j`; e seu conteúdo **já foi analisado** no ensaio, com resultado observado e um desvio pós-resultado registrado.

- **(a)** Não: fazer nova captura pelo procedimento desta change.
- **(b)** Sim, com desvio datado: aceitar o arquivo como L0, com recibo L0 que declare explicitamente as lacunas e a observação prévia do resultado, e L0 reduzido ao banco `neo4j`.
- **(c)** Nova captura como L0 e o backup de 18/11 apenas como comparação informativa de `snapshot_id`.
- **Recomendação:** (c), ou (a) se a comparação não interessar. Não foi verificado se a base derivada do arquivo de 18/11 coincide com a referência externa D11 do perfil `d3`, nem se a origem mudou desde então; se o conteúdo for o mesmo, uma nova captura reproduz o mesmo `snapshot_id` e acrescenta a proveniência que falta.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (c).** Nova captura como L0; o backup de 18/11 serve apenas de comparação informativa de `snapshot_id`.
- **Fato novo e reavaliação (29/11/2026, na conversa com o Maestro).** O pesquisador informou que a instância principal foi restaurada do backup de 18/11 em 28/11/2026; portanto uma nova captura dessa instância deriva do mesmo conteúdo já analisado no ensaio exploratório. À luz desse fato o pesquisador reavaliou P3 e **manteve a resposta (c)**, com três acréscimos:
  1. **Declaração obrigatória no recibo L0:** a instância de origem foi restaurada em 28/11/2026 a partir do backup de 18/11 (SHA-256 `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`); a custódia anterior a esse backup não foi estabelecida; e o conteúdo já foi analisado no ensaio exploratório.
  2. **A comparação de `snapshot_id` passa a ser verificação antes da assinatura:** o `snapshot_id` da nova captura deve ser igual ao do ensaio exploratório (`snap-e00a2751f046cf19`) se nada foi escrito na instância desde a restauração. Diferença significa escrita posterior e precisa ser explicada pelo pesquisador antes de assinar. Não é recusa automática: é um portão que exige declaração.
  3. **Desvio na change do Estágio 1**, registrado por outra PR. Aqui ele é apenas citado; esta change não edita `stage1-normative-degradation` nem o pré-registro.
- **Lacuna registrada, sem ampliar o esquema (29/11/2026):** o esquema atual de `recibo-l0.json` não tem campo próprio para as declarações do item 1, e o validador não as exige. Elas cabem como textos em `limitacoes` (o validador aceita, inclusive o SHA-256), mas a presença depende de quem redige o recibo. A verificação do item 2 também não está no código: é conferência do signatário, descrita no runbook. Fica pendente decidir se o esquema ganha campo e validação próprios e se a verificação do `snapshot_id` vira portão no código.

### P4. Qual chave GPG assina, e onde ela fica guardada?

- **(a)** Chave nova dedicada ao papel de emissor do projeto, com primária só de certificação guardada fora do host e subchave de assinatura com validade.
- **(b)** Chave pessoal já existente do pesquisador.
- **(c)** Chave nova em dispositivo de hardware.
- **Recomendação:** (a), ou (c) se houver dispositivo disponível. Uma chave dedicada limita o que a confiança no fingerprint autoriza e pode ser revogada sem afetar outros usos. Ficam com o pesquisador: algoritmo, validade, local de guarda da primária e do certificado de revogação, e quem pode assinar.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a).** Chave GPG nova, dedicada ao papel de emissor do projeto, com primária só de certificação guardada fora do host e subchave de assinatura com validade.
- **Pendente, ainda não informado pelo pesquisador (nenhum valor é presumido):** algoritmo, validade, local de guarda da primária e do certificado de revogação, e quem pode assinar.

### P5. Onde o fingerprint confiável e a chave pública ficam registrados?

- **(a)** Em arquivo versionado em `docs/ops/`, por PR do pesquisador.
- **(b)** Fora do repositório, entregues ao operador a cada execução.
- **(c)** As duas coisas: versionado e conferido contra uma segunda fonte no momento da execução.
- **Recomendação:** (c). O registro versionado dá histórico e revisão; a segunda fonte evita que um commit sozinho troque a âncora de confiança.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (c).** O fingerprint confiável e a chave pública ficam versionados em `docs/ops/` **e** são conferidos contra uma segunda fonte no momento da execução. Efeito nas tarefas em fixture: a assinatura e a verificação exigem o fingerprint por duas fontes independentes que concordem; nos testes, as duas fontes são arquivos de teste. O registro real em `docs/ops/` é a tarefa 4.2 `[H]` e não foi feito.

### P6. Qual licença e qual versão do Neo4j rodam no contêiner?

O ensaio usou licença Enterprise `evaluation`, aceita pelo pesquisador para aquele ensaio, e runtime 2026.10.1 sobre store criado em 2026.04.0. O relato indica store em formato `block` e leitor com privilégios granulares.

- **(a)** Enterprise com licença `evaluation`, aceita explicitamente para D3.
- **(b)** Enterprise com licença comercial ou de programa acadêmico, se o pesquisador tiver uma.
- **(c)** Community.
- **Recomendação:** verificar primeiro se (c) é tecnicamente possível — a hipótese, não confirmada, é que não, porque o formato do store e os privilégios granulares do leitor dependeriam da edição Enterprise. Entre (a) e (b), a escolha e a leitura dos termos de licença são do pesquisador; o prazo da licença de avaliação precisa cobrir captura, emissão e eventual reempacotamento. Sobre versão: preferir a mesma da origem para evitar migração de formato; usar versão mais nova só se a fixture nativa mostrar que não há migração.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a), com runtime 2026.10.1.** Enterprise com licença `evaluation` para D3. O aceite dos termos da licença é ato do pesquisador no momento da execução; este registro não o substitui. Como a origem é 2026.04.0, a tarefa 3.8 (compatibilidade de versão em fixture nativa, sem migração) continua valendo.

### P7. As escritas de manutenção na cópia de trabalho efêmera estão autorizadas para D3?

A autorização registrada em 28/11 vale para o ensaio exploratório.

- **(a)** Autorizar, restritas à cópia de trabalho descartável, com L0 conferido antes e depois.
- **(b)** Exigir montagem física somente leitura da cópia de trabalho, após verificar que o servidor inicia assim.
- **Recomendação:** (a), com a verificação de (b) feita em fixture como informação adicional. A decisão 2 foi desenhada para (a).
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a).** As escritas de manutenção do Neo4j estão autorizadas para D3, restritas à cópia de trabalho descartável, com L0 conferido por hash antes e depois. A resposta não pede a verificação de (b); a tarefa 3.7 permanece condicionada a pedido do pesquisador.

### P8. A definição de "fachada C2" deste design é a pretendida?

- **(a)** Sim: C2 é a camada de mediação descrita na decisão 3.
- **(b)** Não: C2 designa outra coisa, a ser informada.
- **Recomendação:** confirmar ou corrigir antes da implementação. O repositório não traz definição anterior, e as branches que tratariam do tema estão vazias.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a).** A "fachada C2" é a camada de mediação descrita na decisão 3 deste design.

### P9. O pacote real do piloto do Estágio 2 entra nesta change ou em outra?

- **(a)** Esta change entrega só o pacote do Estágio 1 e as invariantes de cadeia; o formato real e o leitor do Estágio 2 ficam para a change do Estágio 2 ou para uma posterior.
- **(b)** Esta change é ampliada para também emitir o pacote real do piloto.
- **Recomendação:** (a). O consumidor real do Estágio 2 não existe, e defini-lo aqui editaria, na prática, o escopo de uma change que não deve ser tocada. Consequência a aceitar: concluir esta change destrava 5.2 por inteiro, mas 3.1/3.2 só em parte.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a).** Esta change entrega só o pacote do Estágio 1 e as invariantes de cadeia; o formato real e o leitor do Estágio 2 ficam fora. Consequência aceita pelo pesquisador: concluir esta change destrava a 5.2 por inteiro e as 3.1/3.2 só em parte.

### P10. Onde L0 e os pacotes L1 ficam guardados, por quanto tempo, e quem tem acesso?

- **(a)** Em diretório local privado fora do Git, com retenção definida pelo pesquisador.
- **(b)** Também em cópia de segurança externa cifrada.
- **Recomendação:** (a) como mínimo, com (b) se o pesquisador quiser reensaios futuros independentes do host. L0 contém o corpus completo e os pacotes contêm texto das normas; nenhum deles vai para o repositório.
- **Resposta do pesquisador (29/11/2026, na conversa com o Maestro): (a).** Diretório local privado fora do Git, com retenção definida pelo pesquisador.
- **Pendente, ainda não informado pelo pesquisador (nenhum valor é presumido):** caminho do diretório, prazo de retenção e quem tem acesso.

## Risks / Trade-offs

- **Nada foi exercitado em host real** → as tarefas `[H]` são pontos de verificação, não formalidades; hipóteses sobre Neo4j estão marcadas.
- **Compatibilidade de versão do store** (2026.04.0 na origem segundo o ensaio, runtime mais novo no ensaio) → portão de "sem migração nem recuperação"; decisão em P6.
- **Variante determinística de `origem`** exige mexer no caminho de exportação compartilhado → mudança restrita ao produtor, coberta por teste de compatibilidade com `ler_l1` e pelos testes existentes do retrato.
- **Recibo L0 é declarativo** → atestação pelo emissor e separação entre executor e verificações automáticas; registrado como limite, não escondido.
- **Licença de avaliação tem prazo** → risco de calendário para reempacotamentos; decisão em P6.
- **Estágio 2 só parcialmente destravado** → explícito em P9 e no impacto da proposta.
- **Terceira change ativa** → exceção pontual registrada na proposta; para não prolongar o WIP, a change deve ser fechada assim que o primeiro L1 `d3` for aceito pelo consumidor.

## Alternatives Considered

- **RBAC vivo na origem** (frentes 17/117/119): já substituído por D3; mantém a origem no caminho experimental.
- **Promover o caminho do ensaio exploratório a D3:** não tem atestação de captura nem emissor, usa perfil e envelope próprios, e seu resultado já foi observado.
- **Novo valor de `ambiente` ou novos campos no envelope:** redefine o contrato L1 e altera o consumidor pré-registrado.
- **Somente hashes, sem GPG:** não dá âncora de confiança independente do pacote; o consumidor já exige assinatura.
- **Assinar dentro do contêiner:** coloca a chave privada no ambiente que abre o banco.
- **Uma assinatura por empacotamento:** quebra a igualdade de hashes que o Estágio 1 exige entre reensaios.
- **Exportação lógica direto da origem para JSONL, sem dump:** exige sessão experimental na origem, que D3 exclui, e não deixa artefato L0 reverificável.
- **Imagem "latest" ou `pull` na execução:** impede reprodutibilidade e introduz rede.

## Migration Plan

Não há migração de dados nem de banco. A ordem prevista para o Apply é: respostas do pesquisador (seção acima) → contratos e emissor em fixtures → contêiner com fixture nativa, sem dados reais → runbook em `docs/ops/` → captura e emissão reais, autorizadas → aceite pelo consumidor → disponibilização do L1 às changes dos Estágios 1 e 2. Reversão: descartar o L1 emitido e o registro do fingerprint; a origem não é tocada em nenhum cenário de reversão.

## Open Questions

As perguntas são as dez da seção *Decisões do pesquisador* (P1–P10). Todas bloqueiam as tarefas `[H]`; P5, P7, P8 e P9 também orientam tarefas em fixture. As dez foram respondidas em 29/11/2026 (ver cada pergunta). Continuam em aberto os complementos de P2, P4 e P10, a condição de P2 sobre a disponibilidade do backup online e a lacuna do recibo L0 registrada em P3.
