## Context

O grafo Neo4j contém 26.596 nós Norma, 345 nós Artigo (globais), e 185 arestas Norma-Norma (REVOGA/ALTERA/SUPERSEEDS). Dois bugs estruturais e uma omissão de instrumentação invalidam a avaliação atual:

1. **HAS_ARTIGO cartesiano**: `Artigo {numero}` é identidade global — "Artigo 5" é um nó compartilhado por todas as normas que mencionam "artigo 5". Fan-out médio = 197×, máximo = 8.000×. Toda traversal `Artigo ← HAS_ARTIGO → Chunk` é aleatória.
2. **MERGE fantasma**: `src/enrich/norms.py:62` faz `MERGE (n2:Norma {id_norma: pair.ref_id})` onde `ref_id` é extraído por regex como `"74/1983"`, mas `id_norma` real é o `_id` do OpenSearch (numérico ou `pag-NNNN`). 99,5% das arestas (184/185) apontam para 111 nós Norma fantasma.
3. **graph_metadata vazio**: `src/evaluation/runner.py:146` (`_extract_graph_metadata`) procura por strings literais ("Entidades detectadas:") no `context_raw`, que nunca são injetadas pelo pipeline. 100% dos 534 runs têm `queries_executed == 0` e `entity_scores == {}`.

A avaliação atual tem Curva 1 (F1-retrieval vs α, sem LLM, n=81) mas não Curva 2 (F1-answer vs α, com LLM). O prazo é ~24h (apresentação 1/jul).

## Goals / Non-Goals

**Goals:**
- Corrigir o bug cartesiano HAS_ARTIGO: Artigo passa a ter identidade composta `(id_norma, numero)`
- Documentar o bug MERGE fantasma como análise de integridade e filtrá-lo no retrieval
- Instrumentar `runner.py` para capturar `graph_metadata` real (tools, entidades, normas retornadas)
- Executar ablação end-to-end com LLM: 81 perguntas × 6 alphas (Curva 2)
- Produzir dados agregados para o paper: F1-vs-α dual, tabela de integridade, gap retrieval→answer

**Non-Goals:**
- Reconstruir relações REVOGA/ALTERA/SUPERSEEDS completas (exigiria re-popular 26k normas com numero/ano + re-extrair com LLM — inviável em 24h)
- Criar relações SIMILAR_TO (documentado como trabalho futuro)
- Re-enriquecer conceitos do corpus (dicionário fixo permanece)
- Modificar o pipeline de retrieval (cypher agent, hybrid.py) além da instrumentação

## Decisions

### D1: HAS_ARTIGO — identidade composta via MERGE com ambas as chaves

**Escolha**: Alterar o `MERGE` em `articles.py` para `MERGE (a:Artigo {id_norma: pair.id_norma, numero: pair.art_num})`. A query Cypher passa a receber `id_norma` de cada chunk (via `BELONGS_TO` implícito na query ou via property). O nó Artigo ganha duas propriedades: `id_norma` (string) e `numero` (string).

**Alternativas consideradas**:
- A: `MERGE (a:Artigo {numero: pair.art_num})` com constraint adicional `CONSTRAINT ON (a:Artigo) ASSERT (a.id_norma, a.numero) IS UNIQUE` — rejeitado porque exige rodar constraint DDL antes e é frágil se `id_norma` não estiver sempre presente.
- B: Eliminar nós Artigo e usar propriedade `artigo_numero` na aresta HAS_ARTIGO — rejeitado porque quebra queries Cypher existentes que fazem `MATCH (a:Artigo)`.
- C: Manter global e documentar como limitação — rejeitado porque invalida qualquer retrieval via Artigo.

**Rationale**: A correção é local (um MERGE) e não quebra queries existentes — elas já fazem `MATCH (a:Artigo {numero: $n})` e passarão a exigir também `id_norma`, mas isso é um refinement, não uma quebra. O custo de re-rodar a extração de artigos para todos os chunks é baixo (~30s com UNWIND batch).

### D2: MERGE fantasma — filtro no retrieval + análise documentada

**Escolha**: Não consertar a criação de relações Norma-Norma (exige repopular numero/ano em 26k normas). Em vez disso:
1. Adicionar validação em `norms.py` que loga `WARNING` quando `ref_id` não corresponde a nenhuma Norma real (em vez de criar MERGE cego).
2. Documentar os 111 nós fantasma e 184 arestas inválidas como seção "Análise de Integridade Referencial" no paper.
3. No retrieval, adicionar filtro Cypher `WHERE tgt.tipo IS NOT NULL` para ignorar nós Norma sem tipo/orgao/ementa (fantasmas).

**Alternativas consideradas**:
- A: Re-popular numero/ano e re-extrair — rejeitado por inviabilidade (24h).
- B: Deletar nós fantasma e arestas inválidas — viável como script rápido (~5 linhas Cypher), mas paper perde a evidência do bug. Aplicar como passo de limpeza após documentar.
- C: Construir lookup `id_norma → "Res 74/1983"` via parse de ementa — viável (~1h de script) mas não cabe no prazo.

