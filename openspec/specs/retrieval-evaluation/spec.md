# Spec: retrieval-evaluation

## Purpose

Harness experimental para avaliar a qualidade (recall/precision/F1 de citações) e eficiência (latência) dos modos de retrieval do GraphRAG, com suporte a ablação de parâmetros α/β sobre um dataset anotado. Cache determinístico SHA-256 para reprodutibilidade sem custo de re-execução do LLM.

## Requirements

### Requirement: Avaliação de modos de retrieval sobre dataset anotado
O sistema SHALL executar os três modos canônicos de retrieval (vetorial puro, híbrido, grafo puro) sobre um dataset de perguntas com ground truth, produzindo resultados comparáveis e auditáveis.

#### Scenario: Três modos canônicos via variação de α/β
- **WHEN** o usuário solicita uma execução completa da avaliação
- **THEN** o sistema executa cada pergunta do dataset sob três configurações: (α=1.0, β=0.0), (α=0.6, β=0.4), (α=0.0, β=1.0)
- **AND** persiste cada saída (resposta, contextos, normas citadas, latência) em arquivo JSON individual nomeado por hash determinístico da configuração

#### Scenario: Ablação de α em 6 pontos
- **WHEN** o usuário solicita o modo ablação
- **THEN** o sistema executa cada pergunta sob α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} com β = 1 − α
- **AND** mantém fixos: modelo LLM, top_k, prompt, versão do grafo

#### Scenario: Filtragem por categoria de pergunta
- **WHEN** o dataset contém perguntas fora do domínio do grafo (notícias, site, wiki)
- **THEN** o sistema separa essas perguntas em um subconjunto "out-of-domain" reportado apenas qualitativamente
- **AND** exclui do cálculo de métricas quantitativas primárias (recall/precision/F1)

### Requirement: Métricas objetivas de qualidade por citação
O sistema SHALL calcular recall, precision e F1 das citações de normas em cada execução, comparando-as com o ground truth do dataset.

#### Scenario: Extração e normalização de citações
- **WHEN** o sistema processa a saída de uma execução (resposta + contextos)
- **THEN** ele extrai todas as citações de normas via parser regex hierárquico que reconhece `Res X/YY`, `Por Y/YY`, `Delib Z/YY` e variantes textuais
- **AND** normaliza para tupla canonical (tipo, número, ano) com ano em 4 dígitos (window 1990–2099)

#### Scenario: Comparação com ground truth
- **GIVEN** a coluna `Embasamento` do CSV parsed para um conjunto de normas esperadas
- **WHEN** o sistema calcula as métricas para uma execução
- **THEN** reporta Recall = |citadas ∩ esperadas| / |esperadas|, Precision = |citadas ∩ esperadas| / |citadas|, F1 = harmônica
- **AND** trata igualdade semântica entre `Res 9/2024`, `Resolução 9/24`, `Resolução Unesp 9/2024`

#### Scenario: Estatutos e regimentos sem número/ano
- **WHEN** a citação é "Estatuto da UNESP" ou "Regimento Geral" (sem número/ano)
- **THEN** o sistema faz match por substring no título/nome do documento
- **AND** não contabiliza citações implícitas como "a Lei X" (apenas citações canônicas)

### Requirement: Métricas secundárias de eficiência e comportamento
O sistema SHALL coletar métricas de eficiência e taxa de resposta fora-do-escopo para cada execução.

#### Scenario: Latência percentílica
- **WHEN** um conjunto de execuções é agregado por configuração (α, β)
- **THEN** o sistema reporta latência p50 e p95 em segundos
- **AND** separa latência de retrieval (sem LLM) de latência total (com geração de resposta)

#### Scenario: Detecção de out-of-scope
- **WHEN** a pergunta não tem resposta esperada no dataset (coluna `Resposta Certa` vazia ou marcada como "sem conteúdo")
- **THEN** o sistema classifica a saída como correta se o LLM responder "não há conteúdo" ou equivalente
- **AND** reporta taxa de false-positive (sistema responde quando não deveria)

### Requirement: Reprodutibilidade via cache determinístico
O sistema SHALL armazenar todas as saídas em cache determinístico para permitir reanálise sem re-execução do LLM.

#### Scenario: Hash determinístico de configuração
- **WHEN** uma execução é solicitada
- **THEN** o sistema computa hash SHA-256 sobre (pergunta_normalizada, α, β, top_k, llm_model_id, prompt_version)
- **AND** se já existir saída com esse hash, a reutiliza sem chamar o LLM

#### Scenario: Idempotência e continuação
- **WHEN** o processo de avaliação é interrompido e reiniciado
- **THEN** o sistema retoma a partir do último resultado não-cached
- **AND** não re-executa configurações já completas

### Requirement: Relatório tabular consolidado
O sistema SHALL gerar relatório tabular em CSV e visualizações a partir dos resultados.

