# Spec Delta

## Purpose

Produzir, de forma verificável e reprodutível, os pacotes L1 assinados que as execuções pré-registradas consomem, pela cadeia D3 operacional: artefato L0 (rota Avell de P1/P2 ou alternativa da decisão 1 do design) → contêiner efêmero somente leitura + fachada C2 → pacotes L1 assinados com GPG.

## ADDED Requirements

### Requirement: Captura L0 sem mutação da origem
A cadeia SHALL partir de um artefato L0 único contendo somente o banco `neo4j` da instância de origem, identificado pelo SHA-256 de seus bytes e acompanhado de um recibo de captura imutável. A captura SHALL NOT escrever dados, esquema, usuários, papéis ou projeções na origem. O recibo SHALL registrar o instante do retrato, a versão e a edição do servidor de origem, o método, o executor, o estado da origem e a referência à autorização, sem credenciais.

#### Scenario: Recibo de captura completo
- **WHEN** um L0 é apresentado à cadeia com seu recibo
- **THEN** o SHA-256 e o tamanho do artefato coincidem com os do recibo
- **AND** o recibo traz instante do retrato, versão e edição do servidor de origem, método, executor, estado da origem e autorização datada
- **AND** nenhuma credencial, URI com senha ou caminho absoluto aparece no recibo

#### Scenario: L0 divergente do recibo
- **WHEN** os bytes do artefato não correspondem ao SHA-256 registrado, ou o arquivo é link simbólico, não regular ou muda durante a leitura
- **THEN** a cadeia recusa o L0 antes de iniciar qualquer contêiner

#### Scenario: Conteúdo além do banco do estudo
- **WHEN** o artefato apresentado contém o banco `system`, autenticação, certificados, configuração, plugins ou logs da origem
- **THEN** a cadeia recusa o artefato como L0

#### Scenario: Tar preexistente como insumo, nunca como L0
- **WHEN** o pesquisador escolhe a alternativa do tar completo de 18/11/2026
- **THEN** o procedimento SHALL parar antes de restaurar se não houver cópia acessível ou se o SHA-256 divergir de `21a1e2a2054ac600a3027fb00af378779845a25d227721d2925c14ed58376a66`
- **AND** somente com autorização datada o pesquisador restaura em instância descartável isolada dos serviços ativos e gera novo dump com apenas o banco `neo4j`
- **AND** o pesquisador emite no ato recibo v1 fechado com classe `origem`, estado `backup_preexistente`, identificação lógica e características observadas da instância restaurada, método, executor, autorização datada e identidade, tamanho e hash do novo dump
- **AND** o instante do retrato é `2026-11-18T03:00:14Z`, à precisão de segundos, com fonte no checkpoint de desligamento; `limitacoes` registra referência e hash do tar, hora UTC da geração do dump, custódia anterior não estabelecida, análise prévia e ausência de comprovação sobre mudanças posteriores no Avell
- **AND** quem recebe confere de forma independente o tamanho e o SHA-256 do novo dump contra o recibo

### Requirement: Contêiner efêmero isolado e somente leitura
A cadeia SHALL abrir o conteúdo de L0 apenas em uma instância efêmera, criada a partir de imagem fixada por digest, com L0 montado somente leitura, restauração em cópia de trabalho descartável, banco `neo4j` declarado somente leitura e rede restrita a loopback. A instância e a cópia de trabalho SHALL ser destruídas ao final de cada tentativa, com sucesso ou falha. Escritas de manutenção do servidor SHALL ocorrer somente na cópia de trabalho e somente com autorização registrada do pesquisador.

#### Scenario: L0 preservado pelo ciclo
- **WHEN** uma tentativa completa de restauração, coleta e destruição termina
- **THEN** o SHA-256 de L0 conferido depois da destruição é igual ao conferido antes da restauração
- **AND** nenhuma instância ou volume de trabalho da tentativa permanece

#### Scenario: Rede além de loopback
- **WHEN** o ambiente da instância efêmera tem qualquer interface de rede além de loopback
- **THEN** a cadeia recusa a tentativa antes de restaurar L0

#### Scenario: Imagem diferente da fixada
- **WHEN** o digest da imagem em uso difere do digest fixado
- **THEN** a cadeia recusa a tentativa

#### Scenario: Recuperação ou migração do store
- **WHEN** a checagem do store falha, a recuperação é necessária, ou o formato do store ou a última transação confirmada diferem entre antes da abertura e depois do fechamento
- **THEN** a cadeia interrompe a tentativa sem publicar pacote

#### Scenario: Escritas de manutenção sem autorização
- **WHEN** não há autorização registrada do pesquisador para escritas de manutenção na cópia de trabalho efêmera
- **THEN** a cadeia não abre a cópia de trabalho

### Requirement: Fachada C2 de menor privilégio
A fachada C2 SHALL ser o único cliente da instância efêmera. Ela SHALL ler o grafo com um leitor cujo acesso se limita ao banco `neo4j` com os privilégios `ACCESS`, `MATCH` e `SHOW CONSTRAINT`, por consultas de uma lista fechada, em sessão de modo leitura e em uma única transação de leitura. Ela SHALL aplicar as verificações C1–C12 do contrato de retrato antes de publicar qualquer arquivo.

