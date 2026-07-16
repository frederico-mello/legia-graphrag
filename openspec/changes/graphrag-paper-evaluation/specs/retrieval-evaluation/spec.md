## ADDED Requirements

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
