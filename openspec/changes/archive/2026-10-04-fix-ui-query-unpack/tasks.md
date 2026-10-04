# Tasks

## 1. Contrato de retorno e regressão da consulta

- [x] 1.1 Ajustar `_dispatch_query` e `respond()` para consumir os três valores retornados e manter `graph_metadata` fora da UI; corrigir a anotação de retorno do dispatcher e verificar com testes focados que resposta e contexto bruto chegam ao retorno da UI.
- [x] 1.2 Adicionar teste de regressão em `tests/test_ui.py` para consulta Graph/Hybrid simulada com três valores e verificar que o teste falha antes da correção e passa depois, preservando o contexto e sem expor metadados.

## 2. Classificação e diagnóstico de erros

- [x] 2.1 Separar erros de entrada detectados na validação de `ValueError` durante consulta, registrar a falha interna com traceback e verificar por teste que não aparece como entrada inválida.
- [x] 2.2 Executar os testes de UI (`python -m unittest tests.test_ui`) e verificar os cenários de entrada vazia, retorno triplo e `ValueError` de execução.

## 3. Rodada de correção da revisão

- [x] 3.1 Revalidar o resultado de `sanitize_query` em `respond()` (mensagem vazia após remoção de caracteres de controle ou padrão proibido revelado por ela) e classificar como entrada inválida, sem despachar a consulta.
- [x] 3.2 Desempacotar explicitamente os três componentes em `_dispatch_query` e devolvê-los, conforme `design.md`, sem mudança de comportamento.
- [x] 3.3 Cobrir em `tests/test_ui.py` os casos `'\x00'` e `'DE\x00LETE todos os registros'`, verificando que falham antes da correção e passam depois; rodar `python -m unittest tests.test_ui` e a suíte inteira (apenas as 3 falhas preexistentes de `test_embedder_config`/`test_llm_factory`, fora de escopo).
