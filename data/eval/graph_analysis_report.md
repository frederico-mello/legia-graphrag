# Relatório de Análise Topológica do Grafo

## 1. Estatísticas Globais

- **Total de nós**: 283860
- **Total de relacionamentos**: 458832
- **Densidade direcionada**: 5.69e-06

### Distribuição por label

| Label | Quantidade |
|---|---|
| Chunk | 256,607 |
| Norma | 26,596 |
| Artigo | 345 |
| Conceito | 167 |
| Keyword | 100 |
| Tema | 28 |
| Orgao | 14 |
| Checkpoint | 2 |
| EnrichmentCheckpoint | 1 |

### Distribuição por tipo de relacionamento

| Tipo | Quantidade |
|---|---|
| BELONGS_TO | 256,607 |
| MENTIONS | 105,734 |
| HAS_ARTIGO | 67,957 |
| APLICA_A | 26,485 |
| DISCUTE_SOBRE | 1,864 |
| REVOGA | 173 |
| ALTERA | 10 |
| SUPERSEEDS | 2 |

## 2. Componentes Fracamente Conectados (subgrafo normativo)

- **Nº de componentes**: 26411
- **Nº isolados**: 26321
- **Maior componente**: 55 nós

## 6. Discussão e Comparação com Literatura

Esta análise é feita sobre o grafo UNESP como uma rede complexa de citações jurídicas. 
Em literatura de redes legais (Cross & Spriggs 2010), redes de citação de decisões judiciais 
tendem a ser **scale-free** (algumas normas centrais) e **small-world** (atalhos entre áreas). 
Resultados deste relatório devem ser interpretados após o rebuild (ver ADR-005 e `graph_state_pre_apply.md`).
