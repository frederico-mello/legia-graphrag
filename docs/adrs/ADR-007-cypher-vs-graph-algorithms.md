# ADR-007: Cypher Patterns vs Algoritmos de Grafo (PageRank, Louvain)

- **Status**: Aceito
- **Data**: 2026-06-29
- **Contexto**: O retrieval principal usa patterns Cypher (semelhança de embedding + expansão por relacionamentos). A análise topológica (centralidade, comunidades) seria melhor com algoritmos de grafo maduros (PageRank, Louvain).

## Decisão

**Retrieval**: usar patterns Cypher (já implementado; testado e validado).
**Análise topológica (paper)**: usar Neo4j GDS se disponível, senão networkx (fallback via export). Probe automático em runtime.

## Consequências

- **Positivas**: cada ferramenta no seu domínio de força; fallback robusto quando GDS indisponível.
- **Negativas**: code paths paralelos (GDS vs networkx); duplicação de lógica.

## Alternativas consideradas

- **Cypher patterns também para PageRank/Louvain**: rejeitado por re-implementar algoritmo maduro; performance ruim em grafos grandes.
- **Apenas networkx, sem tentar GDS**: rejeitado por desperdiçar 10-100× speedup quando GDS disponível.
