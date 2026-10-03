# Spec: graph-analysis

## Purpose

Análise topológica do grafo Neo4j como rede complexa: estatísticas estruturais (distribuição de grau, densidade, WCC), centralidade (PageRank, Betweenness), detecção de comunidades (Louvain) e relatório consolidado em formato paper-ready, com fallback automático GDS → networkx.

## Requirements

### Requirement: Estatísticas topológicas básicas do grafo
O sistema SHALL computar e reportar estatísticas estruturais do grafo Neo4j para análise como rede complexa.

#### Scenario: Métricas globais
- **WHEN** o usuário solicita análise topológica
- **THEN** o sistema reporta: número de nós (total e por label), número de relacionamentos (total e por tipo), densidade direcionada, número de componentes fracamente conectados (WCC), tamanho do maior componente
- **AND** persiste os valores em `data/eval/graph_stats.json`

#### Scenario: Distribuição de grau por label
- **WHEN** a análise é executada
- **THEN** o sistema computa histograma de degree (in, out, total) para cada label relevante (Norma, Chunk, Tema, Conceito)
- **AND** testa aderência a lei de potência via ajuste log-log (reportando expoente α e R² se aplicar)
- **AND** salva gráfico `data/eval/figures/degree_distribution_<label>.png`

#### Scenario: Componentes conectados de Normas
- **WHEN** o sistema analisa o subgrafo induzido por Normas e relacionamentos normativos (REVOGA, ALTERA, SUPERSEEDS, RELATED_TO)
- **THEN** reporta número de componentes, tamanho do maior, tamanho médio, componentes isolados
- **AND** lista normas em componentes pequenos (potenciais outliers estruturais)

### Requirement: Centralidade de nós via PageRank e Betweenness
O sistema SHALL identificar as normas mais influentes e mais "ponte" do grafo usando métricas de centralidade.

#### Scenario: PageRank em subgrafo normativo
- **GIVEN** o subgrafo de Normas com relacionamentos direcionados (REVOGA, ALTERA, SUPERSEEDS, APLICA_A, REGULAMENTA)
- **WHEN** o sistema computa centralidade
- **THEN** calcula PageRank (via GDS se disponível, senão networkx) com parâmetros padrão (damping=0.85, iterações máximas=1000)
- **AND** reporta top-20 Normas por PageRank com `id_norma`, tipo, ano, score

#### Scenario: Betweenness para normas-ponte
- **WHEN** o sistema computa Betweenness Centrality no subgrafo normativo (não-direcionado para esta métrica)
- **THEN** reporta top-20 Normas por betweenness, identificando "normas-ponte" que conectam áreas temáticas
- **AND** gera visualização destacando top-5 em `data/eval/figures/bridge_norms.png`

#### Scenario: Estratégia de fallback GDS → networkx
- **GIVEN** que o plugin GDS pode ou não estar instalado
- **WHEN** o sistema inicia a análise de centralidade
- **THEN** detecta disponibilidade via probe e escolhe backend automaticamente
- **AND** registra no relatório qual backend foi usado, para reprodutibilidade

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

### Requirement: Relatório topológico consolidado
O sistema SHALL produzir um relatório legível que combine todas as métricas topológicas em formato paper-ready.

#### Scenario: Saída em Markdown
- **WHEN** o usuário executa `python scripts/analyze_graph.py`
- **THEN** o sistema gera `data/eval/graph_analysis_report.md` contendo:
  - Resumo executivo (1 parágrafo) com as 3 estatísticas mais surpreendentes
  - Tabela de estatísticas globais
  - Distribuição de grau com discussão (small-world? scale-free?)
  - Top-20 PageRank e Betweenness
  - Comunidades com caracterização
  - Casos qualitativos: "esta norma X é ponte entre Y e Z porque..."
- **AND** todas as figuras são referenciadas inline

#### Scenario: Comparação com literatura
- **GIVEN** que o público (Didier) é especialista em network science
- **WHEN** o relatório é gerado
- **THEN** ele inclui parágrafos discutindo as métricas comparadas a redes complexas típicas (e.g., redes de citação jurídica anteriores, redes de co-autoria)
- **AND** cita 2-3 referências de literatura de complex networks em domínio legal/jurídico

### Requirement: CLI para análise topológica
O sistema SHALL expor CLI para gerar o relatório topológico sob demanda.

#### Scenario: Comando completo
- **WHEN** o usuário executa `python scripts/analyze_graph.py --full`
- **THEN** o sistema executa todas as análises (topologia + centralidade + comunidades) e gera relatório + figuras

#### Scenario: Comando modular
- **WHEN** o usuário executa com flags específicas (`--topology-only`, `--centrality-only`, `--communities-only`)
- **THEN** apenas o subconjunto solicitado é executado, permitindo re-rodar partes falhas sem refazer tudo

#### Scenario: Detecção de backend
- **WHEN** o script inicia
- **THEN** reporta no stderr qual backend (GDS/networkx) será usado para cada métrica
- **AND** em caso de fallback, alerta sobre tempo de execução esperado

### Requirement: Graph referential integrity analysis
The system SHALL detect and quantify structural integrity issues in the Neo4j graph that affect retrieval quality, producing a report suitable for inclusion in the academic paper.

#### Scenario: Phantom Norma node detection
- **WHEN** the integrity analysis is executed
- **THEN** the system queries for Norma nodes that lack essential properties (tipo IS NULL AND orgao IS NULL AND ementa IS NULL) — likely created by malformed MERGE operations during enrichment
- **AND** reports: count of phantom nodes, count of orphan edges pointing to phantoms (by relationship type: REVOGA, ALTERA, SUPERSEEDS), percentage of total Norma-Norma edges that are invalid
- **AND** produces a table with format: `| Metric | Value | Percentage |`

#### Scenario: Cartesian fan-out quantification (HAS_ARTIGO)
- **WHEN** the integrity analysis is executed
- **THEN** the system computes for each Artigo node: the number of incoming HAS_ARTIGO edges
- **AND** reports: average fan-out per Artigo, maximum fan-out, count of Artigos with fan-out > 1
- **AND** identifies whether Artigo identity is global (shared across all Normas) or scoped (per Norma) based on node properties present (id_norma property vs numero-only)

#### Scenario: Key format mismatch detection
- **WHEN** the integrity analysis is executed
- **THEN** the system samples 10 real Norma nodes and 10 phantom Norma nodes
- **AND** compares their `id_norma` format patterns (numeric-only vs `X/AAAA` slash-separated vs `pag-NNNN` prefix)
- **AND** reports whether the enrichment regex output format matches the canonical Norma key format

#### Scenario: Integrity report output
- **WHEN** the integrity analysis completes
- **THEN** the system saves a Markdown report at `data/eval/graph_integrity.md` containing all findings
- **AND** the report includes: summary statistics table, sample phantom nodes with their source edges, root cause analysis (which enrichment script created the corruption), and impact assessment (how many retrieval queries are affected)
