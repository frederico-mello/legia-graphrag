# Design

## Context

A UI é construída em `src/ui.py`, com tema e componentes do Gradio; o processamento mantém fontes como lista normalizada, embora a interface hoje permita marcar várias. O painel de contexto é montado em `src/retrieval/pipeline.py` e recebe resultados de caminhos distintos, incluindo `semantic_fallback`. A motivação e os requisitos observáveis estão em `proposal.md` e `specs/ui-query/spec.md`.

## Goals / Non-Goals

**Goals:**

- Corrigir os cinco comportamentos especificados sem introduzir dependências e preservar os contratos internos existentes, exceto pela seleção visual de uma única fonte.
- Manter a origem normativa identificável a partir dos metadados que já existem, sem confundir esses dados com o método de recuperação.

**Non-Goals:**

- Alterar arquitetura de recuperação, implementar consulta multi-fonte ou expor detalhes internos de falha ao usuário.

## Decisions

- **Contraste no tema nativo do Gradio:** ajustar tokens/escala da paleta do tema usado em `build_ui()`, em vez de criar CSS paralelo ou adicionar biblioteca. Validar combinações de primeiro plano/fundo nos rótulos, botões e estados de texto normal do fluxo principal; cada uma precisa atingir pelo menos 4,5:1. Remover da abertura apenas o texto de instrução de `.env`.
- **Limpeza como operação conjunta:** incluir o chatbot e o painel de contexto na mesma atualização do evento de limpeza e zerar ambos. Isso impede que o contexto da consulta anterior permaneça após a conversa ser apagada.
- **Falha segura e distinguível:** conservar o registro do traceback no servidor, mas retornar ao usuário uma mensagem fixa: “Não foi possível processar sua pergunta agora. Tente novamente em instantes.” A ausência de resultados mantém sua mensagem própria (“Nenhum resultado encontrado para esta pergunta.”), evitando apresentar falha operacional como resultado vazio.
- **Rótulo baseado em dados normativos:** compor o rótulo com `_extract_result_label(result)`; quando não houver identificação suficiente, exibir “Fonte não identificada”. Não usar `result['source']` nem método de recuperação como fallback. Na conversão dos resultados de `semantic_fallback`, preservar tipo, número e identificador normativo disponíveis para que a função de rótulo consiga identificar esses itens; não interpretar `result['id']` como identificador normativo sem garantia contratual.
- **Controle de fonte única, contrato interno preservado:** substituir o controle visual múltiplo por escolha única (`gr.Radio`), mantendo o valor escalar convertido pelo normalizador existente em lista unitária para os consumidores atuais. Isso alinha a affordance da UI ao comportamento executado sem implementar recuperação multi-fonte.

## Risks / Trade-offs

- **[Risco] Alterar tokens de tema pode deixar uma das combinações em estados de foco/seleção abaixo de 4,5:1.** → Validar estados relevantes do fluxo principal, além do estado padrão, com cálculo de contraste documentado nos testes ou verificação correspondente.
- **[Risco] Resultados de caminhos distintos podem transportar metadados normativos com nomes/formas diferentes.** → Preservar os campos normativos disponíveis na conversão de `semantic_fallback` e validar rótulo identificado e fallback, sem usar método de recuperação.
- **[Risco] O evento da UI pode fornecer formato inesperado após troca de componente.** → Manter a normalização escalar-para-lista unitária e atualizar testes do contrato visual e do valor encaminhado.

## Migration Plan

Não há migração de dados nem dependência nova. Implantar as alterações conjuntamente com os testes atualizados; rollback consiste em reverter o commit da mudança. A substituição do seletor mantém a interface com uma única fonte, conforme o processamento já suporta.
