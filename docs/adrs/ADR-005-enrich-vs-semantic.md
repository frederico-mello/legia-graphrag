# ADR-005: Separação `enrich` vs `semantic` como Fases Distintas

- **Status**: Aceito
- **Data**: 2026-06-29
- **Contexto**: O enriquecimento do grafo (artigos, temas, keywords) é uma fase custosa e idempotente. A criação de relacionamentos semânticos (DISCUTE_SOBRE, MENTIONS, SIMILAR_TO) é uma fase ainda mais cara e dependente de embeddings estáveis.

## Decisão

Separar em duas fases distintas (`main.py enrich` e `main.py semantic`), cada uma com seu próprio checkpoint. Permitir re-executar `semantic` (ex: limiar de similaridade diferente) sem re-correr `enrich`.

## Consequências

- **Positivas**: re-tuning barato de limiares; re-enrich explícito (não implícito); checkpoints granulares.
- **Negativas**: usuário precisa entender a ordem; documentação adicional.

## Alternativas consideradas

- **Pipeline monolítico único**: rejeitado por acoplar passos de custo muito diferentes.
- **Pipeline com DAG explícito (Airflow/Prefect)**: rejeitado por complexidade operacional.
