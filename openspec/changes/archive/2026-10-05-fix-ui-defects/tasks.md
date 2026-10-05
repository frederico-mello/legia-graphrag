# Tasks

## 1. Acessibilidade do tema

- [x] 1.1 Ajustar a paleta do tema nativo e remover da abertura o bloco de instruções de `.env`; verificar as combinações de texto/fundo dos rótulos, botões e estados de texto normal do fluxo principal com razão de contraste calculada de pelo menos 4,5:1.
- [x] 1.2 Atualizar ou adicionar verificações da UI para confirmar que o conteúdo de abertura não inclui instruções de configuração `.env` e que todas as combinações aferidas atendem a 4,5:1.

## 2. Limpeza e mensagens de erro

- [x] 2.1 Fazer a ação de limpeza esvaziar chatbot e painel de contexto; verificar com teste que ambos os outputs ficam vazios após uma conversa com contexto preenchido.
- [x] 2.2 Manter o traceback no log e exibir mensagem fixa segura distinta da mensagem de ausência de resultados; verificar que uma falha válida mostra “Não foi possível processar sua pergunta agora. Tente novamente em instantes.”, não contém exceção/detalhe interno e não usa a mensagem de resultados vazios.

## 3. Rótulos normativos do contexto

- [x] 3.1 Usar rótulo derivado dos dados normativos e fallback “Fonte não identificada”, sem incluir o método de recuperação; verificar com resultados identificados e sem metadados normativos que `source` não aparece em nenhum rótulo.
- [x] 3.2 Preservar tipo, número e identificador normativo na conversão dos resultados de `semantic_fallback`; verificar que o rótulo resultante cita a norma quando esses campos estão disponíveis.

## 4. Seleção de fonte única

- [x] 4.1 Substituir o seletor múltiplo por escolha única e manter a normalização interna em lista unitária; atualizar `tests/test_ui.py` e verificar a seleção de uma fonte e o valor normalizado encaminhado.

## 5. Integração

- [x] 5.1 Executar os testes direcionados de UI e recuperação e verificar conjuntamente os cinco critérios observáveis: contraste mínimo, limpeza dos dois painéis, erro seguro distinto de ausência de resultados, rótulo sem método `source` e seleção de fonte única.
