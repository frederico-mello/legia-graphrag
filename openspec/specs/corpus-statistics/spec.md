# corpus-statistics Specification

## Purpose
Expose contagens agregadas e atuais do corpus legislativo calculadas a partir dos dados do Neo4j, com informação temporal e cache limitado para consumidores da aplicação.

## Requirements

### Requirement: Contagens do corpus são agregadas a partir do Neo4j
O sistema SHALL disponibilizar contagens atuais de normas agregadas por tipo, órgão e fonte, consultadas no Neo4j e excluindo registros cujos identificadores comecem por `pag-` ou `not-`. O sistema MAY disponibilizar também contagens por tema derivadas de relacionamentos `REGULAMENTA`.

#### Scenario: Contagens básicas solicitadas
- **WHEN** a aplicação solicita as estatísticas do corpus
- **THEN** o resultado inclui agregações por tipo, órgão e fonte calculadas a partir do Neo4j
- **AND** normas com identificadores iniciados por `pag-` ou `not-` não contribuem para essas contagens

#### Scenario: Agregação temática habilitada
- **WHEN** a agregação temática é disponibilizada
- **THEN** as contagens por tema são derivadas dos relacionamentos `REGULAMENTA`

### Requirement: Estatísticas expõem instante de geração e respeitam TTL
O sistema SHALL expor um timestamp de geração junto às contagens e SHALL manter resultados em cache de memória por um TTL configurado. Enquanto o TTL não expirar, solicitações SHALL reutilizar as contagens armazenadas; após a expiração, SHALL atualizar as contagens a partir do Neo4j e o timestamp correspondente.

#### Scenario: Consulta dentro do TTL
- **WHEN** a aplicação solicita estatísticas cujo cache ainda está válido
- **THEN** recebe as contagens em cache e seu timestamp de geração

#### Scenario: Consulta após expiração
- **WHEN** a aplicação solicita estatísticas após o TTL expirar
- **THEN** as contagens são atualizadas a partir do Neo4j e o resultado expõe o novo timestamp de geração

#### Scenario: Primeira consulta sem cache
- **WHEN** a aplicação solicita estatísticas sem resultado em cache
- **THEN** as contagens são lidas do Neo4j e acompanhadas pelo timestamp de geração

### Requirement: Falha de leitura não derruba a montagem da interface
O sistema SHALL expor as estatísticas por uma função Python chamada na montagem da interface, sem servidor HTTP, e a leitura SHALL ser limitada no tempo: quando ela falhar ou o Neo4j não responder dentro do limite, a interface SHALL ser montada normalmente com as estatísticas em estado indisponível, sem contagens e sem timestamp de geração. A indisponibilidade SHALL ser um estado transitório com TTL distinto (`DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0`) e nova tentativa de leitura após esse intervalo, até que uma leitura bem-sucedida substitua o estado por contagens reais, e a falha SHALL ir apenas para o log.

#### Scenario: Neo4j indisponível durante a montagem
- **WHEN** a leitura das estatísticas falha ou o Neo4j não responde dentro do limite de tempo durante a montagem da interface
- **THEN** a interface é montada normalmente com as estatísticas em estado indisponível
- **AND** o resultado não apresenta contagens nem timestamp de geração
- **AND** a falha é registrada apenas em log e a inicialização não é interrompida

### Requirement: Estado indisponível é transitório, com retry declarado
O sistema SHALL tratar o estado indisponível como estado transitório e não como dado. O resultado negativo NUNCA SHALL entrar no cache normal de contagens sem TTL: a leitura falha SHALL ser guardada com o TTL curto e distinto `DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0`, e a tentativa SHALL ser refeita na próxima leitura após esse intervalo, distinto do TTL normal de contagens (`DEFAULT_TTL_SECONDS = 300.0`), até a primeira leitura bem-sucedida substituir o estado por contagens reais. Enquanto esse intervalo durar, leituras sucessivas SHALL reutilizar o estado indisponível sem refazer a consulta ao Neo4j, de modo que a interface não requery o banco a cada pintura. O estado indisponível SHALL expor os campos obrigatórios `last_attempt_at` (instante da última tentativa) e `retry_at` (instante da próxima tentativa), mantendo `generated_at` ausente: ambos SHALL ser registrados antes de a leitura começar, de modo que `retry_at` seja sempre concreto, inclusive quando a leitura expira sem terminar, e corresponda ao mesmo instante em que o cache negativo expira. Ultrapassado esse prazo, uma nova tentativa SHALL ser iniciada mesmo que a leitura anterior continue em andamento, e o resultado dessa tentativa vencida SHALL ser descartado em vez de publicado.

#### Scenario: Estado indisponível expõe os campos de tentativa
- **WHEN** a leitura das estatísticas falha ou o Neo4j não responde dentro do limite
- **THEN** o resultado é um estado indisponível transitório com os campos obrigatórios `last_attempt_at` e `retry_at`
- **AND** `generated_at` permanece ausente e o resultado não apresenta contagens

#### Scenario: Retry após o intervalo distinto do TTL normal
- **WHEN** o intervalo `DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0` expira e uma nova leitura é feita
- **THEN** a tentativa é refeita no Neo4j e, com o banco respondendo, o resultado volta a expor contagens e timestamp de geração
- **AND** esse intervalo permanece distinto do TTL normal de contagens `DEFAULT_TTL_SECONDS = 300.0`

#### Scenario: Leituras repetidas dentro do intervalo não refazem a query
- **WHEN** a interface lê as estatísticas várias vezes dentro de `DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0` com o Neo4j ainda indisponível
- **THEN** as leituras reutilizam o estado indisponível sem nova consulta ao Neo4j

#### Scenario: Resultado negativo não entra no cache normal de contagens
- **WHEN** a leitura das estatísticas falha
- **THEN** o resultado negativo é guardado com o TTL curto e distinto `DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0` e nunca permanece no cache normal de contagens sem expiração

#### Scenario: Leitura que expira devolve retry_at concreto
- **WHEN** a leitura não termina dentro do tempo limite da chamada
- **THEN** o resultado é indisponível com `last_attempt_at` e `retry_at` concretos, registrados antes de a leitura começar
- **AND** o cache negativo gravado expira no mesmo instante declarado em `retry_at`

#### Scenario: Retry liberado com a leitura anterior ainda em andamento
- **WHEN** o prazo da tentativa expira com a leitura anterior ainda em andamento
- **THEN** uma nova tentativa é registrada e iniciada em seguida
- **AND** o resultado da tentativa vencida é descartado em vez de publicado
