## Context

O Legia GraphRAG é um sistema GraphRAG (~284k nós, ~686k relações em Neo4j) para Q&A sobre legislação UNESP. O sistema tem **três modos de retrieval configuráveis pelos parâmetros α (peso vetorial) e β (peso de grafo), com β = 1 − α**:

| Modo             | α    | β    | Mecanismo predominante                   |
|------------------|------|------|------------------------------------------|
| Vetorial puro    | 1.0  | 0.0  | `db.index.vector.queryNodes` em chunks   |
| Híbrido (default)| 0.6  | 0.4  | Vetorial + patterns Cypher               |
| Grafo puro       | 0.0  | 1.0  | Apenas patterns Cypher (sem vetor)       |

Implementação: `src/legia_graphrag.py` expõe `query_hybrid_graphrag(pergunta, top_k, alpha, beta)` que despacha para `src/retrieval/pipeline.py` (LCEL) e `src/retrieval/agent.py` (LangGraph). Para esta avaliação, o **agente LangGraph fica fora do escopo principal** (latência ~30s e variância alta prejudicam a ablação limpa) — é reportado apenas como estudo de caso qualitativo.

**Stakeholders**:
- Prof. Didier A. Vega-Oliveros (UNIFESP/PPGCC) — especialista em network science, avaliará com foco em grafos.
- Turma de mestrado — público técnico geral.

**Restrições**:
- Prazo: 7 dias (24/jun → 1º/jul).
- Enunciado da disciplina exige rigor metodológico, resultados experimentais, reprodutibilidade. Rejeita explicitamente "LLM como fonte principal".
- ~60 perguntas anotadas em `Downloads/testes-rag.csv` (precisa ser incorporada ao repo).
- OpenRouter tem custo + latência variável; Ollama é local mas limita hosts.

**Estado atual**: não há testes de regressão sobre o retrieval; não há métricas; `docs/graph-schema.md` descreve nó `Document` que não existe; falta README; OpenSpec estava vazio.

## Goals / Non-Goals

**Goals**:
1. **Estudo empírico publicado**: responder, com dados, à pergunta "qual o impacto da estrutura de grafo no retrieval de legislação?"
2. **Análise topológica**: caracterizar o grafo como objeto de network science (distribuição de grau, comunidades, centralidade) — material de interesse direto do professor.
3. **Reprodutibilidade**: experimentos rodáveis a partir do repo com comandos simples, cache para evitar re-custo.
4. **Paper de 8 páginas + slides** derivados dos resultados, no formato exigido pelo enunciado.

**Non-Goals**:
- Otimizar/melhorar a qualidade do retrieval (não é engenharia, é medição).
- Refatorar migração, CLI ou desduplicar APIs (`legia_graphrag.py` vs `retrieval/`) — apenas registrar qual é a "oficial" para o paper.
- Comparar contra sistemas externos (Microsoft GraphRAG, LightRAG) — apenas citação na seção de relacionados.
- Estender a cobertura a notícias/site/wiki (categorias fora do escopo do grafo atual).

## Decisions

### D1. Framing do paper como estudo comparativo, não como "sistema que usa LLM"

**Decisão**: O paper é um estudo empírico sobre *o efeito da incorporação de estrutura de grafo em RAG jurídico*. A contribuição é **metodológica + empírica**, não um novo modelo.

**Alternativas**:
- (a) "Construímos um GraphRAG para UNESP" → rejeitado pelo enunciado ("LLM como fonte principal não será aceito").
- (b) "Estudo comparativo vector/hybrid/graph em domínio jurídico" → **escolhido**. Defensável cientificamente, alinhado ao enunciado, usa o sistema como instrumento de pesquisa.

**Por quê**: muda toda a estrutura narrativa. Resultados viram contribuição, não apêndice.

### D2. Variável independente: α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} com β = 1 − α

**Decisão**: 6 pontos de α, todos executados sobre as mesmas perguntas, mesmos prompts, mesmo LLM, mesmo top_k.

**Alternativas**:
- (a) Apenas 3 modos (vector / hybrid / graph) → insuficiente para curva; perde o "ponto ótimo".
- (b) Sweep contínuo com 20 pontos → custo computacional 3× maior, ganho marginal na visualização.
- (c) **6 pontos** → curva legível no slide + cobre extremos + intermediários.

**Por quê**: permite plotar F1-vs-α e identificar ponto de inflexão — visualização forte para slide.

### D3. Métrica primária: F1 de citações normalizadas

