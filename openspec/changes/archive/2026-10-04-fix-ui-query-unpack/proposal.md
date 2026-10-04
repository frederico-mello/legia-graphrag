# Proposal

## Why

A interface desempacota somente dois valores das consultas, embora os modos Graph e Hybrid retornem três, fazendo a consulta válida falhar e apresentar uma mensagem enganosa de entrada inválida. A correção alinha o contrato de retorno e diferencia entradas inválidas de falhas internas, preservando o contexto já exibido sem expor metadados de grafo.

## What Changes

- Ajustar o despacho de consulta da UI ao retorno de três elementos, manter apenas resposta e contexto usados pela interface e corrigir sua anotação de tipo.
- Validar a entrada antes da consulta; registrar falhas `ValueError` posteriores com traceback em vez de classificá-las como entrada inválida.
- Adicionar teste de regressão que exercita `respond()`/`_dispatch_query` com retorno de três valores.

## Capabilities

### New Capabilities
- `ui-query`: Define o comportamento observável da interface de consulta, incluindo retorno bem-sucedido e distinção entre erro de entrada e falha interna.

### Modified Capabilities

## Impact

Afeta `src/ui.py` e `tests/test_ui.py`; nenhum contrato externo de API, dependência ou exibição da UI muda. `graph_metadata` permanece fora da interface.
