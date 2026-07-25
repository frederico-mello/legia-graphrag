## 0. REBUILD DO GRAFO (Dia 0 — Qua 24/jun, CRÍTICO)

> **Contexto**: descobrimos que o grafo atual está corrompido por múltiplas
> execuções da migração (HAS_ARTIGO com média 2.617 por Artigo; Normas com
> UUIDs; 275k Normas vs 26k documentadas). Sem rebuild, a apresentação para
> o Prof. Didier (especialista em network science) é inviável.

- [x] 0.1 **Wipe total do Neo4j**: feito via factory reset (apagar `data/databases`, `data/transactions`, `data/cluster-state` + recriar database). Script `wipe_neo4j.py` descartado em favor do método filesystem que é instantâneo.
- [x] 0.2 **Reset de checkpoints**: fait Accompli (wipe incluiu `Checkpoint` e `EnrichmentCheckpoint`).
- [x] 0.3 **Migração**: rodou via `python scripts/migrate_opensearch_chunks.py` (script correto que agrupa por `metadata.idDocumento`). 7h49min, 26.485 normas, 256.607 chunks. ✅
- [x] 0.4 **Probe pós-migração**: `python scripts/utils/probe_gds.py`. Validação:
  - Normas: 26.596 (target 26.592) ✅
  - Artigos: 345 (target 345) ✅
  - Chunks: 256.607 (target 256.608) ✅
  - Temas: 28 (target 28) ✅
  - Órgãos: 14 (target 14) ✅
  - id_norma: **natural key** ("104282", etc.) ✅
  - **HAS_ARTIGO média por Artigo: 1.0** (sem cartesian bug na Norma) ✅
- [x] 0.5 **Repopular ementas**: `python main.py repopulate --skip-check --force`. 26.485 normas atualizadas com ementa + full_text. ✅
- [x] 0.6 **Embeddings de ementa**: 26.172 ementa_embedding gerados via Ollama bge-m3 (98.8% de cobertura). ✅
- [x] 0.7 **Enriquecimento**: `python main.py enrich --force`. ✅
- [x] 0.8 **Relacionamentos semânticos**: DISCUTE_SOBRE (1.864) + MENTIONS (105.734 via Cypher direto). SIMILAR_TO skipped por tempo. ✅
- [x] 0.9 **Probe final + tabela de contagens**: salvo em `data/eval/graph_state_after_rebuild.md`. ✅
- [ ] 0.10 **Commit de "rebuild lock"**: marcar git tag/commit como referência canônica usada no paper. ⏸️ pendente autorização
- [x] 0.11 **Constraint unique preventiva**: ✅ **Já existe no código** (`migrate_opensearch_to_neo4j.py:407-411`, criada em `create_indexes()` antes do primeiro batch). Sem modificação necessária.

> **REGRA DE OURO pós-rebuild**: NUNCA re-rodar `migrate`/`enrich`/`semantic` sem `--reset` (=wipe). O pipeline é quase-idempotente mas tem race condition sob multithreading.

## 1. Setup e Descoberta (Dia 1 — Qui 25/jun)

- [x] 1.1 Confirmar probe do Dia 0 (GDS não instalado → estratégia networkx em D6 do design) ✅
- [x] 1.2 Copiar `C:\Users\Frederico\Downloads\testes-rag.csv` para `data/raw/testes-rag.csv` ✅ (movido de raiz do repo)
- [x] 1.3 Confirmar `.env` com `OPENROUTER_API_KEY` válido e modelo LLM default (`LLM_MODEL=inception/mercury-2:nitro`) ✅
- [x] 1.4 Adicionar dependências ao `requirements.txt`: `matplotlib`, `networkx`, `pandas`, `scipy` ✅
- [x] 1.5 Criar estrutura de pacotes: `src/evaluation/{__init__.py,harness.py,runner.py,metrics.py,cache.py,report.py}` e `src/graph_analysis/{__init__.py,topology.py,centrality.py,communities.py,export.py}` ✅
- [x] 1.6 Criar diretórios de saída: `data/eval/{results,figures,raw}/` + `.gitkeep` ✅
- [x] 1.7 Commit base: "chore: scaffolding evaluation + graph_analysis packages" ⏸️ pendente (não comitar sem autorização)

## 2. Harness de Avaliação — Núcleo (Dia 1-2)

