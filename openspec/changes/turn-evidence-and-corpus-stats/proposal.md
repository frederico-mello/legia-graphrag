# Proposal

## Why

Hoje, resultados recuperados não formam um contrato estável de evidência associado a cada turno: `id` representa um chunk ou uma norma conforme o caminho, e a deduplicação pode descartar metadados normativos presentes no candidato perdedor. Sem status de conclusão explícito e contagens de corpus obtidas do Neo4j com cache observável, consumidores não conseguem distinguir ausência real de resultados de falha nem apresentar cobertura atualizada.

## What Changes

- Definir evidências associadas a cada turno, com status explícito, filtros usados e identificação normativa separada da identificação opcional de chunk.
- Preservar, na substituição por maior score durante deduplicação, campos normativos vazios no vencedor quando disponíveis no candidato perdedor, sem alterar a regra de ranking.
- Vincular payload de evidências ao estado da sessão pelo ID da mensagem do assistente e limpar esse estado junto com conversa e contexto.
- Disponibilizar agregações atuais de contagens do corpus por tipo, órgão e fonte a partir do Neo4j, com cache em memória de TTL e timestamp de geração; contagem por tema via `REGULAMENTA` é opcional.
- Não incluir a casca visual persistente do Trilho, reservada para change futura.

## Capabilities

### New Capabilities
- `turn-evidence`: contrato de evidências e resultados por turno, estados de busca, identidade normativa/chunk e associação ao estado de sessão.
- `corpus-statistics`: contagens agregadas atuais do corpus consultadas no Neo4j e servidas por função Python com cache e timestamp.

### Modified Capabilities
- `ui-query`: limpar conversa também limpa o estado de evidências associado à sessão.

## Impact

Afeta o pipeline de recuperação e deduplicação (`src/retrieval/ranking.py` e adaptadores de `hybrid.py`, `chunks.py` e `entities.py`), o fluxo de consulta e estado da UI Gradio, e a camada `graph_analysis` responsável por consultas Neo4j. O endpoint é uma função Python invocada na montagem da UI, não um servidor HTTP novo. Não há dependências novas; a leitura e exclusão de registros pag-/not- usam o Neo4j existente. A casca visual do Trilho fica fora deste change.

## Perguntas em aberto

- **Status de turno para falha parcial**: quando a consulta devolve resultados, mas uma ou mais fontes falharam, deve o turno ganhar um quarto status (ex.: `com_evidencias_parciais`) ou o campo de cobertura já gravado por fonte (`resultado_por_fonte`, com `ok`/`vazio`/`falhou`) basta? A decisão fica para uma change futura — esta change grava apenas o par fonte → outcome e mantém os três status atuais (`com_evidencias`, `sem_resultados_apos_busca_concluida`, `erro_ou_consulta_nao_concluida`).