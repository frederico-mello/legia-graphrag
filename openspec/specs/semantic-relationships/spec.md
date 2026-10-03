# semantic-relationships Specification

## Purpose
Criar, verificar e restaurar os relacionamentos semânticos do grafo (DISCUTE_SOBRE entre Artigo e Tema, REGULAMENTA entre Norma e Tema) como fase do pipeline, com contagens reportadas e re-execução idempotente que permite recuperação após destruição acidental.

## Requirements

### Requirement: Criação de relacionamentos semânticos com contagem reportada
O sistema SHALL criar os relacionamentos `DISCUTE_SOBRE` (Artigo → Tema) e `REGULAMENTA` (Norma → Tema) como fase verificável do pipeline, reportando a contagem criada e a contagem total existente por tipo.

#### Scenario: DISCUTE_SOBRE criado e contado
- **WHEN** a fase semântica é executada
- **THEN** cada Artigo cujo texto menciona um Tema recebe um fio `DISCUTE_SOBRE` para esse Tema, conforme o schema documentado (Artigo → Tema)
- **AND** a execução reporta contagem de fios existentes antes e fios criados depois

#### Scenario: REGULAMENTA verificado na mesma fase
- **WHEN** a fase semântica é executada
- **THEN** a contagem de `REGULAMENTA` (Norma → Tema) é incluída no relatório de verificação da fase
- **AND** uma contagem zero gera aviso explícito, não silêncio

#### Scenario: Re-execução idempotente
- **WHEN** a fase semântica é re-executada sobre um banco que já contém os fios
- **THEN** não são criados fios duplicados (MERGE por identidade)
- **AND** a contagem final permanece igual à anterior

### Requirement: Restauração após destruição com evidência registrada
O sistema SHALL permitir restaurar relacionamentos semânticos destruídos por operação anterior, registrando evidência do estado pós-restauração em `data/eval/`.

#### Scenario: Restauração pós-DetachDelete
- **GIVEN** um banco onde `DISCUTE_SOBRE` e `REGULAMENTA` foram zerados por `DETACH DELETE` de nós dependentes
- **WHEN** a fase semântica é re-executada
- **THEN** os fios são recriados para os nós existentes no momento da execução
- **AND** o resultado (contagens finais por tipo) é gravado em arquivo de evidência em `data/eval/` no padrão dos relatórios de estado do grafo

#### Scenario: Contagem divergente do histórico sinalizada
- **WHEN** a contagem restaurada difere da última registrada em `data/eval/`
- **THEN** a evidência registra ambos os valores e a data, sem abortar a execução
