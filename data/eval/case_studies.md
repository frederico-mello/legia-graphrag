# Casos Qualitativos

Três perguntas que exibem o contraste entre os modos de retrieval.

## Caso 1 — Busca vetorial vence

**Pergunta**: Quais documentos são necessários apresentar para solicitar auxílio acadêmico da Prograd?

| Modo | F1 |
|---|---|
| Vetorial (α=1.0) | 0.333 |
| Híbrido (α=0.6) | 0.000 |
| Grafo (α=0.0) | 0.000 |

## Caso 2 — Busca por grafo vence

**Pergunta**: O que é PROFNIT ?

| Modo | F1 |
|---|---|
| Vetorial (α=1.0) | 0.000 |
| Híbrido (α=0.6) | 0.000 |
| Grafo (α=0.0) | 0.000 |

## Caso 3 — Modo híbrido é ótimo

**Pergunta**: Como é o processo ou formulário de candidatura no Processo Seletivo Olimpíadas Científicas ?

| Modo | F1 |
|---|---|
| Vetorial (α=1.0) | 0.095 |
| Híbrido (α=0.6) | 0.185 |
| Grafo (α=0.0) | 0.000 |
