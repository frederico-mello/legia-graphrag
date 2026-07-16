# ADR-001: GraphRAG vs RAG puro

- **Status**: Aceito
- **Data**: 2026-06-29
- **Contexto**: O sistema responde perguntas sobre legislação da UNESP. Legislação é naturalmente relacional (normas alteram/revogam/substituem outras; temas agrupam normas; órgãos aplicam normas). RAG vetorial puro perde essas conexões estruturais.

## Decisão

Adotar **GraphRAG híbrido** com α (peso vetorial) e β (peso de grafo, β = 1 − α), parametrizável por modo. Implementação em `src/retrieval/pipeline.py` e `src/legia_graphrag.py`.

## Consequências

- **Positivas**: permite ablação α ∈ {0.0, 0.2, ..., 1.0} (estudo empírico); preserva relações estruturais da legislação; roteamento Cypher por tipo de entidade.
- **Negativas**: maior complexidade de implementação; latência ligeiramente maior (Cypher + embedding); risco de grafo bagunçado (ver ADR-005 sobre rebuild).

## Alternativas consideradas

- **RAG puro (vetorial)**: rejeitado por perder a estrutura de revogação/alteração.
- **GraphRAG Microsoft (comunidades resumidas)**: rejeitado por custo excessivo de sumários por comunidade e incompatibilidade com o domínio jurídico brasileiro (relações específicas de norma).
