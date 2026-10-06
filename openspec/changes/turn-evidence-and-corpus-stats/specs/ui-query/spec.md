# Spec Delta

## MODIFIED Requirements

### Requirement: Limpar conversa apaga resposta e contexto
A ação de limpar a conversa SHALL apagar o histórico visível do chatbot, o conteúdo do painel de contexto e o estado de evidências da sessão associado aos turnos.

#### Scenario: Limpeza com contexto exibido
- **WHEN** o usuário limpa uma conversa que contém mensagens e contexto de consulta
- **THEN** o histórico do chatbot fica vazio e o painel de contexto também fica vazio

#### Scenario: Limpeza com contexto e evidências exibidos
- **WHEN** o usuário limpa uma conversa que contém mensagens, contexto de consulta e evidências associadas aos turnos
- **THEN** o histórico do chatbot fica vazio, o painel de contexto fica vazio e o estado de evidências da sessão é removido