#### Scenario: Tabela primária de comparação
- **GIVEN** as execuções completas para os 3 modos canônicos
- **WHEN** o relatório é gerado
- **THEN** produz tabela com colunas: modo, n_perguntas, recall_médio, precision_médio, F1_médio, latência_p50, latência_p95, coverage
- **AND** agrega por categoria de pergunta (norm_ref, tema, conceito, artigo) além do total

#### Scenario: Curva F1-vs-α
- **GIVEN** os resultados da ablação de 6 pontos
- **WHEN** o relatório é gerado
- **THEN** produz gráfico de linha com α no eixo X e F1 (médio ± desvio) no eixo Y
- **AND** salva em `data/eval/figures/f1_vs_alpha.png`

#### Scenario: Réplicas para variância
- **GIVEN** a variância natural do LLM
- **WHEN** o usuário solicita réplicas
- **THEN** cada configuração (pergunta, α) é executada 3× com seeds distintas
- **AND** o relatório mostra média ± desvio-padrão para todas as métricas

### Requirement: CLI para orquestração de experimentos
O sistema SHALL expor CLI para executar e analisar experimentos sem código manual.

#### Scenario: Comando completo
- **WHEN** o usuário executa `python scripts/run_evaluation.py --full`
- **THEN** o sistema roda os 3 modos canônicos + ablação de 6 pontos com 3 réplicas sobre o dataset filtrado
- **AND** ao final gera relatório consolidado em `data/eval/results/`

#### Scenario: Comando smoke test
- **WHEN** o usuário executa `python scripts/run_evaluation.py --smoke`
- **THEN** o sistema roda apenas 3 perguntas × 3 modos × 1 réplica (total 9 execuções)
- **AND** valida que o pipeline está configurado corretamente antes de runs longos

#### Scenario: Reprodutibilidade versionada
- **WHEN** o usuário executa qualquer variação
- **THEN** o sistema registra no JSON de saída: hash do commit git atual, versão do prompt, versão do schema do grafo, versão do modelo LLM

### Requirement: Graph metadata instrumentation in evaluation runner
The runner SHALL capture real graph behavior metrics from the retrieval pipeline instead of relying on string matching against `context_raw` formatting.

#### Scenario: Cypher agent metrics captured
- **WHEN** the graph mode or hybrid mode is executed
- **THEN** the runner captures from the pipeline return: list of entities detected by `identify_entity_type`, list of tools selected by the cypher agent LLM, count of norms returned by each tool, total chunks returned
- **AND** these metrics are serialized into `output.graph_metadata` in each run JSON

#### Scenario: Retrieval-level metrics captured
- **WHEN** any mode is executed via `hybrid_retrieve`
- **THEN** the runner captures: number of vector results, number of graph results, subgraph density (edges / nodes² for nodes touched), latency breakdown (vector_ms, graph_ms, merge_ms)
- **AND** these metrics are serialized into `output.graph_metadata` in each run JSON

#### Scenario: Graph metadata available for post-hoc analysis
- **GIVEN** the serialized `graph_metadata` in run JSONs
- **WHEN** the report generator processes evaluation results
- **THEN** it can compute: correlation between `tools_executed` count and F1, correlation between `subgraph_density` and F1, distribution of entity types detected
- **AND** these aggregates are included in the primary report table

### Requirement: End-to-end ablation with LLM (Curva 2)
The system SHALL support running the full query pipeline (retrieval + LLM answer generation) for 6 alpha values over the in-scope dataset, producing F1-answer metrics comparable to the existing retrieval-only ablation (Curva 1).

#### Scenario: Six-point alpha sweep with LLM
- **WHEN** the user requests end-to-end ablation
- **THEN** the system executes each in-scope question under α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} with β = 1 − α
- **AND** for each run, invokes the LLM to generate an answer from the retrieved context
- **AND** extracts citations from the LLM answer for comparison with ground truth
- **AND** persists results with mode label `"end-to-end"` or equivalent

#### Scenario: Dual F1-vs-α curves
- **GIVEN** both the retrieval-only ablation results (Curva 1) and the end-to-end ablation results (Curva 2)
- **WHEN** the report is generated
- **THEN** it produces a dual-line plot: Curva 1 (F1-retrieval vs α) and Curva 2 (F1-answer vs α) on the same axes
- **AND** the gap between curves is interpreted as "LLM aproveitamento gap" in the report discussion

#### Scenario: Consistency with existing modes
- **WHEN** the end-to-end ablation is executed
- **THEN** the α=1.0, β=0.0 run is equivalent to the `vector` mode, α=0.6, β=0.4 is equivalent to `hybrid`, and α=0.0, β=1.0 is equivalent to `graph`
- **AND** results from all 6 alphas are stored with the same JSON schema as existing evaluation runs for unified reporting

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