#### Scenario: Consulta fora da lista fechada
- **WHEN** qualquer componente pede à fachada uma consulta que não está na lista fechada
- **THEN** a fachada recusa antes de enviar a consulta ao servidor

#### Scenario: Retrato inconsistente
- **WHEN** alguma verificação C1–C12 falha
- **THEN** nenhum pacote aceito é publicado e nenhuma assinatura é gerada

### Requirement: Somente leitura conferido antes da coleta
Antes de coletar, a fachada C2 SHALL confirmar que o servidor reporta o banco `neo4j` como `online` e `read-only`, que os privilégios efetivos do leitor são exatamente os permitidos e que uma tentativa de escrita fixa e declarada, feita pelo leitor, é recusada pelo servidor. O resultado SHALL constar do recibo C2.

#### Scenario: Coleta em condições conferidas
- **WHEN** a fachada inicia a coleta
- **THEN** o servidor já reportou o banco `neo4j` como `online` e `read-only`
- **AND** os privilégios efetivos do leitor são exatamente os três permitidos
- **AND** a sondagem de escrita foi recusada pelo servidor e o resultado está registrado no recibo C2

#### Scenario: Escrita aceita pelo servidor
- **WHEN** a sondagem de escrita não é recusada pelo servidor
- **THEN** a cadeia interrompe a tentativa sem coletar dados

### Requirement: Pacote L1 compatível com o consumidor existente
A cadeia SHALL emitir o pacote L1 exatamente no contrato validado por `src/normative_cluster/entrada_l1.ler_l1`, sem acrescentar chaves ao envelope `l1.json` e com `manifest.json` e os três arquivos JSONL do contrato de exportação v1. A cadeia SHALL declarar sucesso somente depois de o próprio consumidor aceitar o pacote assinado com a chave pública e o fingerprint registrados.

#### Scenario: Envelope com chave fora do contrato
- **WHEN** o envelope montado contém chave que o contrato não prevê em `l0`, em `c2` ou no topo, ou excede o tamanho aceito pelo consumidor
- **THEN** a cadeia recusa a emissão

#### Scenario: Autoverificação pelo consumidor
- **WHEN** a emissão e a assinatura de um pacote terminam
- **THEN** `ler_l1` aceita o pacote com a chave pública e o fingerprint registrados
- **AND** `c2.modo` é `efemero_ro`, `c2.l0_sha256` é igual a `l0.sha256` e `c2.snapshot_id` é o do manifesto

#### Scenario: Consumidor recusa o pacote emitido
- **WHEN** `ler_l1` recusa o pacote recém-emitido
- **THEN** a emissão é registrada como falha e o pacote não é disponibilizado

#### Scenario: Perfil incompatível com a classe do dado
- **WHEN** é pedido o perfil `d3` para dados sintéticos, ou o perfil `fixture` para um L0 real
- **THEN** a cadeia recusa a emissão

#### Scenario: Base numérica divergente da esperada
- **WHEN** o operador informa o SHA-256 esperado da base D11 e a base derivada do retrato difere dele
- **THEN** a cadeia recusa a emissão antes de assinar

### Requirement: Proveniência encadeada e verificável em cada elo
A cadeia SHALL permitir que um verificador, de posse apenas do pacote L1, dos recibos que o acompanham e da chave pública do emissor, recompute o vínculo entre a assinatura, o envelope, o recibo C2, o recibo L0 e o SHA-256 de L0. O identificador `c2.id` SHALL ser derivado do SHA-256 do recibo C2.

#### Scenario: Cadeia recomputada por terceiro
- **WHEN** um verificador recalcula os hashes a partir dos arquivos do pacote e dos recibos
- **THEN** `c2.id` corresponde ao SHA-256 do recibo C2
- **AND** o recibo C2 corresponde ao recibo L0, ao manifesto e ao `snapshot_id` do envelope

#### Scenario: Recibo trocado
- **WHEN** o recibo C2 ou o recibo L0 que acompanha o pacote é substituído ou alterado
- **THEN** a recomputação de `c2.id` falha e a divergência é detectável sem acesso a L0

### Requirement: Conteúdo fixado pelo recibo C2
O recibo C2 SHALL fixar o SHA-256 do recibo L0, o digest da imagem, a versão e a edição do servidor efêmero, o hash da configuração efetiva, o `snapshot_id` e o SHA-256 do manifesto. O instante do retrato registrado no manifesto SHALL ser o do recibo L0, nunca o relógio da exportação.

#### Scenario: Instante e versão coerentes entre os elos
- **WHEN** o manifesto, o recibo C2 e o recibo L0 de um pacote são comparados
- **THEN** o instante do retrato do manifesto é o do recibo L0
- **AND** a versão e a edição do servidor efêmero são as mesmas no manifesto e no recibo C2

#### Scenario: Recibo C2 incompleto
- **WHEN** falta ao recibo C2 o hash do recibo L0, o digest da imagem, a configuração, o `snapshot_id` ou o hash do manifesto
- **THEN** a cadeia recusa emitir o envelope