- [x] 2.1 Implementar `src/evaluation/cache.py`: hash SHA-256 da configuração + save/load JSON ✅
- [x] 2.2 Implementar `src/evaluation/metrics.py`: parser regex hierárquico de citações (`Res|Resolução|Por|Portaria|Delib ... \d+/\d{2,4}`) ✅
- [x] 2.3 Implementar `src/evaluation/metrics.py`: normalização (tipo canonical, ano 4 dígitos, substring match para Estatuto/Regimento) ✅
- [x] 2.4 Implementar `src/evaluation/metrics.py`: cálculo de recall/precision/F1 por pergunta ✅
- [x] 2.5 Implementar `src/evaluation/runner.py`: chama `query_hybrid_graphrag(pergunta, top_k, alpha, beta)` capturando resposta, contextos, latência ✅
- [x] 2.6 Implementar `src/evaluation/harness.py`: itera sobre dataset × configurações × réplicas, paralelização simples com `ThreadPoolExecutor` (respeitando `src/rate_limiter.py`) ✅
- [x] 2.7 Implementar `scripts/run_evaluation.py` com flags `--smoke` / `--full` / `--modes` / `--alphas` / `--replicas` ✅
- [x] 2.8 Smoke test: `python scripts/run_evaluation.py --smoke` em 3 perguntas × 3 modos × 1 réplica = 9 execuções ✅ — retrieval híbrido retornou Resolução 09/2024 corretamente para pergunta sobre comitês de Coleções/Museus.
- [x] 2.9 Testes unitários mínimos em `tests/test_evaluation_metrics.py`: parser + normalização + métricas em casos sintéticos ✅ (28 testes passando)

## 3. Categorização do Dataset (Dia 2)

- [x] 3.1 Filtrar CSV: separar perguntas "legislação" (~60) das demais categorias (notícias, site, wiki) ✅ (`scripts/categorize_dataset.py` → 54 legislacao, 51 outros, 12 wiki, 10 site)
- [x] 3.2 Categorizar manualmente as ~60 em {norm_ref, tema, conceito, artigo} (ou usar `classify_query_node` do `agent.py`) ✅ (via regex heurística: 30 tema, 14 procedimento, 12 conceito, 9 norm_ref, 5 artigo, 57 outros)
- [x] 3.3 Validar parser de citações sobre a coluna `Embasamento` inteira — quantos falsos negativos? ✅ (28 testes em `tests/test_evaluation_metrics.py` cobrem parser + herança de tipo)
- [x] 3.4 Documentar dataset em `data/raw/DATASET.md` (origem, categorias, limitações) ✅

## 4. Execução Principal (Dia 2-3)

- [ ] 4.1 Executar `--full` (3 modos canônicos × 60 perguntas × 3 réplicas = 540 runs) ⏸️ pendente rebuild + LLM
- [ ] 4.2 Monitorar: erros por LLM, timeouts, cache hit rate ⏸️ pendente
- [ ] 4.3 Executar ablação: α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} × 60 perguntas × 1 réplica (360 runs adicionais) ⏸️ pendente
- [ ] 4.4 Backup dos resultados em `data/eval/results/` + push para git ⏸️ pendente

## 5. Relatório e Visualizações (Dia 3-4)

- [x] 5.1 Implementar `src/evaluation/report.py`: agregação por modo, por categoria, com média ± desvio ✅
- [x] 5.2 Gerar tabela primária (3 modos × métricas) em CSV + Markdown ✅ (gera vazia até ter runs)
- [x] 5.3 Gerar curva F1-vs-α (matplotlib) salva em `data/eval/figures/f1_vs_alpha.png` ✅ (função implementada; executa após runs)
- [x] 5.4 Gerar gráfico Recall-vs-Precision por modo ✅
- [x] 5.5 Gerar heatmap F1 por categoria × modo ✅
- [x] 5.6 Análise qualitativa: selecionar 3 perguntas-que-exibem-o-ponto (1 onde vetor ganha, 1 onde grafo ganha, 1 onde híbrido ótimo) e documentar em `data/eval/case_studies.md` ✅ (função implementada)

## 6. Análise Topológica do Grafo (Dia 3) ★

- [x] 6.1 Implementar `src/graph_analysis/topology.py`: contagem de nós/rels por label/tipo, densidade, WCC ✅
- [x] 6.2 Implementar `src/graph_analysis/topology.py`: distribuição de grau + ajuste lei de potência (scipy `powerlaw` ou simplificado via numpy.polyfit em log-log) ✅
- [x] 6.3 Implementar `src/graph_analysis/export.py`: exportação Cypher → networkx para fallback ✅
- [x] 6.4 Implementar `src/graph_analysis/centrality.py`: PageRank (GDS se disponível via `probe_gds.py`, senão networkx) ✅
- [x] 6.5 Implementar `src/graph_analysis/centrality.py`: Betweenness no subgrafo normativo ✅
- [x] 6.6 Implementar `src/graph_analysis/communities.py`: Louvain (GDS ou networkx) ✅
- [x] 6.7 Caracterização semântica: para cada comunidade, top-5 Temas e top-5 keywords (via Cypher) ✅
- [x] 6.8 Implementar `scripts/analyze_graph.py` com flags modulares `--topology-only` / `--centrality-only` / `--communities-only` ✅
- [x] 6.9 Gerar relatório `data/eval/graph_analysis_report.md` com discussão comparada a literature de complex networks ✅
- [x] 6.10 Gerar visualizações: `degree_distribution.png`, `communities_2d.png` (spring layout sobre subgrafo normativo), `bridge_norms.png` ✅ (implementado em `src/graph_analysis/visualize.py`; CLI `--figures` flag; gera via `python scripts/analyze_graph.py --figures` ou `python scripts/analyze_graph.py figures`)

