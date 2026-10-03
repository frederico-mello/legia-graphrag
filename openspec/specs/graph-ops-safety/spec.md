# graph-ops-safety Specification

## Purpose
Impedir que operações destrutivas no grafo (remoção de nós com seus relacionamentos) destruam fios dependentes silenciosamente: toda operação dessas deve evidenciar o antes e o depois e apontar as fases que precisam ser re-executadas.

## Requirements

### Requirement: Operação destrutiva evidencia impacto em relacionamentos
O sistema SHALL, ao executar operação destrutiva que remove nós com relacionamentos (`DETACH DELETE` ou equivalente), registrar contagens de relacionamentos por tipo antes e depois da operação e reportar todos os tipos cuja contagem diminuiu.

#### Scenario: Relacionamentos destruídos são listados
- **WHEN** uma operação destrutiva apaga nós que carregavam fios de um ou mais tipos
- **THEN** o relatório da operação lista, para cada tipo afetado, a contagem antes, a contagem depois e a diferença
- **AND** a saída termina com falha explícita (não sucesso silencioso) quando houve perda

#### Scenario: Operação sem perda conclui normalmente
- **WHEN** a operação destrutiva não remove nenhum relacionamento existente
- **THEN** a operação conclui com sucesso e o relatório registra contagens iguais antes e depois

### Requirement: Perda dispara re-execução das fases dependentes
O sistema SHALL, quando uma operação destrutiva reduzir contagens de relacionamentos, indicar quais fases do pipeline os recriam, para que o operador possa restaurar o estado imediatamente.

#### Scenario: Fases dependentes indicadas na falha
- **GIVEN** a operação destruiu fios `DISCUTE_SOBRE` (Artigo → Tema)
- **WHEN** a verificação pós-operação detecta a queda
- **THEN** a mensagem de falha indica a fase `semantic` (e os comandos correspondentes) como caminho de restauração
- **AND** o estado zerado nunca é reportado como conclusão limpa
