# Spec: fast-retrieval-eval

## Purpose

Avaliação retrieval-only do GraphRAG que mede F1 de citações de normas recuperadas sem chamar o LLM, usando um lookup pré-computado `id_norma → Citation`. Permite varredura completa de valores de α em minutos (sem custo de API) para responder à pergunta científica "qual α maximiza a qualidade do retrieval?".

## Requirements

### Requirement: Lookup table `id_norma → Citation` pré-computado
O sistema SHALL construir um mapa determinístico `id_norma → Citation` lendo o primeiro chunk de cada Norma e parseando o cabeçalho no formato longo.

#### Scenario: Construção do lookup
- **WHEN** o usuário executa `python scripts/build_norma_lookup.py`
- **THEN** o sistema consulta Neo4j: `MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma) WHERE c.split = '0' OR c.split = 0 RETURN DISTINCT n.id_norma, c.content`
- **AND** para cada Norma, extrai (tipo, número, ano) via regex de formato longo do cabeçalho do chunk
- **AND** persiste o mapa em `data/eval/norma_lookup.json` como `{"<id_norma>": [{"tipo": "resolucao", "numero": "09", "ano": 1982}]}`
- **AND** reporta cobertura: X/Y normas (X%) com Citation válido

#### Scenario: Idempotência
- **WHEN** o arquivo `data/eval/norma_lookup.json` já existe
- **THEN** o script apenas verifica integridade e sai (sem re-consultar Neo4j)
- **AND** aceita flag `--force` para regenerar

### Requirement: Parser de citações formato longo
O sistema SHALL reconhecer citações de normas no formato longo presente nos headers dos chunks.

#### Scenario: Resolução no formato longo
- **WHEN** o texto contém "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982"
- **THEN** o parser extrai (resolucao, "09", 1982)

#### Scenario: Portaria no formato longo
- **WHEN** o texto contém "PORTARIA UNESP Nº 50, DE 29 DE ABRIL DE 2024"
- **THEN** o parser extrai (portaria, "50", 2024)

#### Scenario: Deliberação no formato longo
- **WHEN** o texto contém "DELIBERAÇÃO Nº 12, DE 15 DE MARÇO DE 2023"
- **THEN** o parser extrai (deliberacao, "12", 2023)

#### Scenario: Lei no formato longo
- **WHEN** o texto contém "LEI 10.261, DE 04 DE JULHO DE 1968"
- **THEN** o parser extrai (lei, "10.261", 1968)

#### Scenario: Compatibilidade com formato curto
- **WHEN** o texto contém "Res 9/2024" ou "Por 50/24"
- **THEN** o parser continua funcionando como antes (formato curto preservado)

#### Scenario: Texto acentuado
- **WHEN** o texto contém acentos ("RESOLUÇÃO", "Nº", "DE 05 DE MARÇO DE 2024")
- **THEN** o parser normaliza (NFKD, remove combining) antes de aplicar o regex
- **AND** extrai corretamente independentemente de acentuação

### Requirement: Avaliação retrieval-only sem LLM
O sistema SHALL medir a qualidade do retrieval (recall/precision/F1 de normas recuperadas) sem chamar o LLM, usando apenas embedding + vector/graph search.

#### Scenario: Varredura de α
- **WHEN** o usuário executa `python scripts/run_retrieval_eval.py --alphas 0.0,0.2,0.4,0.6,0.8,1.0`
- **THEN** para cada (pergunta in-scope, α), o sistema:
  1. Gera embedding da pergunta (cache após 1ª vez para perguntas iguais)
  2. Executa vector search + graph search com o α dado (sem keyword generation, sem LLM answer)
  3. Para cada resultado, obtém `norma_id` e consulta `norma_lookup.json` → Citation
  4. Compara {citações recuperadas} com {ground truth} do `Embasamento`
  5. Calcula recall, precision, F1, cobertura (% perguntas com ≥1 citação correta)
- **AND** persiste cada resultado em JSON individual em `data/eval/results/retrieval_<hash>.json`
- **AND** ao final gera `data/eval/figures/f1_vs_alpha.png` (curva F1 vs α)

#### Scenario: Smoke test
- **WHEN** o usuário executa `python scripts/run_retrieval_eval.py --smoke`
- **THEN** o sistema roda apenas 3 perguntas × 3 alphas (9 runs), validando o pipeline em < 10 segundos

#### Scenario: Sem custo de API
- **WHEN** a avaliação retrieval-only é executada
- **THEN** não são feitas chamadas ao OpenRouter para keyword generation ou answer generation
- **AND** apenas 1 embedding call por pergunta única (cache após a primeira)

#### Scenario: Métricas comparáveis
- **WHEN** a avaliação retrieval-only é concluída para os 3 modos canônicos
- **THEN** as métricas F1 são comparadas com as métricas F1 do harness com LLM (via `run_evaluation.py`) nos mesmos modos
- **AND** a correlação é reportada para validação metodológica

### Requirement: Integração com a CLI existente
O sistema SHALL expor a avaliação retrieval-only via flag `--retrieval-only` na CLI existente.

#### Scenario: Comando retrieval-only
- **WHEN** o usuário executa `python scripts/run_evaluation.py --retrieval-only`
- **THEN** o sistema executa a varredura de 6 alphas sobre 54 perguntas in-scope sem LLM
- **AND** ao final gera CSV + Markdown + curva F1-vs-α

#### Scenario: Comando full otimizado
- **WHEN** o usuário executa `python scripts/run_evaluation.py --full`
- **THEN** o sistema executa retrieval-only primeiro (~5 min), depois 3 modos canônicos com LLM (162 runs, ~2-4h com 3 workers)
- **AND** ao final gera relatório completo com ambas as análises
