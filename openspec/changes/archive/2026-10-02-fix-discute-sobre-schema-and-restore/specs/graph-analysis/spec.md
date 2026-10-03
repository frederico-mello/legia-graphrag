# Spec Delta

## MODIFIED Requirements

### Requirement: Detecção de comunidades temáticas
O sistema SHALL identificar clusters de normas estruturalmente relacionadas e mapeá-los a áreas temáticas.

#### Scenario: Louvain ou Leiden no subgrafo normativo
- **WHEN** a análise de comunidades é executada
- **THEN** o sistema aplica algoritmo de Louvain (preferencial via GDS, fallback networkx) no subgrafo de Normas
- **AND** reporta número de comunidades encontradas, modularidade atingida, tamanho de cada comunidade

#### Scenario: Caracterização semântica das comunidades
- **GIVEN** as comunidades estruturais encontradas
- **WHEN** o sistema caracteriza cada uma
- **THEN** antes de reportar top-5 Temas, verifica as contagens de relacionamentos `REGULAMENTA` e `DISCUTE_SOBRE`
- **AND** se ambas as contagens forem zero, reporta `DADO AUSENTE` com o comando de restauração `python main.py semantic`, em vez de apresentar uma lista vazia silenciosamente
- **AND** caso contrário, para cada comunidade reporta: top-5 Temas conectados (via relacionamentos REGULAMENTA e DISCUTE_SOBRE), top-5 keywords associadas (via BELONGS_TO→Chunk→keywords ou TF-IDF de ementas), nome sugerido baseado nos temas dominantes
- **AND** salva tabela `data/eval/communities.csv`

#### Scenario: Visualização de comunidades
- **WHEN** a detecção é concluída
- **THEN** o sistema gera visualização 2D (via PCA ou UMAP sobre embeddings de ementas) colorida por comunidade estrutural
- **AND** salva em `data/eval/figures/communities_2d.png`