**Decisão**: Para cada pergunta, extrair normas citadas (pelo retrieval context e pela resposta do LLM) via parser regex, comparar com `Embasamento` (também parsed), calcular:
- **Recall**: normas do ground truth que aparecem nas citadas.
- **Precision**: normas citadas que estão no ground truth (com permissão de variações textuais: `Res 9/2024` ≡ `resolução 9/24` ≡ `Resolução Unesp 9/2024`).
- **F1**: harmônica das duas.

Métricas secundárias:
- Latência p50/p95 (segundos).
- Out-of-scope rate: % de perguntas onde o sistema deveria dizer "não sei" e disse (ou não).
- Coverage: % de perguntas com pelo menos 1 citação correta.

**Alternativas**:
- (a) BLEU/ROUGE contra `Resposta Certa` → inadequado (resposta certa é texto livre, varia).
- (b) LLM-as-judge → caro, subjetivo, difícil de reproduzir. Usar **apenas como métrica secundária opcional** se sobrar tempo.
- (c) **F1 de citações** → objetivo, barato, alinhado ao que `Embasamento` oferece.

**Por quê**: o ground truth (`Embasamento`) é uma lista de normas — é natural tratá-lo como set-matching.

### D4. Parser de citações flexível

**Decisão**: Regex hierárquico em duas fases:
1. Reconhecer **tipos**: `(Res|Resolução|Por|Portaria|Delib|Deliberação)\s+(\d+)/(\d{2,4})` e variantes (`res 9/2024`, `Res. 9/24`, `Portaria Unesp 50/2024`, etc).
2. Normalizar: ano para 4 dígitos (window 1990–2099), prefixo canonical (`Resolução`/`Portaria`/`Deliberação`).
3. Comparar por (tipo_canonical, numero, ano).

**Edge cases tratados**:
- Estatuto/Regimento (sem número/ano) → match por substring no título.
- Citações implícitas ("a Lei X", "artigo 5 da resolução") → não contabilizadas como recall (muito ruidosas).

### D5. Reprodutibilidade via cache determinístico

**Decisão**: Cada (pergunta, modo, α, β, top_k, llm_model, prompt_hash) vira uma chave de cache. Saída completa (resposta, contextos, normas citadas, latência, timestamps) persistida em `data/eval/results/<hash>.json`. Re-rodadas a partir do cache são gratuitas.

**Por quê**:
- OpenRouter tem latência/custo; reusar saídas é essencial.
- Permite análise iterativa (mudar parser de métrica não requer re-rodar LLM).
- Auditabilidade para o professor (arquivos disponíveis no repo).

### D6. Análise topológica com estratégia de fallback GDS → networkx

**Decisão** em duas camadas:
- **Camada 1 (preferencial)**: Neo4j GDS para PageRank, Betweenness, Louvain, WCC. Mais rápido, nativo.
- **Camada 2 (fallback)**: se GDS indisponível, exportar nós/arestas relevantes (Norma + relacionamentos normativos) via Cypher → `networkx.MultiDiGraph` → calcular as mesmas métricas em Python.

**Probe**: `scripts/utils/probe_gds.py` (criado) detecta GDS antes de escolher camada.

**Alternativas**:
- (a) Só GDS → se indisponível, perde-se 1+ dia.
- (b) Só networkx → desperdício se GDS existe (que é mais rápido e tem Louvain otimizado).
- (c) **Estratégia de fallback** → robustez no prazo apertado.

### D7. Escopo do dataset para avaliação

**Decisão**: Filtrar o CSV original para a categoria "Legislação" (~60 perguntas, rows 2–55 e 95–105) e "Estatuto/Regimento" (~10). As demais categorias (Notícias, Site, Wiki) ficam **fora do estudo quantitativo** e viram análise qualitativa de "out-of-domain" (caso de fail gracefully).

**Por quê**: o grafo cobre apenas normas. Comparar retrieval em domínios não cobertos seria injusto com o sistema. Documentar isso como limitação é **rigor científico**.

### D8. Estrutura do paper seguindo enunciado

**Decisão**: Seguir exatamente as seções exigidas pelo enunciado da disciplina (item por item), todas endereçadas:

| Seção do enunciado           | Onde entra no paper                                  |
|------------------------------|------------------------------------------------------|
| Introdução (motivação)       | §1 — domínio jurídico é naturalmente grafual         |
| Lacunas identificadas        | §1 — ausência de avaliação empírica em GraphRAG legal BR |
| Trabalhos relacionados       | §2 — RAG, GraphRAG (Microsoft), LightRAG, HippoRAG   |
| Estado da arte               | §2 — LLM+vector é default; estrutural é incipiente   |
| Metodologia                  | §3 — arquitetura, modos, métricas                    |
| Materiais e métodos (dataset)| §4 — grafo UNESP + 70 perguntas anotadas             |
| Resultados experimentais     | §5 — tabela ablação + curva α/F1 + análise topológica|
| Conclusões e impacto         | §6 — quando o grafo ajuda/hospitaliza                |
| Reprodutibilidade            | §7 + Apêndice — repo + cache + scripts               |

