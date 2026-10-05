## Context

O `graphrag-paper-evaluation` construiu um harness de avaliação que mede F1 de citações em respostas do LLM. Cada run executa: (a) embedding da pergunta, (b) geração de keywords via LLM, (c) retrieval híbrido, (d) geração de resposta via LLM. Com 810 runs totais e ~8,5 min/run, a avaliação completa levaria **~5 dias**.

A descoberta de que:
1. Cada chunk recuperado carrega o cabeçalho da norma (ex: "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982")
2. O header permite extrair (tipo, número, ano) via regex estendido
3. A pergunta científica ("qual α maximiza a qualidade do retrieval?") não depende da resposta do LLM

...permite reduzir o experimento de 5 dias para 5 minutos (varredura de α) + 3h (3 modos canônicos com LLM, 162 runs).

**Stakeholders**: o próprio usuário (Frederico), com prazo de 7 dias e deadline de apresentação para o Prof. Didier.

**Restrições**:
- Ollama em `200.145.2.100:11434` está indisponível → fallback para OpenRouter embeddings (1 call/run)
- Neo4j local em `127.0.0.1:7687` com grafo reconstruído (26.485 Normas, 256.607 Chunks)
- OpenRouter com modelo `inception/mercury-2:nitro` (~$0.25 input / $0.75 output / 1M tokens)
- O parser de citações existente em `src/evaluation/metrics.py` não reconhece formato longo

## Goals / Non-Goals

**Goals:**
1. Reduzir a avaliação completa de ~5 dias para < 4 horas, viabilizando o paper no prazo.
2. Responder à pergunta científica principal: qual α maximiza F1 de retrieval? (varredura em ~5 min)
3. Manter a avaliação dos 3 modos canônicos com LLM para o paper (qualidade da resposta final).
4. Isolar a variável retrieval da variância do LLM (ganho científico + metodológico).
5. Estender o parser de citações para formato longo sem quebrar o formato curto existente.

**Non-Goals:**
- Refatorar o pipeline de retrieval (mantém `query_hybrid_graphrag` existente).
- Otimizar o número de chunks recuperados (top_k=5 mantido).
- Mudar o modelo LLM para a parte com LLM (mantém `mercury-2:nitro`).
- Não substituir o harness existente; apenas adicionar um método `run_retrieval_only()`.

## Decisions

### D1. Lookup table em vez de parsing inline

**Decisão**: Construir um mapa `id_norma → Citation` uma única vez, lendo o primeiro chunk de cada Norma e parseando o cabeçalho. Durante a avaliação, cada chunk recuperado tem `norma_id` → lookup → Citation.

**Alternativas**:
- (a) Parsear o conteúdo de cada chunk recuperado on-the-fly: rejeitado por inconsistência, pois nem todo chunk contém o cabeçalho (chunks de meio do documento não têm).
- (b) Usar properties da Norma (tipo, ano): rejeitado, pois `migrate_opensearch_chunks.py` define `tipo='Norma'` (hardcoded), sem `numero` ou `ano`.
- (c) **Lookup table**: escolhido. Robusto, determinístico, rápido (~30s), idempotente.

**Como**: `MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma) WHERE c.split = '0' OR c.split = 0 RETURN DISTINCT n.id_norma, c.content`. Para cada Norma, parseia o header do primeiro chunk com o parser de formato longo. Persiste em `data/eval/norma_lookup.json`.

### D2. Estender o parser de citações em vez de criar um novo

**Decisão**: Adicionar patterns de formato longo à lista existente em `src/evaluation/metrics.py`, compartilhando a mesma normalização (ano 4 dígitos, tipo canônico, dedup).

**Alternativas**:
- (a) Criar novo parser separado: rejeitado por duplicação de lógica de normalização.
- (b) **Estender parser existente**: escolhido. Mantém compatibilidade, minimiza código.

