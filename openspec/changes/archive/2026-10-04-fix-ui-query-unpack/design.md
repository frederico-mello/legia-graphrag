# Design

## Context

Ver `proposal.md` para a motivação e `specs/ui-query/spec.md` para o contrato observável. As funções de consulta retornam três elementos; a UI consome somente resposta e contexto bruto. A validação da mensagem em branco já ocorre antes do bloco de consulta.

## Goals / Non-Goals

**Goals:** Manter a assinatura comportamental existente da UI e tornar diagnosticáveis falhas de consulta que não sejam erros de entrada.

**Non-Goals:** Alterar as funções de consulta, expor `graph_metadata`, mudar o formato de conversa ou introduzir novas dependências.

## Decisions

- Desempacotar explicitamente os três componentes em `_dispatch_query`, retornando-os para `respond`; em `respond`, desempacotar também os três e descartar os metadados. Atualizar a anotação de `_dispatch_query` para refletir seus três valores. Alternativa rejeitada: retorno de dois valores, pois esconderia uma parte do contrato declarado do dispatcher.
- Manter a validação de mensagem vazia antes do `try` de execução. Remover a classificação genérica de todo `ValueError` como entrada inválida; a captura remanescente registra traceback e informa falha de consulta, evitando uma categorização sem evidência. Alternativa rejeitada: converter erros da camada de consulta para validação, pois mascara defeitos internos.
- Testar `respond()` com consulta simulada retornando três valores, verificando resposta, contexto e ausência de metadados na saída da UI; cobrir ainda que um `ValueError` após entrada válida não gere a mensagem de entrada inválida.

## Risks / Trade-offs

- [Falha interna pode chegar ao usuário com mensagem menos específica] → Registrar exceção com traceback para diagnóstico e evitar classificar incorretamente como erro de entrada.
- [A exceção poderia conter texto técnico] → Manter o tratamento de erro de consulta já existente para a mensagem ao usuário; o traceback fica no log.

## Migration Plan

Sem migração de dados nem mudança de configuração. Implantar a alteração de UI e os testes juntos; rollback consiste em reverter o commit caso surja regressão na interface.