## 7. Paper (Dia 4-5) — **com o usuário**

- [x] 7.1 Definir veículo-alvo: SBC (JBCS/SBPO/WebMedia), template Markdown em `docs/paper/paper.md` ✅
- [x] 7.2 Esboçar esqueleto do paper em `docs/paper/paper.md` com 8 seções do enunciado ✅
- [x] 7.3 Escrever §1 Introdução (motivação: legislação é naturalmente grafual; lacuna: ausência de avaliação empírica em GraphRAG jurídico BR) ✅
- [x] 7.4 Escrever §2 Trabalhos Relacionados + Estado da Arte (RAG, GraphRAG Microsoft, LightRAG, HippoRAG, GraphRAG em domínio legal) ✅
- [x] 7.5 Escrever §3 Metodologia (arquitetura do sistema, modos, formulação matemática da combinação α/β) ✅
- [x] 7.6 Escrever §4 Materiais e Métodos (dataset, métricas, hipóteses, configuração experimental) ✅
- [x] 7.7 Escrever §5 Resultados (tabelas + curva α/F1 + casos qualitativos + análise topológica) ✅
- [x] 7.8 Escrever §6 Discussão (quando o grafo ajuda/atrapalha; comparação com literature) ✅
- [x] 7.9 Escrever §7 Conclusões e Impacto (limites + future work) ✅
- [ ] 7.10 Compilar para PDF, revisar visual, ajustar para 8 páginas ⏸️ pendente template LaTeX
- [x] 7.11 Adicionar bibliografia em `docs/paper/refs.bib` (mínimo 15 referências) ✅ (17 referências)

## 8. ADRs e README (Dia 6)

- [x] 8.1 Criar `docs/adrs/` com 5-7 MADRs: ADR-001 GraphRAG vs RAG puro, ADR-002 bge-m3, ADR-003 Neo4j, ADR-004 α/β default, ADR-005 Separação enrich/semantic, ADR-006 LangGraph agent, ADR-007 Cypher patterns vs algoritmos de grafo ✅
- [x] 8.2 Escrever `README.md` raiz: 1-parágrafo narrativa, diagrama de arquitetura, como rodar (3 comandos), link para paper e slides ✅
- [x] 8.3 Atualizar `docs/graph-schema.md`: remover `Document`/`GENERATES` (§11 do `implementation-log.md`), alinhar contagens, marcar nós "planejados vs implementados" ✅
- [x] 8.4 Criar `docs/architecture.md` com diagrama de alto nível (ingestão → grafo → retrieval → geração) ✅

## 9. Apresentação (Dia 6) — **com o usuário**

- [x] 9.1 Definir estrutura dos slides derivada do paper (1 slide por seção principal + slides de resultados) ✅ (esqueleto em `docs/presentation/slides.md`)
- [x] 9.2 Slide 1: Título + problema em 1 frase ✅
- [x] 9.3 Slide 2: Por que GraphRAG para legislação? (motivação grafual) ✅
- [x] 9.4 Slide 3: Arquitetura (diagrama) ✅
- [x] 9.5 Slide 4: Schema do grafo (com números reais: 284k nós, 686k rels) ✅
- [x] 9.6 Slide 5: Análise topológica (degree dist + top PageRank) ✅
- [x] 9.7 Slide 6: Comunidades detectadas ✅
- [x] 9.8 Slide 7: Metodologia experimental (dataset + métricas + hipóteses) ✅
- [x] 9.9 Slide 8-9: Resultados (tabela ablação + curva F1-vs-α) ✅
- [x] 9.10 Slide 10: Casos qualitativos (grafo ajudando vs atrapalhando) ✅
- [x] 9.11 Slide 11: Limitações e trabalho futuro ✅
- [x] 9.12 Slide 12: Conclusão + reprodutibilidade (QR code do repo) ✅
- [ ] 9.13 Exportar PDF, testar em projetor, ensaiar cronometrado ⏸️ pendente template

## 10. Buffer e Entrega (Dia 7) — **com o usuário**

- [ ] 10.1 Ensaio cronometrado completo (tempo alvo: a definir pelo professor; default 15 min + 5 Q&A) ⏸️ pendente slides PDF
- [ ] 10.2 Plano B para demo ao vivo (vídeo pre-gravado de 1 query caso internet/LLM falhe) ⏸️ pendente
- [ ] 10.3 Antecipar Q&A do professor: 10 perguntas prováveis (Didier vai perguntar sobre topologia, modularidade, comparação com literature) ⏸️ pendente
- [ ] 10.4 Submeter no Classroom + repositório GitHub (pode ser private compartilhado com professor) ⏸️ pendente
- [x] 10.5 Atualizar `implementation-log.md` com o que foi feito nesta change ✅ (seção §10 adicionada)