**Formato longo a ser suportado**:
| Tipo | Exemplo | Regex |
|---|---|---|
| Resolução | `RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982` | `res(?:olu[c]ao)?\s*(?:unesp\s*)?n[ºo.]?\s*(\d+).{1,40}?de\s+(\d{4})` |
| Portaria | `PORTARIA UNESP Nº 50, DE 29 DE ABRIL DE 2024` | `por(?:taria)?\s*(?:unesp\s*)?n[ºo.]?\s*(\d+).{1,40}?de\s+(\d{4})` |
| Deliberação | `DELIBERAÇÃO Nº 12, DE 15 DE MARÇO DE 2023` | `delib(?:eracao)?\s*(?:unesp\s*)?n[ºo.]?\s*(\d+).{1,40}?de\s+(\d{4})` |
| Lei | `LEI 10.261, DE 04 DE JULHO DE 1968` | `lei\s*(?:n[ºo.]?\s*)?(\d+(?:\.\d+)?).{1,40}?de\s+(\d{4})` |

### D3. Retrieval-only bypassa keyword generation + LLM answer

**Decisão**: O método `run_retrieval_only()` chama o pipeline de retrieval diretamente, pulando `create_keyword_generation_step` e `create_generate_answer_step`. Usa apenas sanitize + entity extraction + hybrid_retrieve.

**Alternativas**:
- (a) Rodar o pipeline completo e descartar answer: rejeitado (ainda gasta LLM).
- (b) Criar pipeline novo "bare": rejeitado (duplicação).
- (c) **Bypass seletivo no runner**: escolhido. Reusa `run_capture()` existente com flag `skip_llm=True`, ou wrapper direto sobre `create_hybrid_retrieval_step`.

**Como implementar**: um novo método no harness que:
1. Cria o pipeline LCEL sem keywords + generate
2. Invoca com cada pergunta e α
3. Coleta os resultados (norma_id + score)
4. Consulta lookup → Citation
5. Compara com ground truth

### D4. Flag `--retrieval-only` na CLI existente

**Decisão**: Adicionar flag `--retrieval-only` ao `scripts/run_evaluation.py` que executa apenas retrieval (sem LLM), com alphas padrão {0.0, 0.2, 0.4, 0.6, 0.8, 1.0}. O `--full` pode ser modificado para chamar `--retrieval-only` antes da etapa com LLM.

**Alternativas**:
- (a) Script separado: aceitável mas fragmenta a CLI.
- (b) **Flag na CLI existente**: escolhido. Consistente, fácil de usar.

## Risks / Trade-offs

- **[~30% das normas sem cabeçalho parseável]** → O lookup para essas normas será vazio (sem Citation). Impacto: falsos negativos no recall. Mitigação: tentar fallback via ementa da Norma (mais frágil, mas cobre casos como `pag-*` que são notícias, não normas legislativas). Documentar a cobertura do lookup no relatório.
- **[Citações implícitas no ground truth]** → "art 11 e 12" após "Res 9/2024" não são contabilizadas como normas separadas. Impacto: recall subestimado. Mitigação: documentar como limitação metodológica. O retrieval-only mede recall de NORMA, não de artigo.
- **[Retrieval sem keywords pode degradar a qualidade]** → O step de keyword generation enriquece o retrieval com termos extraídos pelo LLM. Sem ele, o vector search é puramente baseado na embedding da pergunta. Impacto: a qualidade do retrieval pode ser diferente do pipeline completo. Mitigação: documentar que o retrieval-only é uma **aproximação inferior** do pipeline real. O experimento com LLM (162 runs) valida a diferença.

## Migration Plan

Puramente aditivo: não modifica o pipeline de retrieval existente nem afeta o harness existente. Rollback: remover os arquivos novos e reverter a edição em metrics.py.

## Open Questions

- **OQ1**: A cobertura do lookup será suficiente? (>70% das normas)? → Resolvido empiricamente: rodar `build_norma_lookup.py` e contar quantas normas têm Citation não-vazio.
- **OQ2**: O retrieval-only produz métricas próximas o suficiente das métricas com LLM para justificar o uso no paper? → Resolvido empiricamente: comparar F1 (retrieval) vs F1 (resposta com LLM) nos 3 modos canônicos.
