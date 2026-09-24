## ADDED Requirements

### Requirement: Comparação lado-a-lado entre backends de candidatos
O harness de avaliação SHALL ser capaz de executar o modo híbrido com cada backend de candidatos (`HYBRID_RETRIEVER_BACKEND=custom` e `graphrag`) sobre o mesmo dataset anotado, produzindo métricas F1/latência diretamente comparáveis entre os dois backends.

#### Scenario: Execução comparativa custom vs graphrag
- **GIVEN** o dataset de 54 perguntas anotadas com o cache determinístico SHA-256 existente
- **WHEN** a avaliação híbrida é executada nos dois backends
- **THEN** cada execução registra o backend usado em seu JSON de saída
- **AND** o relatório consolidado apresenta F1, recall e latência p50/p95 por backend para o mesmo conjunto de perguntas

#### Scenario: Gate de cutover do backend
- **WHEN** os resultados dos dois backends são comparados
- **THEN** o relatório sinaliza aprovação do backend `graphrag` como default somente se F1 não regredir mais de 1 ponto percentual e latência p50 não subir mais de 10% em relação ao backend `custom`
- **AND** a recomendação fica registrada nos resultados mesmo quando o gate reprova o cutover