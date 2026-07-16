# ADR-003: Neo4j como Banco de Grafo

- **Status**: Aceito
- **Data**: 2026-06-29
- **Contexto**: Sistema precisa de um banco que suporte: (a) grafo com ~280k nós e ~700k relacionamentos, (b) busca vetorial nativa (vector index), (c) Cypher para traversal estrutural, (d) transações ACID.

## Decisão

Adotar **Neo4j 5.x** (Community Edition) com índice vetorial nativo (sem plugin GDS, conforme verificado por `probe_gds.py`).

## Consequências

- **Positivas**: índice vetorial nativo (HNSW + cosine); Cypher maduro; ACID; bem documentado.
- **Negativas**: Community Edition tem limitações (sem clustering nativo, sem GDS); licença comercial para casos de produção; janela de memória heap para grafos grandes exige tuning.

## Alternativas consideradas

- **Memgraph**: similar; comunidade menor em PT-BR.
- **Amazon Neptune**: requer AWS; latência de rede.
- **Postgres + pgvector + tabelas de adjacência**: viável para grafos pequenos; degrada em ~1M arestas.
- **TigerGraph**: enterprise; complexidade operacional alta.
