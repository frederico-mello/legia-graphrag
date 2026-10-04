# ui-query Specification

## Purpose
Define o comportamento observável da interface ao processar consultas, apresentar respostas e distinguir erros de entrada de falhas durante a execução.

## Requirements

### Requirement: Consulta válida apresenta resposta e contexto
A interface SHALL processar os resultados de consulta Graph e Hybrid contendo resposta, contexto bruto e metadados de grafo, apresentar a resposta e retornar o contexto bruto sem expor os metadados de grafo.

#### Scenario: Consulta Graph ou Hybrid retorna três valores
- **WHEN** uma consulta válida em qualquer modo retorna resposta, contexto bruto e metadados de grafo
- **THEN** a interface inclui resposta e contexto bruto no resultado apresentado e não inclui metadados de grafo na UI

### Requirement: Erros de entrada são distinguidos de falhas de consulta
A interface SHALL identificar e informar entradas inválidas como erros de entrada; um erro `ValueError` ocorrido após a validação da entrada SHALL ser registrado com traceback e tratado como falha de consulta, não como entrada inválida.

#### Scenario: Entrada inválida antes do despacho
- **WHEN** a mensagem submetida é vazia ou contém somente espaços
- **THEN** a interface não executa a consulta e retorna sem apresentar uma resposta de erro de execução

#### Scenario: ValueError durante consulta válida
- **WHEN** uma entrada válida passa pela validação e a execução da consulta lança `ValueError`
- **THEN** a falha é registrada com traceback e não é apresentada como entrada inválida
