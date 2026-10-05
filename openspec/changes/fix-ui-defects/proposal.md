# Proposal

## Why

A interface de consulta apresenta contraste abaixo do WCAG 2.2 AA, retém contexto após limpar, expõe detalhes internos em falhas, rotula método de recuperação como fonte normativa e oferece seleção múltipla quando a execução usa apenas uma fonte. Corrigir esses comportamentos torna a consulta mais acessível, segura e coerente com os resultados efetivamente processados.

## What Changes

- Ajustar a paleta do tema nativo do Gradio para assegurar contraste mínimo de 4,5:1 nos rótulos, botões e estados de texto normal do fluxo principal; remover da abertura o bloco de instruções de `.env` destinado à configuração.
- Fazer a limpeza da conversa apagar também o painel de contexto.
- Manter o traceback no log e apresentar ao usuário uma mensagem fixa de falha, claramente diferente da mensagem de ausência de resultados e sem detalhe interno.
- Rotular itens do painel de contexto com `_extract_result_label(result)` e fallback explícito “Fonte não identificada”; preservar tipo, número e identificador normativo na conversão de `semantic_fallback`, sem usar o método de recuperação como fonte.
- Trocar o seletor de fontes de `gr.CheckboxGroup` por `gr.Radio`, preservando o contrato interno de fontes como lista unitária.
- Atualizar os testes da UI para refletir a seleção única e cobrir os comportamentos corrigidos.

## Capabilities

### New Capabilities

### Modified Capabilities

- `ui-query`: atualizar os requisitos observáveis de acessibilidade, limpeza, tratamento de falhas, identificação de fonte no contexto e seleção de fonte única.

## Impact

- Código: `src/ui.py`, `src/retrieval/pipeline.py`, `src/retrieval/entities.py` e integração de consulta em `legia_graphrag.py`.
- Testes: `tests/test_ui.py` e testes pertinentes de rotulagem/conversão de resultados.
- Dependências e APIs externas: nenhuma dependência nova; controles e tema nativos do Gradio.
