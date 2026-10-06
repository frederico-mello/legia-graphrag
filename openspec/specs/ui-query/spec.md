# ui-query Specification

## Purpose
Define o comportamento observável da interface ao processar consultas, apresentar respostas e distinguir erros de entrada de falhas durante a execução.

## Requirements

### Requirement: Consulta válida apresenta resposta e contexto
A interface SHALL processar os resultados de consulta Graph e Hybrid contendo resposta, contexto bruto e metadados de grafo, apresentar a resposta e retornar o contexto bruto sem expor os metadados de grafo. Os rótulos dos itens do painel de contexto SHALL identificar a fonte normativa quando houver dados suficientes e SHALL usar “Fonte não identificada” quando não houver; o método de recuperação SHALL NOT ser apresentado como rótulo de fonte.

#### Scenario: Consulta Graph ou Hybrid retorna três valores
- **WHEN** uma consulta válida em qualquer modo retorna resposta, contexto bruto e metadados de grafo
- **THEN** a interface inclui resposta e contexto bruto no resultado apresentado e não inclui metadados de grafo na UI

#### Scenario: Resultado possui identificação normativa
- **WHEN** um item de contexto possui tipo, número ou identificador da norma
- **THEN** seu rótulo apresenta a identificação normativa disponível e não apresenta o método de recuperação como fonte

#### Scenario: Resultado sem identificação normativa
- **WHEN** um item de contexto não possui dados suficientes para identificar uma norma
- **THEN** seu rótulo é “Fonte não identificada” e não usa o método de recuperação como fonte

### Requirement: Erros de entrada são distinguidos de falhas de consulta
A interface SHALL identificar e informar entradas inválidas como erros de entrada. Um erro `ValueError` ocorrido após a validação da entrada SHALL ser registrado com traceback e tratado como falha de consulta, não como entrada inválida. A falha de consulta SHALL ser comunicada por uma mensagem segura sem exceção, stack trace ou detalhe interno e distinta da mensagem de ausência de resultados.

#### Scenario: Entrada inválida antes do despacho
- **WHEN** a mensagem submetida é vazia ou contém somente espaços
- **THEN** a interface não executa a consulta e retorna sem apresentar uma resposta de erro de execução

#### Scenario: ValueError durante consulta válida
- **WHEN** uma entrada válida passa pela validação e a execução da consulta lança `ValueError`
- **THEN** a falha é registrada com traceback e não é apresentada como entrada inválida
- **AND** a interface exibe “Não foi possível processar sua pergunta agora. Tente novamente em instantes.” sem detalhe interno
- **AND** a mensagem exibida não é “Nenhum resultado encontrado para esta pergunta.”

### Requirement: A interface da consulta atende ao contraste mínimo para texto normal
A interface SHALL apresentar rótulos, botões e estados de texto normal do fluxo principal com razão de contraste mínima de 4,5:1.

#### Scenario: Contraste do fluxo principal
- **WHEN** são avaliados os rótulos, botões e estados de texto normal do fluxo principal da interface
- **THEN** cada combinação de texto e fundo alcança razão de contraste de pelo menos 4,5:1

### Requirement: Limpar conversa apaga resposta e contexto
A ação de limpar a conversa SHALL apagar o histórico visível do chatbot, o conteúdo do painel de contexto e o estado de evidências da sessão associado aos turnos.

#### Scenario: Limpeza com contexto exibido
- **WHEN** o usuário limpa uma conversa que contém mensagens e contexto de consulta
- **THEN** o histórico do chatbot fica vazio e o painel de contexto também fica vazio

#### Scenario: Limpeza com contexto e evidências exibidos
- **WHEN** o usuário limpa uma conversa que contém mensagens, contexto de consulta e evidências associadas aos turnos
- **THEN** o histórico do chatbot fica vazio, o painel de contexto fica vazio e o estado de evidências da sessão é removido

### Requirement: A consulta permite selecionar uma única fonte
A interface SHALL permitir selecionar no máximo uma fonte por consulta, coerente com o processamento que encaminha uma fonte única, sem alterar o contrato interno que normaliza a fonte para uma lista unitária.

#### Scenario: Seleção de fonte
- **WHEN** o usuário escolhe uma fonte para uma consulta
- **THEN** somente uma fonte fica selecionada e essa escolha é encaminhada como lista unitária para o processamento