### Requirement: Assinatura GPG por emissor de fingerprint fixado
A cadeia SHALL assinar os bytes exatos de `l1.json` com uma única assinatura GPG binária destacada, feita por chave cuja chave primária tem o fingerprint registrado pelo pesquisador fora do pacote. A chave privada SHALL NOT entrar na instância efêmera nem em artefato da cadeia. A assinatura SHALL ocorrer depois da destruição da instância e depois de reconferidos os hashes do pacote. Cada L1 SHALL ter uma única assinatura distribuída.

#### Scenario: Assinatura por subchave do emissor
- **WHEN** o pacote é assinado por uma subchave de assinatura da chave do emissor
- **THEN** o consumidor aceita a assinatura porque o fingerprint primário corresponde ao registrado

#### Scenario: Chave não registrada
- **WHEN** a chave do signatário tem fingerprint primário diferente do registrado
- **THEN** a cadeia recusa assinar

#### Scenario: Pacote alterado antes da assinatura
- **WHEN** algum arquivo do pacote muda entre a conferência final e a assinatura
- **THEN** a cadeia recusa assinar

#### Scenario: Formato de assinatura não aceito
- **WHEN** a assinatura produzida é em modo texto, não destacada ou múltipla
- **THEN** a cadeia a descarta e registra falha de emissão

### Requirement: Recusa explícita sem saída parcial
A cadeia SHALL falhar de modo fechado. Em qualquer recusa ela SHALL encerrar a tentativa, não publicar pacote aceito, não gerar assinatura, destruir a instância efêmera e registrar um diagnóstico que não contém valores da origem nem credenciais. A cadeia SHALL NOT oferecer opção de prosseguir após uma recusa.

#### Scenario: Recusa em qualquer elo
- **WHEN** qualquer critério de recusa dos elos L0, contêiner, store, servidor, fachada, L1 ou assinatura é atingido
- **THEN** a tentativa termina sem pacote aceito e sem assinatura
- **AND** o diagnóstico identifica o elo e o critério, sem conteúdo do corpus nem credenciais

#### Scenario: Ausência de autorização
- **WHEN** falta autorização datada do pesquisador para a captura ou para a emissão
- **THEN** a cadeia não inicia a etapa correspondente

#### Scenario: Aceite do retrato sem autorização operacional
- **WHEN** o retrato é aceito, mas faltam as autorizações correspondentes
- **THEN** o aceite não autoriza restauração, captura nem emissão, nem a execução da tarefa 5.2 do Estágio 1
- **AND** antes da tarefa 5.2 do Estágio 1, a #498 exige referência ao pacote L1 específico, verificação de assinatura e proveniência e autorização expressa para essa tarefa

### Requirement: Empacotamento reprodutível
Dois empacotamentos independentes do mesmo L0, com o mesmo commit do emissor, a mesma imagem, a mesma configuração e o mesmo ambiente, SHALL produzir SHA-256 idênticos para `l1.json`, `manifest.json`, os três arquivos JSONL e o recibo C2. Relógio, identificadores de contêiner, host, operador e caminhos SHALL ficar em recibo operacional separado, fora da comparação. A assinatura SHALL ficar fora da comparação.

#### Scenario: Dois empacotamentos do mesmo L0
- **WHEN** o mesmo L0 é empacotado duas vezes em instâncias, volumes e diretórios distintos
- **THEN** os SHA-256 do envelope, do manifesto, dos três JSONL e do recibo C2 são idênticos
- **AND** a comparação é exata, sem tolerância

#### Scenario: Divergência entre empacotamentos
- **WHEN** algum desses hashes difere entre os dois empacotamentos
- **THEN** a divergência é falha de aceite e o pacote não é assinado

### Requirement: Separação entre a cadeia D3 e o caminho exploratório
A cadeia SHALL emitir o perfil `d3` somente pelo caminho completo L0 → contêiner efêmero → fachada C2 → assinatura. Entradas produzidas pelo caminho local exploratório SHALL NOT ser convertidas, reenvelopadas ou reassinadas como pacotes `d3`.

#### Scenario: Entrada exploratória apresentada como D3
- **WHEN** um pacote do perfil exploratório é apresentado para assinatura como L1 `d3`
- **THEN** a cadeia recusa, porque não há recibo L0 nem recibo C2 produzidos por ela

### Requirement: Invariantes para pacotes adicionais do mesmo retrato
Todo pacote L1 adicional emitido para outro consumidor a partir da mesma captura SHALL derivar do mesmo L0 e do mesmo `snapshot_id`, ser coletado pela fachada C2 com consultas de lista fechada, ter recibo C2 próprio encadeado ao mesmo recibo L0 e ser assinado pelo mesmo emissor.

#### Scenario: Segundo pacote do mesmo retrato
- **WHEN** um pacote adicional é emitido a partir de um L0 já usado
- **THEN** seu recibo C2 referencia o mesmo recibo L0 e o mesmo `snapshot_id` do primeiro pacote
- **AND** sua assinatura é do mesmo emissor registrado