### D9. ADRs como subproduto do design

**Decisão**: As 5-7 decisões técnicas históricas do projeto (bge-m3, Neo4j, α/β default, separação enrich/semantic, agente LangGraph) serão capturadas em `docs/adrs/` no formato MADR (Markdown ADR). Isso valida o critério "rigor metodológico" do enunciado e vira material de Q&A.

### D10. Estrutura de pacotes novos

```
src/evaluation/
    __init__.py
    harness.py        # orquestra execução por pergunta/modo
    runner.py         # chama query_hybrid_graphrag + captura
    metrics.py        # parsers + recall/precision/F1
    cache.py          # hash determinístico + load/save JSON
    report.py         # gera tabelas e gráficos

src/graph_analysis/
    __init__.py
    topology.py       # densidade, componentes, distribuição grau
    centrality.py     # PageRank/Betweenness (GDS ou networkx)
    communities.py    # Louvain/Leiden
    export.py         # Cypher → networkx (fallback)

scripts/
    run_evaluation.py    # CLI: rodar experimento completo
    analyze_graph.py     # CLI: relatório topológico
```

## Risks / Trade-offs

- **[GDS indisponível]** → Mitigação: D6 (fallback networkx). Custo: +1 dia, +50% tempo de análise topológica.
- **[LLM variance confunde a ablação]** → Mitigação: 3 réplicas por (pergunta, α); reportar média ± desvio. Custo: 3× custo OpenRouter.
- **[Parser de citações perde casos]** → Mitigação: relatório manual de falsos negativos/positivos em amostra de 10%; documentar limite no paper.
- **[Custo OpenRouter alto]** → Mitigação: D5 (cache) + modelo barato (já configurado como default). Estimativa: 60 Q × 6 α × 3 reps × ~2k tokens × $0.000001 ≈ << R$10. Aceitável.
- **[Neo4j cai durante experimento]** → Mitigação: cache parcial + script idempotente (continua de onde parou).
- **[Paper de 8 páginas é pouco]** → Mitigação: detalhes técnicos e tabelas completas vão para Apêndice; texto principal fica enxuto. Trade-off: menos profundidade em relacionados.
- **[Ground truth informal]** (coluna `Embasamento` é texto livre, possivelmente incompleto) → Mitigação: D3 normalização + reportar limitação explicitamente. Trade-off: recall subestimado (false negatives de normas que deveriam estar no ground truth mas não estão).
- **[Framing científico não convence]** → Mitigação: alinhar antecipadamente a pergunta de pesquisa com a estrutura do enunciado (já feito em D1/D8); ensaiar resposta para "por que isso é ciência?".

## Migration Plan

Não há migração de dados nem mudanças em produção (sistema offline, banco legado). O plano é aditivo:

1. **Dia 1** (hoje): Probe GDS + scaffolding dos pacotes + dataset copiado.
2. **Dia 2**: Harness funcional em 3 perguntas × 3 modos (smoke test).
3. **Dia 3**: Run completo (1080 saídas) + análise topológica.
4. **Dia 4-5**: Paper.
5. **Dia 6**: Slides + README + ADRs.
6. **Dia 7**: Buffer + ensaio.

**Rollback**: como é puramente aditivo (não toca em código existente), pode-se descartar qualquer subparte sem impacto no sistema atual.

## Open Questions

- **O1**: GDS instalado? (Resolvido rodando `probe_gds.py` — pendente execução).
- **O2**: O `OPENSEARCH_*` ainda é necessário? Não entra nesta change, mas vale checar depois (não usado para retrieval).
- **O3**: Qual modelo LLM fixar no experimento? Default atual (`moonshotai/kimi-k2.6` no .env, segundo `main.py`) — confirmar com usuário; barato e capaz. Sugiro manter.
- **O4**: Como categorizar as ~60 perguntas (norm_ref, tema, conceito, artigo)? Categorização manual rápida na Dia 1 ou via `classify_query_node` do `agent.py`?
- **O5**: Idioma do paper — português (padrão SBPO/RBIE) ou inglês (JBCE)? Sugiro **português** pelos veículos SBC sugeridos.