**Rationale**: Documentar o bug como achado de integridade transforma limitação em contribuição. O filtro no retrieval garante que avaliações futuras não sejam contaminadas.

### D3: Instrumentação do runner — extensão do retorno do pipeline

**Escolha**: O `hybrid_retrieve` e `execute_cypher_queries_agent` passam a retornar um `dict` de metadados observáveis como parte do retorno existente. O `runner.py` substitui `_extract_graph_metadata` (string matching) por `captured.graph_metadata` (dict). Formato:

```python
graph_metadata = {
    "entities_detected": ["Resolução Unesp 9/2024", "Art. 12"],
    "tools_executed": ["norms_por_tema", "artigo_by_numero"],
    "norms_returned": 15,
    "chunks_returned": 5,
    "subgraph_density": 0.0003,  # arestas / (nós²) no subgrafo tocado
    "queries_executed": 3,
    "cypher_errors": 0,
}
```

**Alternativas consideradas**:
- A: Logging via `logger.info` e parsing de log — rejeitado por frágil.
- B: Monkey-patching do agente no runner — rejeitado por acoplamento.
- C: Wrapper class sobre o pipeline — overkill para a urgência.

**Rationale**: O dict é o formato que o harness já serializa (`output.graph_metadata`). A mudança é mínima: o pipeline já tem acesso a essas métricas, só não as expunha.

### D4: Estratégia de re-run — 81 × 6 com LLM, cache agressivo

**Escolha**: Re-rodar `query_hybrid_graphrag` com 6 valores de α sobre as 81 perguntas in-scope. Usar o `EvaluationHarness` existente com `modes` apropriados e `force=False` (cache hit para runs já existentes). Rodar em `ThreadPoolExecutor(max_workers=1)` para respeitar o rate limiter do OpenRouter.

Configurações:
```
  α=1.0, β=0.0  →  "vector_llm"    (vetorial puro com LLM, equivalente a retrieval_only α=1.0 + geração)
  α=0.8, β=0.2
  α=0.6, β=0.4  →  "hybrid_llm"
  α=0.4, β=0.6
  α=0.2, β=0.8
  α=0.0, β=1.0  →  "graph_llm"     (grafo puro com LLM, equivalente a retrieval_only α=0.0 + geração)
```

**Alternativas consideradas**:
- A: Usar `scripts/run_retrieval_eval.py` existente — rejeitado porque não gera resposta do LLM (não mede end-to-end).
- B: Rodar só os 3 pontos (0.0, 0.6, 1.0) — rejeitado porque perde a granularidade da curva.
- C: Paralelizar com `max_workers=3` — rejeitado porque o rate limiter é single-thread e o OpenRouter tem limite de RPM.

**Rationale**: 486 runs a ~30s/run (p50) ≈ 4h. Com outliers do modo graph (p95=600s, ~5 runs esperados), teto de ~6h. Cabe nas 24h. O harness existente já gerencia cache, retry e salvamento — zero código novo de infra.

## Risks / Trade-offs

- **[R1] Re-run pode exceder 8h** se o cypher_agent tiver timeouts em muitas perguntas (modo graph puro, α=0.0). → Mitigação: rodar α=0.0 por último, com timeout de 120s por chamada Cypher. Se estourar prazo, reportar os 5 alphas já completos.
- **[R2] Mudança de identidade do Artigo quebra queries Cypher existentes** que fazem `MATCH (a:Artigo {numero: "5"})` sem `id_norma`. → Mitigação: grepar todas as queries Cypher e adicionar `id_norma` onde necessário. Se houver queries sem `id_norma` disponível, usar `OPTIONAL MATCH` com ambas as chaves.
- **[R3] HAS_ARTIGO re-run pode criar duplicatas** se o MERGE antigo (global) e novo (composto) coexistirem. → Mitigação: dropar todos os nós Artigo e arestas HAS_ARTIGO antes de re-rodar (`MATCH (a:Artigo) DETACH DELETE a`), em transação explícita.
- **[R4] Filtro de fantasma no retrieval pode excluir normas reais** se alguma Norma real tiver `tipo IS NULL`. → Mitigação: sanity check pré-filtro (`MATCH (n:Norma) WHERE n.tipo IS NULL AND n.orgao IS NULL RETURN count(n)`) para confirmar que são só fantasmas.
- **[R5] graph_metadata pode inflar tamanho dos JSONs de resultado** se incluir listas grandes de normas retornadas. → Mitigação: truncar listas a 50 itens, manter só contagens para listas grandes.

## Open Questions

1. O `id_norma` de cada chunk está disponível na query `_fetch_chunk_batch` em `articles.py`? Verificar se precisa de JOIN com `BELONGS_TO` ou se a property já existe no Chunk.
2. As queries Cypher no retrieval (cypher_agent/queries.py, retrieval/cypher.py) fazem `MATCH (a:Artigo {numero: ...})`? Se sim, precisam ser atualizadas para incluir `id_norma` ou usar nova chave composta.
3. O `EvaluationHarness.run()` aceita lista arbitrária de `(mode, alpha, beta)` ou precisa de adaptação para 6 pontos? Verificar se o harness atual suporta `modes=[("llm_0.0", 0.0, 1.0), ...]`.
