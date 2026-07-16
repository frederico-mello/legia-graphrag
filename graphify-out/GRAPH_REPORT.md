# Graph Report - legia-graphrag  (2026-07-16)

## Corpus Check
- 730 files · ~1,022,692 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2788 nodes · 4182 edges · 182 communities (171 shown, 11 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 133 edges (avg confidence: 0.59)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5f1dafca`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Semantic Relationships CLI
- Retrieval Chunk Extraction
- Retrieval Agent Core
- Cypher Agent Prompts
- OllamaEmbedder Implementation
- OpenSearch Chunks Migration
- Enrichment Pipeline CLI
- News Ingest & Constraints
- Conceito Extraction
- Repopulate Normas Pipeline
- Main CLI Entry
- Migration Neo4j Writer
- Retrieval Entity Extraction
- Graph Retrieval & Semantic Terms
- Theme & Acronym Entities
- Year Token Extraction
- Query Command & Driver
- Hybrid Reranking Tests
- TF-IDF Keyword Enrichment
- legia_graphrag Core Module
- Keyword Generator LLM
- Gradio History Conversion Tests
- Hybrid Search Config
- Retrieval Pipeline Steps
- Ementa Embeddings Script
- Norma-Norma Relationships
- Chunk/Tema Embeddings Generation
- Migration Pipeline Run
- Graph Diagnostic Scripts
- Repopulate Error Handling
- ZeroEntropy Reranker Client
- Gradio UI Launcher
- Migration Pipeline Class
- Repopulate Pipeline Methods
- LLM Config Module
- OpenSearch Client
- Pipeline Context Builders
- Hybrid Score Boost
- Chunk Merge Logic
- Prompts Module Core
- Retrieval Agent Tests
- Hybrid Retrieval Steps
- LLM Factory
- Embedder Config Tests
- Semantic Relationships Script
- UI Source Normalization Tests
- Embedding Cache
- Article Extraction
- Effective Weight Computation
- Gradio History Format Tests
- Adaptive Batch Sizing
- Repopulate Check Result
- Ementa Extraction Logic
- Embeddings Factory
- OpenSpec Command Workflows
- Tema Migration Helpers
- Embeddings CLI Command
- Query Sanitization
- Graph Schema Docs
- Sliding Window Rate Limiter
- Codacy CLI Installer
- Path Injection Fix Change
- Pipeline Checkpoint State
- Min-Max Score Normalization
- Migration Embedder Wrapper
- Test Fake Embedder
- Hybrid Retrieval Docs
- Embeddings Config
- Migrate OpenSearch Package
- Codacy Quality Config
- Repopulate Embedder Wrapper
- Keyword LLM Factory
- Search Sources Enum
- Migration Stats
- Relation Weights Tests
- Graphify Plugin
- Project Agent Instructions
- Embedder Model Docs
- Artigo Node Docs
- Chunk Node Docs
- Conceito Node Docs
- Orgao Node Docs
- Tema Node Docs
- TF-IDF OOM Fix Log
- LangChain Dependencies
- LangGraph Dependency
- Requirement: Parser de citações formato longo
- Requirement: Parser de citações formato longo
- Requirements
- Legia GraphRAG — Quickstart
- ADDED Requirements
- ADDED Requirements
- Decisions
- 5. Migração de Dados OpenSearch → Neo4j
- Estrutura (8 seções do enunciado)
- Decisions
- aggregate_paper_metrics.py
- Decisions
- Decisions
- run_retrieval_eval.py
- extract_chunks_from_graph
- 4.4 Índices Necessários
- What Changes
- tasks.md
- metrics.py
- parse_ground_truth
- TestLLMFactoryProviders
- 10. Deployment e Manutenção
- design.md
- design.md
- Requirement: Safe path resolution confines file access to working directory
- annotate_csv
- Validação da Avaliação Retrieval-Only
- Guia de Implementação - Sistema GraphRAG Legia
- §5.X Integridade Referencial do Grafo (NOVA SEÇÃO)
- design.md
- Requirement: End-to-end ablation with LLM (Curva 2)
- Requirement: Safe path resolution confines file access to working directory
- Legia GraphRAG
- mentions.py
- Estado do Grafo Neo4j — Pós-Rebuild (graphrag-paper-evaluation)
- Estado do Grafo Neo4j — Pré-Aplicação (graphrag-paper-evaluation)
- Decisions
- 3. Evaluation Results Summary
- probe_gds.py
- tasks.md
- 1. ADR Decisions Summary
- 4. Environment Configuration
- Node Types
- wipe_neo4j.py
- discute.py
- Relatório de Análise Topológica do Grafo
- Relatório de Integridade Referencial do Grafo
- Dataset de Avaliação — `testes-rag.csv`
- 6. Enriquecimento do Grafo
- 8. Sistema de Recuperação Híbrida
- proposal.md
- proposal.md
- proposal.md
- tasks.md
- proposal.md
- Requirement: Graph referential integrity analysis
- tasks.md
- proposal.md
- proposal.md
- proposal.md
- README.md
- 3. Configuração do Ambiente
- 9. Testes e Validação
- tasks.md
- tasks.md
- tasks.md
- Casos Qualitativos
- ADR-002: Modelo de Embedding BAAI/bge-m3
- ADR-003: Neo4j como Banco de Grafo
- ADR-004: Pesos Híbridos α/β (default α=0.6, β=0.4)
- ADR-005: Separação `enrich` vs `semantic` como Fases Distintas
- ADR-006: Agente LangGraph como Camada Opcional
- ADR-007: Cypher Patterns vs Algoritmos de Grafo (PageRank, Louvain)
- 7. Criação de Relacionamentos Semânticos
- Apêndice A: Comandos Rápidos de Referência
- Métricas para o Paper
- Legia GraphRAG — Comprehensive Documentation Summary
- 5. Key Insights and Recommendations
- Core Services
- Relationship Types
- Como rodar
- analyze_integrity.py
- launch_e2e_ablation.py
- 1. Introdução e Visão Geral
- Paper Output Bundle (consolidated)
- Tabela Primária — Métricas por Modo de Retrieval
- Tabela Primária — Métricas por Modo de Retrieval
- build_paper_bundle.py
- generate_graph_report.py
- results_e2e.md
- __init__.py

## God Nodes (most connected - your core abstractions)
1. `OllamaEmbedder` - 60 edges
2. `CheckpointManager` - 42 edges
3. `parse_citations()` - 31 edges
4. `get_neo4j_driver()` - 28 edges
5. `Neo4jWriter` - 27 edges
6. `MigrationPipeline` - 26 edges
7. `extract_entities()` - 26 edges
8. `RepopulatePipeline` - 25 edges
9. `rerank_hybrid()` - 25 edges
10. `SearchSource` - 25 edges

## Surprising Connections (you probably didn't know these)
- `OllamaEmbedderWrapper` --uses--> `OllamaEmbedder`  [INFERRED]
  scripts/generate_ementa_embeddings.py → src/embedder.py
- `ThroughputTracker` --uses--> `OllamaEmbedder`  [INFERRED]
  scripts/generate_ementa_embeddings.py → src/embedder.py
- `MigrationStats` --uses--> `CheckpointManager`  [INFERRED]
  scripts/migrate_opensearch_to_neo4j.py → src/checkpoint.py
- `MigrationStats` --uses--> `OllamaEmbedder`  [INFERRED]
  scripts/migrate_opensearch_to_neo4j.py → src/embedder.py
- `MigrationStats` --uses--> `OpenSearchClient`  [INFERRED]
  scripts/migrate_opensearch_to_neo4j.py → src/migrate_opensearch/opensearch_client.py

## Import Cycles
- 1-file cycle: `src/migrate_opensearch/__init__.py -> src/migrate_opensearch/__init__.py`

## Hyperedges (group relationships)
- **OpenSpec Change Lifecycle** — opencode_commands_opsx_propose, opencode_commands_opsx_apply, opencode_commands_opsx_sync, opencode_commands_opsx_archive [EXTRACTED 1.00]
- **Codacy Python Toolchain** — codacy_tools_configs_languages_config, concept_codacy [INFERRED 0.95]
- **GraphRAG Core Data Model** — docs_graph_schema_norma, docs_graph_schema_artigo, docs_graph_schema_chunk, docs_graph_schema_tema, docs_graph_schema_conceito, docs_graph_schema_orgao [EXTRACTED 1.00]
- **OpenSearch -> Neo4j Migration Pipeline** — docs_graph_schema_opensearch_leg20, docs_implementation_guide_opensearchclient, docs_implementation_guide_neo4jwriter, docs_implementation_guide_migrationpipeline, docs_implementation_guide_migrationstats [EXTRACTED 1.00]
- **fix-path-injection-ingest-news Change Bundle** — openspec_changes_archive_fix_path_injection_ingest_news_proposal_safe_path_resolution, openspec_changes_archive_fix_path_injection_ingest_news_design_resolve_safe_path, openspec_changes_archive_fix_path_injection_ingest_news_specs_safe_path_resolution_spec_resolve_safe_path, openspec_changes_archive_fix_path_injection_ingest_news_tasks, openspec_specs_safe_path_resolution_spec_resolve_safe_path [EXTRACTED 1.00]

## Communities (182 total, 11 thin omitted)

### Community 0 - "Semantic Relationships CLI"
Cohesion: 0.13
Nodes (21): _batch_insert_similar_to(), _collect_neighbors_for_chunk(), cosine_similarity(), create_similar_to_relationships(), _fetch_chunk_batch(), _flush_pairs_to_neo4j(), _get_initial_state(), _load_last_chunk_id() (+13 more)

### Community 1 - "Retrieval Chunk Extraction"
Cohesion: 0.07
Nodes (45): Constantes de configuracao do retrieval hibrido., execute_cypher(), execute_cypher_queries(), Any, Execucao de queries Cypher baseadas em entidades extraidas., Executa uma query Cypher generica e retorna resultados como lista de dicts., Executa queries Cypher baseadas em entidades extraidas.      Args:         dr, identify_entity_type() (+37 more)

### Community 2 - "Retrieval Agent Core"
Cohesion: 0.08
Nodes (42): format_answer_prompt(), Helper para formatar prompt de resposta.      Args:         context: Contexto, classify_query_node(), _combine_and_rerank(), create_retrieval_agent(), decompose_query_node(), _do_vector_retrieval(), evaluate_sufficiency_node() (+34 more)

### Community 3 - "Cypher Agent Prompts"
Cohesion: 0.07
Nodes (43): ChatOpenAI, build_cypher_agent_prompt(), format_tool_descriptions(), get_system_prompt_with_tools(), PromptValue, Legia GraphRAG - Cypher Agent Prompts  Prompts centralizados para o agente Cyp, Retorna o system prompt com as descrições das tools formatadas.      Args:, Constrói o prompt completo para o agente Cypher.      Args:         tool_desc (+35 more)

### Community 4 - "OllamaEmbedder Implementation"
Cohesion: 0.08
Nodes (18): _EmbedderBase, OllamaEmbedderWrapper, Wrapper para OllamaEmbedder com suporte a batch., OllamaEmbedder, Embedder com verificação única de startup e lock de provider.      Estratégia, Retorna o último provedor utilizado: 'ollama' ou 'openrouter'., Retorna as dimensões do embedding., Retorna estatísticas do cache global de embeddings. (+10 more)

### Community 5 - "OpenSearch Chunks Migration"
Cohesion: 0.08
Nodes (23): main(), MigrationPipeline, MigrationStats, Neo4jWriter, OpenSearchClient, Any, Writer para inserção de dados no Neo4j., Cria índices e constraints no Neo4j. (+15 more)

### Community 6 - "Enrichment Pipeline CLI"
Cohesion: 0.09
Nodes (32): _execute_pipeline_steps(), _execute_step(), get_checkpoint_status(), init_checkpoint(), is_step_done(), main(), mark_pipeline_completed(), mark_step_done() (+24 more)

### Community 7 - "News Ingest & Constraints"
Cohesion: 0.09
Nodes (31): main(), Pacote enrich - Enriquecimento do grafo Neo4J com labels semanticos e embeddings, count_external_chunks(), _count_nodes_without_embedding(), _ensure_vector_index(), _fetch_unembedded_nodes(), _generate_embeddings_for_label(), ingest_external_chunks() (+23 more)

### Community 8 - "Conceito Extraction"
Cohesion: 0.09
Nodes (22): ConceitoExtractor, ConceitoInfo, ConceitosStats, ConceitoWriter, EmbeddingGenerator, main(), process_conceitos(), _process_single_norma() (+14 more)

### Community 9 - "Repopulate Normas Pipeline"
Cohesion: 0.07
Nodes (17): CheckpointManager, Módulo de checkpoint para pipelines de longa duração.  Permite retomar da etap, Marca o pipeline inteiro como concluído., Retorna o status atual do checkpoint., Exibe o status atual do checkpoint., Salva os sort values do último documento processado., Carrega os sort values para retomada. Retorna None se não houver., Verifica se o pipeline inteiro foi concluído. (+9 more)

### Community 10 - "Main CLI Entry"
Cohesion: 0.09
Nodes (33): build_parser(), _check_neo4j_connection(), cmd_clear(), cmd_enrich(), cmd_migrate(), cmd_repopulate(), _cmd_repopulate_verify(), cmd_semantic() (+25 more)

### Community 11 - "Migration Neo4j Writer"
Cohesion: 0.09
Nodes (16): Match, Neo4jWriter, Writer para inserção de dados no Neo4j, Constrói lista de dicts de artigos para UNWIND., Constrói lista de dicts de chunks para UNWIND., Constrói lista de dicts de temas para UNWIND., Extrai sigla a partir do nome do órgão., Atualiza estatísticas com contagens do batch (thread-safe). (+8 more)

### Community 12 - "Retrieval Entity Extraction"
Cohesion: 0.15
Nodes (15): Constantes compartilhadas do projeto Legia GraphRAG Valores oficiais definidos, Valida que um label Neo4j esta na whitelist de labels permitidas.      Usar an, Valida que uma propriedade Neo4j esta na whitelist.      Usar antes de interpo, validate_neo4j_label(), validate_neo4j_property(), create_vector_indexes(), Criacao de constraints e indices no Neo4J., Cria indices vetoriais no Neo4J para busca semantica.      Cria indices para: (+7 more)

### Community 13 - "Graph Retrieval & Semantic Terms"
Cohesion: 0.07
Nodes (26): extract_semantic_terms(), _is_year_token(), Extrai termos semânticos de uma consulta para busca por fallback.      Quando, Retorna True se o token for um ano de 4 digitos (1900-2099).      Usado por ex, normalize_min_max(), Normaliza scores usando Min-Max scaling para [0, 1].      Usa min_ref e max_re, Testes para o Hybrid GraphRAG Testa as funcoes do pacote retrieval/ isoladament, Testes para preservacao de anos em extract_semantic_terms (Fix 1). (+18 more)

### Community 14 - "Theme & Acronym Entities"
Cohesion: 0.05
Nodes (45): combine_semantic_results(), _deduplicate_entities(), _ensure_chunk_fulltext_index(), _extract_acronym_entities(), _extract_article_entities(), extract_entities(), _extract_norm_entities(), _extract_theme_entities() (+37 more)

### Community 15 - "Year Token Extraction"
Cohesion: 0.09
Nodes (17): _extract_year_tokens(), Extrai anos de 4 dígitos (1900-2099) de uma query.      Detecta referencias te, Testes para _extract_year_tokens e _is_year_token (Fix 1)., Extrai um único ano da query., Extrai múltiplos anos na ordem de aparição., Retorna lista vazia quando não há ano., Números com menos de 4 dígitos são ignorados., Números com mais de 4 dígitos são ignorados. (+9 more)

### Community 16 - "Query Command & Driver"
Cohesion: 0.07
Nodes (40): cmd_query(), Executa uma consulta contra o grafo knowledge graph.      Suporta modos:, Smoke test do retrieval híbrido pós-rebuild., get_embedder(), Retorna singleton do OllamaEmbedder (ou OpenRouterEmbedder).      O probe do O, _enrich_graph_metadata(), _import_legia(), Any (+32 more)

### Community 17 - "Hybrid Reranking Tests"
Cohesion: 0.10
Nodes (16): Combina e reranking resultados vetoriais e do grafo.      Args:         vecto, rerank_hybrid(), Testes para reranking hibrido, Testa deduplicacao de resultados, Testa ponderacao dos pesos, Chunks vindos apenas do vetor sao marcados como source='vector'., Chunks vindos apenas do grafo sao marcados como source='graph'., Chunks presentes em ambas as fontes sao marcados como source='both'. (+8 more)

### Community 18 - "TF-IDF Keyword Enrichment"
Cohesion: 0.10
Nodes (19): enrich_keywords(), extract_keywords_tfidf(), Enriquecimento: Keywords via TF-IDF., Extrai keywords usando TF-IDF (versao otimizada com sparse matrix .A1).      A, Cria nos Keyword a partir dos textos dos Chunks usando TF-IDF.      Extrai as, _format_count(), _format_duration(), _get_bar_width() (+11 more)

### Community 19 - "legia_graphrag Core Module"
Cohesion: 0.05
Nodes (40): Cobertura real sobre normas legislativas (excluindo noticias)., Cria indices fulltext faltantes., Cria os indices vetoriais e fulltext faltantes no Neo4j.  Apos `python main.py, Investiga por que 67% das normas nao parseiam., Cria o indice vetorial 'legia' no Neo4j (FORÇADO)., Cria MENTIONS (Norma -> Conceito) baseado em matches de texto., Quick probe: imprime contagens pós-migração., Amostra de normas nao parseadas (categoria 'other'). (+32 more)

### Community 20 - "Keyword Generator LLM"
Cohesion: 0.11
Nodes (15): _format_history_context(), KeywordGenerator, _parse_llm_json_response(), Any, Geração de keywords via LLM para o Legia GraphRAG.  Este módulo extrai keyword, Gera keywords via LLM para enrichment da busca.      Usa o mesmo LLM configura, Inicializa o generator de keywords.          Args:             llm: Instância, Lazy load do LLM para evitar importações desnecessárias. (+7 more)

### Community 21 - "Gradio History Conversion Tests"
Cohesion: 0.06
Nodes (16): Retorna a fonte padrão (Legislação)., Converte string para SearchSource., _convert_gradio_item(), _formatar_historico_gradio(), _normalize_sources(), Any, Normaliza o parametro 'source' do Gradio para uma lista de SearchSource., Converte um item do historico do Gradio para lista de mensagens {role, content}. (+8 more)

### Community 22 - "Hybrid Search Config"
Cohesion: 0.12
Nodes (10): str, Fontes de busca disponíveis no Legia GraphRAG.  Enum que define as fontes de d, Fontes de busca disponíveis., # TODO: Reabilitar quando houver dados de site, Retorna lista de escolhas para UI (labels)., Retorna label amigável para UI., Retorna descrição da fonte., Retorna o nome do índice vetorial para esta fonte.          Returns: (+2 more)

### Community 23 - "Retrieval Pipeline Steps"
Cohesion: 0.16
Nodes (18): create_context_assembly_step(), create_entity_extraction_step(), create_format_context_step(), create_graph_pipeline(), create_hybrid_pipeline(), create_hybrid_pipeline_with_validation(), create_keyword_generation_step(), create_sanitize_step() (+10 more)

### Community 24 - "Ementa Embeddings Script"
Cohesion: 0.13
Nodes (16): _build_update_rows(), _fetch_pending_batch(), generate_embeddings(), main(), OllamaEmbedderWrapper, Rastreia métricas de items/segundo e faz log periódico., Registra mais 'count' itens processados., Retorna resumo final do throughput. (+8 more)

### Community 25 - "Norma-Norma Relationships"
Cohesion: 0.09
Nodes (32): _batch_create_relationships(), _build_existing_ids(), _build_reverse_lookup(), _count_normas(), _create_batch_rels(), create_norma_norma_relationships(), _extract_refs_from_batch(), _fetch_chunk_contents() (+24 more)

### Community 26 - "Chunk/Tema Embeddings Generation"
Cohesion: 0.13
Nodes (17): _count_pending_chunks(), _fetch_unembedded_chunks(), generate_chunk_embeddings(), generate_tema_embeddings(), _prepare_embedding_rows(), Geracao de Embeddings para Chunks e Temas via Ollama.  Otimizacoes de performa, Prepara rows para UNWIND a partir dos embeddings gerados.      Returns:, Atualiza embeddings no Neo4j via UNWIND.      Returns:         Numero de nos (+9 more)

### Community 27 - "Migration Pipeline Run"
Cohesion: 0.13
Nodes (10): Query Neo4j for Norma count. Returns (count, error_message)., Verify a single sample document against Neo4j. Returns sample_entry., Verifica a sincronizacao entre os dados do OpenSearch e Neo4j.          Etapas, Exibe mensagem informativa detalhada quando os dados         estao sincronizado, Prepare document data dict from raw OpenSearch doc., Executa a migração completa usando pipeline producer-consumer.          OTIMIZ, Cria um índice B-tree com tratamento de erro padronizado., Cria um índice vetorial com tratamento de erro padronizado. (+2 more)

### Community 28 - "Graph Diagnostic Scripts"
Cohesion: 0.12
Nodes (11): Script para verificar propriedades dos nós Tema, Artigo, Norma e Orgao, Script para verificar o estado do grafo Neo4J, Script para verificar dados no Neo4J, Script para verificar propriedades das Normas, Script para verificar relacionamentos no Neo4J, Script para investigar o schema completo do Neo4J, clear_database_in_batches(), main() (+3 more)

### Community 29 - "Repopulate Error Handling"
Cohesion: 0.13
Nodes (14): DocumentErrorRecord, _format_exception(), _now_iso(), Exception, Record a fatal document processing error., Registro de erro no processamento de um documento individual., Gera embeddings em batch e atualiza Neo4j atomicamente, com retry.          Ar, Gera embeddings para uma lista de textos.          Args:             texts: L (+6 more)

### Community 30 - "ZeroEntropy Reranker Client"
Cohesion: 0.15
Nodes (14): _apply_rerank_scores(), _call_rerank_api(), _extract_documents(), Any, Reranker ZeroEntropy Zerank 2 para refinamento de resultados de busca.  O rera, Cliente para o reranker ZeroEntropy Zerank 2.      Realiza chamada REST ao end, Inicializa o reranker.          Args:             api_key: Chave da API. Se N, Constrói headers HTTP para a requisição. (+6 more)

### Community 31 - "Gradio UI Launcher"
Cohesion: 0.17
Nodes (13): main(), Legia GraphRAG - Interface Gradio Arquivo separado para rodar a interface web d, Executa a aplicação Gradio, get_query_limiter(), Rate Limiter simples para proteger as APIs do Legia GraphRAG.  Implementa um s, Retorna a instância singleton do rate limiter (lazy initialization).      Lê a, build_ui(), _handle_error_response() (+5 more)

### Community 32 - "Migration Pipeline Class"
Cohesion: 0.16
Nodes (10): main(), MigrationPipeline, Pipeline principal de migração OpenSearch → Neo4j.      Otimizações Avançadas:, Ajusta dinamicamente o batch size baseado no desempenho recente.          Usa, Process a full batch, save checkpoint, log progress.         Returns updated to, Phase 1: Collect texts that need embedding from the batch.         Returns (tex, Encode texts with embedder, returning [None]*N on failure., Phase 3: Distribute generated embeddings back to batch documents. (+2 more)

### Community 33 - "Repopulate Pipeline Methods"
Cohesion: 0.13
Nodes (13): Log progress every 1000 docs., Process a single document: extract texts, update Neo4j, queue embeddings., Executa a repopulação completa.          Args:             dry_run: Se True,, Print sections for docs and batches with definitive failures.         Returns (, Imprime relatório final detalhado com todos os erros,         retries e ações t, Pipeline para repopular ementa e full_text nas Normas., Step 1: Query Neo4j for Norma counts.         Returns (total, with_ementa, with, Step 2: Query OpenSearch for chunk count. (+5 more)

### Community 34 - "LLM Config Module"
Cohesion: 0.09
Nodes (31): clear_caches(), EmbeddingsConfig, get_embeddings(), get_embeddings_config(), _get_env(), _get_env_float(), _get_env_int(), get_keyword_llm() (+23 more)

### Community 35 - "OpenSearch Client"
Cohesion: 0.14
Nodes (10): OpenSearchClient, Tenta usar Point-In-Time (PIT) API para iterar sobre documentos.          Retu, Fallback: search_after com possivel scroll API., Processa documentos via scroll API., Cliente OpenSearch para extracao de dados., Processa documentos via search_after em loop., Itera sobre todos os documentos usando Point-In-Time (PIT) API ou search_after., Inicializa o cliente OpenSearch.          Args:             uri: URI do OpenS (+2 more)

### Community 36 - "Pipeline Context Builders"
Cohesion: 0.10
Nodes (21): _build_keywords_section(), _build_metadata_section(), _build_regeneration_instruction(), _build_results_section(), _check_context_and_scores(), _check_hallucination_indicators(), _check_norm_references(), _extract_norm_refs() (+13 more)

### Community 37 - "Hybrid Score Boost"
Cohesion: 0.14
Nodes (12): _apply_hybrid_scores(), _get_norma_tipo_boost(), Calcula score hibrido e aplica boost de autoridade da norma em cada chunk., Retorna o multiplicador de autoridade para um chunk.      Busca o tipo da norm, Testes para _apply_hybrid_scores., Apos chamada, cada entry tem a chave 'hybrid_score'., Lei Complementar' (boost 1.35) e aplicado sobre o base_score., Tipo desconhecido recebe boost 1.0 (sem efeito). (+4 more)

### Community 38 - "Chunk Merge Logic"
Cohesion: 0.15
Nodes (11): _merge_chunks(), Combina chunks vetoriais e do grafo em um dict unico, deduplicando por ID., Testes para _merge_chunks., Chunk presente apenas no vetor recebe source='vector'., Chunk presente apenas no grafo recebe source='graph'., Chunk presente nas duas fontes recebe source='both'., Quando o mesmo id aparece varias vezes no grafo, usa o max., Vector chunk sem 'id' e ignorado silenciosamente. (+3 more)

### Community 39 - "Prompts Module Core"
Cohesion: 0.13
Nodes (18): Enum, format_answer_prompt_with_history(), format_classification_prompt(), get_system_prompt(), PromptValue, str, QueryType, Legia GraphRAG - Prompt Templates  Este módulo centraliza todos os prompts do (+10 more)

### Community 40 - "Retrieval Agent Tests"
Cohesion: 0.15
Nodes (8): FunctionDef, Testes de contrato para o agente LangGraph de retrieval.  Valida a assinatura, Valida a assinatura publica de create_retrieval_agent., create_retrieval_agent() deve aceitar zero argumentos (sem driver)., create_retrieval_agent nao deve ter parametro 'driver'., run_retrieval_agent deve continuar aceitando driver e embedder., run_retrieval_agent mantem parametros opcionais com defaults., TestCreateRetrievalAgentContract

### Community 41 - "Hybrid Retrieval Steps"
Cohesion: 0.20
Nodes (14): Runnable, create_graph_retrieval_step(), create_hybrid_retrieval_step(), _CustomRunnable, Any, Executa o pipeline e retorna tuple (answer, context, graph_metadata).      Arg, Executa o pipeline assincronamente.      Args:         pipeline: LCEL pipelin, Cria step de retrieval híbrido vector + graph.      Args:         driver: Neo (+6 more)

### Community 42 - "LLM Factory"
Cohesion: 0.08
Nodes (24): DirectLLM, _get_env(), LLMFactory, LLMFactoryError, Any, ValueError, Factory para criação de LLMs abstratos no Legia GraphRAG.  Suporta múltiplos p, Converts various message formats to OpenAI-format dict list. (+16 more)

### Community 43 - "Embedder Config Tests"
Cohesion: 0.12
Nodes (8): Testes para a configuracao de dimensao do embedder.  Valida que OLLAMA_EMBED_D, Testes para OLLAMA_EMBED_DIMENSIONS configuravel via env., Sem OLLAMA_EMBED_DIMENSIONS no env, o default deve ser 1024., OLLAMA_EMBED_DIMENSIONS deve respeitar a variavel de ambiente., Valor nao-numerico em OLLAMA_EMBED_DIMENSIONS deve levantar ValueError., _MODEL_NAME_MAP deve apontar os aliases para OLLAMA_EMBED_MODEL., Sem OLLAMA_EMBED_MODEL no env, usa 'bge-m3:latest'., TestEmbedderDimensions

### Community 44 - "Semantic Relationships Script"
Cohesion: 0.19
Nodes (14): create_aplica_a_relationships(), _create_regulamenta_for_tema(), create_regulamenta_relationships(), _find_matching_temas(), _get_norma_chunks_text(), main(), Script para criar relacionamentos semânticos entre Normas, Temas e Órgãos.  Es, Cria relacionamentos APLICA_A entre Norma e Orgao.      Cria relacionamento en (+6 more)

### Community 45 - "UI Source Normalization Tests"
Cohesion: 0.05
Nodes (46): main(), Run end-to-end alpha sweep (Curva 2) with LLM — subset version.  Limits to fir, build_parser(), cmd_ablation(), cmd_full(), cmd_report(), cmd_retrieval_only(), cmd_smoke() (+38 more)

### Community 46 - "Embedding Cache"
Cohesion: 0.08
Nodes (17): _EmbeddingCache, _format_error(), _get_ollama_base_url(), Exception, Embedder canônico do projeto Legia GraphRAG. Usa Ollama local com modelo bge-m3, Retorna estatísticas do cache., Retorna OLLAMA_BASE_URL ou levanta erro se não configurada.      Lazy: só vali, Inicializa o embedder com verificação única de startup.          Args: (+9 more)

### Community 47 - "Article Extraction"
Cohesion: 0.17
Nodes (14): Re-run Artigo extraction with composite (id_norma, numero) key. Drops existing, _check_and_count_chunks(), _create_articles_and_relationships(), extract_articles_batch(), _extract_articles_from_batch(), _fetch_chunk_batch(), Enriquecimento: Artigos - Extracao de artigos dos chunks., Extrai artigos de todos os chunks em batch (versao otimizada com UNWIND). (+6 more)

### Community 48 - "Effective Weight Computation"
Cohesion: 0.19
Nodes (9): _compute_effective_weights(), Ajusta pesos alpha/beta quando apenas uma fonte tem resultados.      Sem este, Testes para _compute_effective_weights., Sem entradas, ambos os pesos sao zero., Com apenas vetor, alpha e promovido a 1.0 e beta a 0.0., Com apenas grafo, beta e promovido a 1.0 e alpha a 0.0., Com ambas as fontes, pesos originais sao preservados., Pesos customizados (nao default) sao preservados quando ambos presentes. (+1 more)

### Community 49 - "Gradio History Format Tests"
Cohesion: 0.08
Nodes (47): Backend, build_parser(), cmd_centrality(), cmd_communities(), cmd_full(), cmd_topology(), main(), ArgumentParser (+39 more)

### Community 50 - "Adaptive Batch Sizing"
Cohesion: 0.17
Nodes (7): Lock, Retorna o batch size adaptativo atual (thread-safe)., Rastreia métricas de items/segundo e faz log periódico., Registra mais 'count' itens processados (thread-safe)., Imprime resumo da migração, Retorna resumo final do throughput., ThroughputTracker

### Community 51 - "Repopulate Check Result"
Cohesion: 0.25
Nodes (4): OpenSearchChunkReader, Lê chunks do OpenSearch e agrupa por idDocumento., Retorna o total de documentos no índice., Itera sobre todos os chunks usando PIT API.          Yields:             Tupl

### Community 52 - "Ementa Extraction Logic"
Cohesion: 0.18
Nodes (12): BatchErrorRecord, build_document_texts(), CheckResult, extract_ementa(), main(), Registro de erro no processamento de um batch de embeddings., Extrai a ementa do início do texto de um chunk.      A ementa é o texto antes, Remove o cabeçalho comum (título + ementa) de um chunk,     retornando apenas o (+4 more)

### Community 53 - "Embeddings Factory"
Cohesion: 0.06
Nodes (33): Purpose, Requirement: Avaliação de modos de retrieval sobre dataset anotado, Requirement: CLI para orquestração de experimentos, Requirement: End-to-end ablation with LLM (Curva 2), Requirement: Graph metadata instrumentation in evaluation runner, Requirement: Métricas objetivas de qualidade por citação, Requirement: Métricas secundárias de eficiência e comportamento, Requirement: Relatório tabular consolidado (+25 more)

### Community 54 - "OpenSpec Command Workflows"
Cohesion: 0.33
Nodes (11): OpenSpec spec-driven change workflow, opsx-apply command, opsx-archive command, opsx-explore command, opsx-propose command, opsx-sync command, openspec-apply-change skill, openspec-archive-change skill (+3 more)

### Community 55 - "Tema Migration Helpers"
Cohesion: 0.18
Nodes (7): Pattern, MigrationStats, Estatísticas da migração, Fill missing tema embeddings via batch fallback encoding., Prepara os dados de uma norma e chama write_norma.          Centraliza a lógic, Compila (lazy) os padrões regex de temas uma única vez., Extrai temas do texto usando palavras-chave comuns.         Usa regex compilada

### Community 56 - "Embeddings CLI Command"
Cohesion: 0.27
Nodes (10): cmd_embeddings(), Generate ementa embeddings if not already done., Generate chunk embeddings if not already done., Generate tema embeddings if not already done., Run all three embedding types sequentially., Gera embeddings pendentes para Normas (ementa), Chunks ou Temas.      Equivale, _run_all_embeddings(), _run_chunk_embedding() (+2 more)

### Community 57 - "Query Sanitization"
Cohesion: 0.32
Nodes (6): Utilities module for Legia GraphRAG.  Contains sanitization, helpers, and othe, Funções de sanitização e segurança para queries do usuário.  Extraídas de legi, Valida e sanitiza a consulta do usuario.      Remove caracteres de controle, b, Envolve a consulta do usuario com delimitadores de seguranca.      Adiciona ma, sanitize_query(), wrap_query_with_boundaries()

### Community 58 - "Graph Schema Docs"
Cohesion: 0.22
Nodes (9): Document Node (Deprecated), MigrationPipeline (OpenSearch -> Neo4j), Norma Node Type, OpenSearch index leg20 (migration source), MigrationPipeline (orchestrator), MigrationStats dataclass, Neo4jWriter (loader), OpenSearchClient (extractor) (+1 more)

### Community 59 - "Sliding Window Rate Limiter"
Cohesion: 0.28
Nodes (5): Rate limiter com sliding window in-memory thread-safe.      Exemplo:, Remove timestamps expirados e deleta entrada se ficar vazia.          Thread-s, Verifica se o cliente pode fazer uma requisicao.          Thread-safe: usa Loc, Retorna quantas requisicoes ainda restam na janela atual.          Thread-safe, SimpleRateLimiter

### Community 60 - "Codacy CLI Installer"
Cohesion: 0.39
Nodes (6): download(), download_cli(), download_file(), get_latest_version(), handle_rate_limit(), cli.sh script

### Community 61 - "Path Injection Fix Change"
Cohesion: 0.25
Nodes (8): Decision: base dir = os.getcwd() (vs PROJECT_ROOT), resolve_safe_path() design, SonarCloud pythonsecurity:S8707 (path traversal), safe-path-resolution capability (proposal), resolve_safe_path() requirement (change spec), Tasks: fix-path-injection-ingest-news, OpenSpec spec-driven schema config, resolve_safe_path() canonical spec

### Community 62 - "Pipeline Checkpoint State"
Cohesion: 0.29
Nodes (4): Verifica se uma etapa já foi concluída., Marca uma etapa como concluída., Executa uma etapa verificando o checkpoint.          Returns:             boo, Valida que step_name está na lista de etapas conhecidas.          Previne Cyph

### Community 63 - "Min-Max Score Normalization"
Cohesion: 0.14
Nodes (17): evaluate_retrieval(), Mapeia chunks -> citacoes via lookup, compara com ground truth., Citation, citation_sets_match(), compute_metrics(), evaluate_citations(), parse_citations_with_documents(), Any (+9 more)

### Community 64 - "Migration Embedder Wrapper"
Cohesion: 0.33
Nodes (4): Embedder, Gera embedding para um único texto, Wrapper para geracao de embeddings usando OllamaEmbedder., Gera embeddings para uma lista de textos.         Usa OllamaEmbedder.embed_batc

### Community 65 - "Test Fake Embedder"
Cohesion: 0.18
Nodes (8): EmbeddingsFactoryError, _FakeEmbedder, ValueError, Factory para criação de Embeddings abstratos no Legia GraphRAG.  Suporta múlti, Embedder falso para testes.      Gera embeddings determinísticos baseados no h, Gera embedding determinístico para uma query., Gera embeddings determinísticos para uma lista de textos., Erro específico do EmbeddingsFactory.

### Community 66 - "Hybrid Retrieval Docs"
Cohesion: 0.33
Nodes (6): HybridRetriever (vector + graph), RELATION_WEIGHTS Reranking Table, Hybrid alpha/beta weighting (DEFAULT_ALPHA=0.6, DEFAULT_BETA=0.4), hybrid_retrieve() function, SIMILAR_TO refactored to use Neo4j vector index (O(n^2) -> O(n*k)), neo4j-graphrag dependency

### Community 67 - "Embeddings Config"
Cohesion: 0.07
Nodes (27): Purpose, Requirement: Centralidade de nós via PageRank e Betweenness, Requirement: CLI para análise topológica, Requirement: Detecção de comunidades temáticas, Requirement: Estatísticas topológicas básicas do grafo, Requirement: Graph referential integrity analysis, Requirement: Relatório topológico consolidado, Requirements (+19 more)

### Community 68 - "Migrate OpenSearch Package"
Cohesion: 0.47
Nodes (3): Configuracoes do pacote migrate_opensearch.  Fornece todas as constantes de co, Pacote migrate_opensearch — extracao de dados do OpenSearch leg20.  Fornece:, Cliente OpenSearch para extracao de dados do indice leg20.  Fornece a classe O

### Community 69 - "Codacy Quality Config"
Cohesion: 0.60
Nodes (5): Codacy CLI Configuration, Codacy Languages Tool Config, Codacy Semgrep Security Rules, Codacy code quality and security platform, Shadow AI Detection ruleset

### Community 70 - "Repopulate Embedder Wrapper"
Cohesion: 0.07
Nodes (26): LLM Provider Configuration, Purpose, Requirement: API key auto-detection per provider, Requirement: Config-driven LLM selection in Cypher Agent, Requirement: Config-driven LLM selection in main pipeline, Requirement: Multi-provider LLM registry, Requirement: Provider documentation in environment template, Requirements (+18 more)

### Community 71 - "Keyword LLM Factory"
Cohesion: 0.08
Nodes (25): MODIFIED Requirements, Requirement: Auto-detecção de chaves por provedor, Requirement: Cypher Agent compartilha configuração com o pipeline principal, Requirement: Documentação no .env.example, Requirement: Pipeline principal seleciona provedor via LLM_PROVIDER, Requirement: Registro de provedores no LLMFactory, Scenario: api_key explícita sobrescreve INCEPTION_API_KEY, Scenario: api_key explícita sobrescreve MARITACA_API_KEY (+17 more)

### Community 72 - "Search Sources Enum"
Cohesion: 0.18
Nodes (25): aggregate_by(), generate_all_reports(), _percentile(), plot_f1_vs_alpha(), plot_heatmap_f1(), plot_recall_vs_precision(), Any, Path (+17 more)

### Community 73 - "Migration Stats"
Cohesion: 0.50
Nodes (3): MigrationStats, Estatisticas da migracao OpenSearch -> Neo4j.  Fornece o dataclass MigrationSt, Estatisticas da migracao.

### Community 74 - "Relation Weights Tests"
Cohesion: 0.08
Nodes (23): ADDED Requirements, Requirement: Avaliação de modos de retrieval sobre dataset anotado, Requirement: CLI para orquestração de experimentos, Requirement: Métricas objetivas de qualidade por citação, Requirement: Métricas secundárias de eficiência e comportamento, Requirement: Relatório tabular consolidado, Requirement: Reprodutibilidade via cache determinístico, Scenario: Ablação de α em 6 pontos (+15 more)

### Community 75 - "Graphify Plugin"
Cohesion: 0.11
Nodes (13): get_llm(), Cria instância do LLM abstrato baseado na configuração.      Args:         **, Testes para o LLMFactory — registro e criação de provedores., Valida a deteccao automatica de INCEPTION_API_KEY em config.get_llm., get_llm(provider='inception') sem api_key deve ler INCEPTION_API_KEY., api_key explicita passada para get_llm() deve sobresair INCEPTION_API_KEY., Quando INCEPTION_API_KEY nao esta no ambiente, get_llm passa api_key=None., Valida a deteccao automatica de MARITACA_API_KEY em config.get_llm. (+5 more)

### Community 78 - "Artigo Node Docs"
Cohesion: 0.04
Nodes (46): 1. Ingestão (offline, idempotente), 2. Retrieval (online), 3. Avaliação (offline, this change), Arquitetura do Legia GraphRAG, Camadas, Decisões-chave, Limites conhecidos, Stack (+38 more)

### Community 79 - "Chunk Node Docs"
Cohesion: 0.14
Nodes (19): Script direto para rodar semantic (chama src/semantic/cli.py)., _import_embedder(), _init_checkpoint(), main(), _parse_args(), Namespace, CLI para criacao de relacionamentos semanticos avancados.  Uso:     python -m, Tenta importar o embedder. Retorna None se nao disponivel. (+11 more)

### Community 80 - "Conceito Node Docs"
Cohesion: 0.09
Nodes (21): Purpose, Requirement: Avaliação retrieval-only sem LLM, Requirement: Integração com a CLI existente, Requirement: Lookup table `id_norma → Citation` pré-computado, Requirement: Parser de citações formato longo, Requirements, Scenario: Comando full otimizado, Scenario: Comando retrieval-only (+13 more)

### Community 81 - "Orgao Node Docs"
Cohesion: 0.17
Nodes (3): parse_citations(), Extrai e normaliza todas as citações canônicas de um texto.      Suporta forma, TestParseCitations

### Community 82 - "Tema Node Docs"
Cohesion: 0.10
Nodes (20): ADDED Requirements, Requirement: Centralidade de nós via PageRank e Betweenness, Requirement: CLI para análise topológica, Requirement: Detecção de comunidades temáticas, Requirement: Estatísticas topológicas básicas do grafo, Requirement: Relatório topológico consolidado, Scenario: Betweenness para normas-ponte, Scenario: Caracterização semântica das comunidades (+12 more)

### Community 89 - "Requirement: Parser de citações formato longo"
Cohesion: 0.10
Nodes (19): ADDED Requirements, Requirement: Avaliação retrieval-only sem LLM, Requirement: Integração com a CLI existente, Requirement: Lookup table `id_norma → Citation` pré-computado, Requirement: Parser de citações formato longo, Scenario: Comando full otimizado, Scenario: Comando retrieval-only, Scenario: Compatibilidade com formato curto (+11 more)

### Community 90 - "Requirement: Parser de citações formato longo"
Cohesion: 0.10
Nodes (19): ADDED Requirements, Requirement: Avaliação retrieval-only sem LLM, Requirement: Integração com a CLI existente, Requirement: Lookup table `id_norma → Citation` pré-computado, Requirement: Parser de citações formato longo, Scenario: Comando full otimizado, Scenario: Comando retrieval-only, Scenario: Compatibilidade com formato curto (+11 more)

### Community 91 - "Requirements"
Cohesion: 0.10
Nodes (19): Purpose, Requirement: Canonical id fallback preserved, Requirement: Citations resolved to real Norma ids before MERGE, Requirement: Pipeline statistics distinguish resolution paths, Requirement: Regex extraction captures norm type, Requirement: Reverse lookup from Legislação identity headers, Requirements, Scenario: ALTERA pattern captures tipo and numero (+11 more)

### Community 92 - "Legia GraphRAG — Quickstart"
Cohesion: 0.10
Nodes (18): Change Notes, Citation Parsing Strategy, CLI, CLI Entry Points, Dataset, Evaluation and Graph Analysis, Evaluation Harness, Export Strategy (GDS Fallback) (+10 more)

### Community 93 - "ADDED Requirements"
Cohesion: 0.11
Nodes (17): ADDED Requirements, Requirement: Canonical id fallback preserved, Requirement: Citations resolved to real Norma ids before MERGE, Requirement: Pipeline statistics distinguish resolution paths, Requirement: Regex extraction captures norm type, Requirement: Reverse lookup from Legislação identity headers, Scenario: ALTERA pattern captures tipo and numero, Scenario: Lookup entry created from long-format header (+9 more)

### Community 94 - "ADDED Requirements"
Cohesion: 0.12
Nodes (16): ADDED Requirements, Requirement: API key auto-detection for Inception, Requirement: Config-driven LLM selection in Cypher Agent, Requirement: Config-driven LLM selection in main pipeline, Requirement: Multi-provider LLM registry, Requirement: Provider documentation in environment template, Scenario: Auto-detect INCEPTION_API_KEY, Scenario: Cypher Agent defaults to openrouter (+8 more)

### Community 95 - "Decisions"
Cohesion: 0.12
Nodes (16): Context, D10. Estrutura de pacotes novos, D1. Framing do paper como estudo comparativo, não como "sistema que usa LLM", D2. Variável independente: α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} com β = 1 − α, D3. Métrica primária: F1 de citações normalizadas, D4. Parser de citações flexível, D5. Reprodutibilidade via cache determinístico, D6. Análise topológica com estratégia de fallback GDS → networkx (+8 more)

### Community 96 - "5. Migração de Dados OpenSearch → Neo4j"
Cohesion: 0.13
Nodes (15): 5.1 Visão Geral do Pipeline de Migração, 5.2.1 Uso Básico, 5.2.2 Opções da Linha de Comando, 5.2 Script de Migração, 5.3.1 OpenSearchClient, 5.3.2 Neo4jWriter, 5.3.3 MigrationPipeline, 5.3 Classes Principais de Migração (+7 more)

### Community 97 - "Estrutura (8 seções do enunciado)"
Cohesion: 0.14
Nodes (13): §1 Introdução, §2 Trabalhos Relacionados e Estado da Arte, §3 Metodologia, §4 Materiais e Métodos, §5 Resultados, §6 Discussão, §7 Conclusões e Impacto, §8 Reprodutibilidade (Apêndice) (+5 more)

### Community 98 - "Decisions"
Cohesion: 0.14
Nodes (13): 1. Maritaca resolve para `DirectLLM`, não `neo4j_graphrag.llm.OpenAILLM`, 2. Base URL default = `https://chat.maritaca.ai/api/v1`, 3. Auto-detecção de `MARITACA_API_KEY`, 4. Kwargs em `_build_init_kwargs`, 5. Cypher Agent: adicionar `maritaca` ao mapa local, 6. Testes paralelos aos de `inception`, 7. `.env.example` ganha bloco dedicado, Context (+5 more)

### Community 99 - "aggregate_paper_metrics.py"
Cohesion: 0.22
Nodes (13): aggregate_f1_by_mode_alpha(), aggregate_graph_metadata(), load_runs(), main(), plot_dual_curves(), Aggregate evaluation results for paper-ready tables and figures.  Generates:, Plot F1 vs alpha for retrieval_only and end-to-end (ablation)., Load all evaluation runs from cache. (+5 more)

### Community 100 - "Decisions"
Cohesion: 0.15
Nodes (12): Context, Decision 1: New provider entry in `_PROVIDERS`, not a new class, Decision 2: Default base URL `https://api.inceptionlabs.ai/v1` baked into the registry, Decision 3: API key precedence, Decision 4: Cypher Agent routing, Decision 5: Drop hardcoded `provider="openrouter"` in `create_openrouter_llm()`, Decision 6: New capability name `llm-provider-config`, Decisions (+4 more)

### Community 101 - "Decisions"
Cohesion: 0.15
Nodes (12): Context, D1 — Construção do reverse lookup a partir de Neo4j (chunk header), D2 — Filtro por tipo de documento, D3 — Captura do tipo no regex (NORMA_TYPES como grupo capturante), D4 — Resolução via lookup, fallback canónico em segunda opção, D5 — Tipos canónicos como chave do lookup, D6 — Construção do lookup uma vez no startup, Decisions (+4 more)

### Community 102 - "run_retrieval_eval.py"
Cohesion: 0.29
Nodes (12): cmd_report(), cmd_run(), hash_key(), load_dataset(), load_lookup(), main(), Any, Path (+4 more)

### Community 103 - "extract_chunks_from_graph"
Cohesion: 0.18
Nodes (11): _do_graph_retrieval(), Realiza busca no grafo baseada no tipo de query., extract_chunks_from_graph(), _extract_chunks_from_items(), Any, Extracao de chunks de texto a partir de resultados do grafo Neo4j., Extrai chunks de uma lista de itens com peso baseado na relacao., Extrai chunks de texto dos resultados do grafo.      Args:         graph_resu (+3 more)

### Community 104 - "4.4 Índices Necessários"
Cohesion: 0.17
Nodes (12): 4.1.1 Nó Norma (Principal), 4.1.2 Nó Chunk, 4.1.3 Nós Secundários, 4.1 Schema de Nós, 4.2 Tipos de Relacionamentos, 4.3 Pesos dos Relacionamentos, 4.4.1 Índices Vetoriais, 4.4.2 Índices B-tree (+4 more)

### Community 105 - "What Changes"
Cohesion: 0.17
Nodes (11): Análise topológica do grafo (essencial para o perfil do professor), Avaliação experimental (núcleo científico), Capabilities, Entregáveis acadêmicos, Impact, Limpeza *somente onde afeta a apresentação*, Modified Capabilities, New Capabilities (+3 more)

### Community 106 - "tasks.md"
Cohesion: 0.17
Nodes (11): 0. REBUILD DO GRAFO (Dia 0 — Qua 24/jun, CRÍTICO), 10. Buffer e Entrega (Dia 7) — **com o usuário**, 1. Setup e Descoberta (Dia 1 — Qui 25/jun), 2. Harness de Avaliação — Núcleo (Dia 1-2), 3. Categorização do Dataset (Dia 2), 4. Execução Principal (Dia 2-3), 5. Relatório e Visualizações (Dia 3-4), 6. Análise Topológica do Grafo (Dia 3) ★ (+3 more)

### Community 107 - "metrics.py"
Cohesion: 0.21
Nodes (10): build_lookup(), main(), Constroi lookup table id_norma -> Citation a partir do primeiro chunk de cada No, Constroi o lookup. Retorna dict {id_norma: [cit_dict, ...]}., write_coverage_report(), _find_doc_titles(), _norm_text(), Métricas de avaliação: parser de citações, normalização, recall/precision/F1. (+2 more)

### Community 108 - "parse_ground_truth"
Cohesion: 0.21
Nodes (7): _detect_explicit_type(), _norm_year(), parse_ground_truth(), Parser específico para a coluna `Embasamento` do CSV de ground truth.      Ace, Detecta o tipo canônico explícito em um fragmento (primeiro match)., Converte ano 2-4 dígitos para 4 dígitos (window 1990-2099)., TestParseGroundTruth

### Community 109 - "TestLLMFactoryProviders"
Cohesion: 0.18
Nodes (7): Retorna lista de provedores suportados., Valida o registro de provedores no LLMFactory., LLMFactory deve listar 'inception' como provedor suportado., DEFAULT_BASE_URLS deve conter a URL da API Inception., LLMFactory deve listar 'maritaca' como provedor suportado., DEFAULT_BASE_URLS deve conter a URL da API Maritaca., TestLLMFactoryProviders

### Community 110 - "10. Deployment e Manutenção"
Cohesion: 0.18
Nodes (11): 10.1.1 Neo4j em Produção, 10.1.2 Variáveis de Ambiente, 10.1 Configuração de Produção, 10.2.1 Verificação de Saúde dos Índices, 10.2.2 Queries de Diagnóstico, 10.2 Monitoramento, 10.3 Backup e Restore, 10.4 Troubleshooting Comum (+3 more)

### Community 111 - "design.md"
Cohesion: 0.18
Nodes (10): Context, D1. Lookup table em vez de parsing inline, D2. Estender o parser de citações em vez de criar um novo, D3. Retrieval-only bypassa keyword generation + LLM answer, D4. Flag `--retrieval-only` na CLI existente, Decisions, Goals / Non-Goals, Migration Plan (+2 more)

### Community 112 - "design.md"
Cohesion: 0.18
Nodes (10): Context, D1. Lookup table em vez de parsing inline, D2. Estender o parser de citações em vez de criar um novo, D3. Retrieval-only bypassa keyword generation + LLM answer, D4. Flag `--retrieval-only` na CLI existente, Decisions, Goals / Non-Goals, Migration Plan (+2 more)

### Community 113 - "Requirement: Safe path resolution confines file access to working directory"
Cohesion: 0.18
Nodes (10): Purpose, Requirement: ingest_news CLI validates input path before opening, Requirement: Safe path resolution confines file access to working directory, Requirements, Scenario: Absolute path outside working directory, Scenario: Explicit base directory, Scenario: Input file outside working directory, Scenario: Normal input file within working directory (+2 more)

### Community 114 - "annotate_csv"
Cohesion: 0.25
Nodes (10): annotate_csv(), categorize(), main(), Any, Path, Categoriza o dataset `testes-rag.csv` e produz versão anotada.  Categorias (pe, Lê o CSV, categoriza, e escreve versão anotada., Atribui categoria (legislacao/noticias/site/wiki/outros) e tipo. (+2 more)

### Community 115 - "Validação da Avaliação Retrieval-Only"
Cohesion: 0.20
Nodes (9): Comparação com Harness Completo (com LLM), Curva F1 vs α, Implicações para o Paper, Limitações Conhecidas, Metodologia, Objetivo, Próximos Passos, Resultados Agregados (486 runs = 81 Q × 6 α) (+1 more)

### Community 116 - "Guia de Implementação - Sistema GraphRAG Legia"
Cohesion: 0.20
Nodes (9): 2.1 Requisitos Funcionais, 2.2 Requisitos Não-Funcionais, 2.3 Estrutura de Diretórios do Projeto, 2. Análise de Requisitos, Apêndice B: Estrutura de Arquivos de Configuração, Apêndice C: Glossário, `.env` (Produção), Guia de Implementação - Sistema GraphRAG Legia (+1 more)

### Community 117 - "§5.X Integridade Referencial do Grafo (NOVA SEÇÃO)"
Cohesion: 0.20
Nodes (9): §5.X Integridade Referencial do Grafo (NOVA SEÇÃO), §5.Y Curva F1-vs-α: Retrieval vs End-to-End (NOVA SEÇÃO), §7 Conclusões (REFORMULADA), Atualização do Paper — Integridade do Grafo e Curva Dual F1-vs-α, Correções aplicadas, Tabela 1: Phantom Norma Nodes (MERGE cego), Tabela 2: Arestas Norma-Norma Inválidas, Tabela 3: HAS_ARTIGO Cartesian Fan-Out (+1 more)

### Community 118 - "design.md"
Cohesion: 0.20
Nodes (9): Context, D1: HAS_ARTIGO — identidade composta via MERGE com ambas as chaves, D2: MERGE fantasma — filtro no retrieval + análise documentada, D3: Instrumentação do runner — extensão do retorno do pipeline, D4: Estratégia de re-run — 81 × 6 com LLM, cache agressivo, Decisions, Goals / Non-Goals, Open Questions (+1 more)

### Community 119 - "Requirement: End-to-end ablation with LLM (Curva 2)"
Cohesion: 0.20
Nodes (9): ADDED Requirements, Requirement: End-to-end ablation with LLM (Curva 2), Requirement: Graph metadata instrumentation in evaluation runner, Scenario: Consistency with existing modes, Scenario: Cypher agent metrics captured, Scenario: Dual F1-vs-α curves, Scenario: Graph metadata available for post-hoc analysis, Scenario: Retrieval-level metrics captured (+1 more)

### Community 120 - "Requirement: Safe path resolution confines file access to working directory"
Cohesion: 0.20
Nodes (9): ADDED Requirements, Requirement: ingest_news CLI validates input path before opening, Requirement: Safe path resolution confines file access to working directory, Scenario: Absolute path outside working directory, Scenario: Explicit base directory, Scenario: Input file outside working directory, Scenario: Normal input file within working directory, Scenario: Path traversal attempt with ../ (+1 more)

### Community 121 - "Legia GraphRAG"
Cohesion: 0.20
Nodes (10): ADRs, Arquitetura, Estrutura, Legia GraphRAG, Licença, O que é, Paper e Apresentação, Por que GraphRAG para legislação? (+2 more)

### Community 122 - "mentions.py"
Cohesion: 0.27
Nodes (9): create_mentions_relationships(), _detect_conceitos_in_norma(), _insert_mentions_batch(), _load_mentions_metadata(), Relacionamentos MENTIONS (Norma -> Conceito).  Uma Norma "mentions" um Conceit, Cria relacionamentos MENTIONS entre Norma e Conceito.      Processa normas em, Carrega metadados iniciais: contagens e listas de conceitos e normas.      Arg, Varre chunks de uma norma e detecta conceitos mencionados.      Para no primei (+1 more)

### Community 123 - "Estado do Grafo Neo4j — Pós-Rebuild (graphrag-paper-evaluation)"
Cohesion: 0.22
Nodes (8): Decisões tomadas neste rebuild, Estado do Grafo Neo4j — Pós-Rebuild (graphrag-paper-evaluation), GDS, Limitação conhecida, Próximos passos, Relacionamentos, Resumo, Índices

### Community 124 - "Estado do Grafo Neo4j — Pré-Aplicação (graphrag-paper-evaluation)"
Cohesion: 0.22
Nodes (8): Decisão Requerida (Task 0.3-0.9), Diagnóstico de `id_norma` (corrupção por múltiplas migrações), Estado do Grafo Neo4j — Pré-Aplicação (graphrag-paper-evaluation), Estado dos Índices / Embeddings, GDS (Graph Data Science), Resumo, Tipos de Relacionamento (atuais), Tipos de Relacionamento Faltando (esperados)

### Community 125 - "Decisions"
Cohesion: 0.22
Nodes (8): 1. Diretorio base: `os.getcwd()`, 2. Local da funcao: `src/utils/sanitize.py`, 3. Comportamento em caso de violacao, 4. Algoritmo de validacao, Context, Decisions, Goals / Non-Goals, Risks / Trade-offs

### Community 126 - "3. Evaluation Results Summary"
Cohesion: 0.22
Nodes (9): 3. Evaluation Results Summary, Ablation Study Results (by α), Global Statistics, Graph Analysis Report, Node Distribution, Primary Table — Metrics by Retrieval Mode, Relationship Distribution, Retrieval-Only Mode (Detailed) (+1 more)

### Community 127 - "probe_gds.py"
Cohesion: 0.39
Nodes (8): check_gds(), graph_stats(), main(), Any, Verifica disponibilidade do GDS e suas procedures., Estatísticas topológicas básicas via Cypher puro (corrigido)., _require(), _run()

### Community 128 - "tasks.md"
Cohesion: 0.25
Nodes (7): 1. LLM Factory — register Inception provider, 2. Config — INCEPTION_API_KEY auto-detection, 3. Legacy wrapper — stop hardcoding provider, 4. Cypher Agent — route through config, 5. Documentation, 6. Tests, 7. Smoke test

### Community 129 - "1. ADR Decisions Summary"
Cohesion: 0.25
Nodes (8): 1. ADR Decisions Summary, ADR-001: GraphRAG vs Pure RAG, ADR-002: BAAI/bge-m3 Embedding Model, ADR-003: Neo4j as Graph Database, ADR-004: Hybrid α/β Weights (default α=0.6, β=0.4), ADR-005: Separate `enrich` vs `semantic` as Distinct Phases, ADR-006: LangGraph Agent as Optional Layer, ADR-007: Cypher Patterns vs Graph Algorithms (PageRank, Louvain)

### Community 130 - "4. Environment Configuration"
Cohesion: 0.25
Nodes (8): 4. Environment Configuration, Embedding Configuration, Hybrid Search, LLM Providers, Optional Services, Performance Tuning, Rate Limiting, Reranker (Optional)

### Community 131 - "Node Types"
Cohesion: 0.25
Nodes (8): Artigo, Chunk, Conceito, Keyword, Node Types, Norma (Core), Orgao, Tema

### Community 132 - "wipe_neo4j.py"
Cohesion: 0.46
Nodes (7): confirm(), main(), Executa cypher que retorna count de operações., Executa DELETE em lotes até zerar., run(), step(), wipe_in_batches()

### Community 133 - "discute.py"
Cohesion: 0.32
Nodes (7): create_discute_sobre_relationships(), _detect_and_insert_temas_for_artigo(), _load_discute_metadata(), Relacionamentos DISCUTE_SOBRE (Artigo -> Tema).  Um Artigo "discute sobre" um, Cria relacionamentos DISCUTE_SOBRE entre Artigo e Tema.      Processa artigos, Carrega metadados iniciais: temas e artigos do banco.      Args:         driv, Varre chunks de um artigo e insere relacionamentos DISCUTE_SOBRE.      Para no

### Community 134 - "Relatório de Análise Topológica do Grafo"
Cohesion: 0.29
Nodes (6): 1. Estatísticas Globais, 2. Componentes Fracamente Conectados (subgrafo normativo), 6. Discussão e Comparação com Literatura, Distribuição por label, Distribuição por tipo de relacionamento, Relatório de Análise Topológica do Grafo

### Community 135 - "Relatório de Integridade Referencial do Grafo"
Cohesion: 0.29
Nodes (6): 1. Phantom Norma Nodes (criados por MERGE cego no enriquecimento), 2. Arestas Norma-Norma Inválidas (apontam para fantasmas), 3. HAS_ARTIGO Cartesian Bug, 4. Key Format Mismatch, 5. Impact Assessment, Relatório de Integridade Referencial do Grafo

### Community 136 - "Dataset de Avaliação — `testes-rag.csv`"
Cohesion: 0.29
Nodes (6): Dataset de Avaliação — `testes-rag.csv`, Estatísticas (anotadas), Estrutura do CSV, Falsos Negativos do Parser de Citações, Limitações, Tipos de Pergunta (sub-classificação)

### Community 137 - "6. Enriquecimento do Grafo"
Cohesion: 0.29
Nodes (7): 6.1 Visão Geral do Pipeline, 6.2 Opções do CLI de Enriquecimento, 6.3 Constraints e Índices, 6.4 Extração de Artigos, 6.5 Geração de Embeddings, 6.6 Temas e Órgãos, 6. Enriquecimento do Grafo

### Community 138 - "8. Sistema de Recuperação Híbrida"
Cohesion: 0.29
Nodes (7): 8.1 Arquitetura do Sistema Híbrido, 8.2 Uso do Hybrid Retriever, 8.3 Extração de Entidades, 8.4 Queries Cypher, 8.5 Parâmetros de Ponderação, 8.6 Reranking, 8. Sistema de Recuperação Híbrida

### Community 139 - "proposal.md"
Cohesion: 0.29
Nodes (6): Capabilities, Impact, Modified Capabilities, New Capabilities, What Changes, Why

### Community 140 - "proposal.md"
Cohesion: 0.29
Nodes (6): Capabilities, Impact, Modified Capabilities, New Capabilities, What Changes, Why

### Community 141 - "proposal.md"
Cohesion: 0.29
Nodes (6): Capabilities, Impact, Modified Capabilities, New Capabilities, What Changes, Why

### Community 142 - "tasks.md"
Cohesion: 0.29
Nodes (6): 1. Registro do provedor no LLMFactory, 2. Auto-detecção da chave Maritaca em `get_llm()`, 3. Cypher Agent reconhece Maritaca, 4. Documentação no `.env.example`, 5. Testes em `tests/test_llm_factory.py`, 6. Verificação

### Community 143 - "proposal.md"
Cohesion: 0.29
Nodes (6): Capabilities, Impact, Modified Capabilities, New Capabilities, What Changes, Why

### Community 144 - "Requirement: Graph referential integrity analysis"
Cohesion: 0.29
Nodes (6): ADDED Requirements, Requirement: Graph referential integrity analysis, Scenario: Cartesian fan-out quantification (HAS_ARTIGO), Scenario: Integrity report output, Scenario: Key format mismatch detection, Scenario: Phantom Norma node detection

### Community 145 - "tasks.md"
Cohesion: 0.29
Nodes (6): 1. Graph Integrity Analysis (paper section), 2. Fix HAS_ARTIGO Cartesian Bug, 3. Fix Norma-Norma Phantom References, 4. Instrument Evaluation Runner, 5. Run End-to-End Ablation (Curva 2) with LLM, 6. Aggregate Paper Metrics

### Community 146 - "proposal.md"
Cohesion: 0.29
Nodes (6): Capabilities, Impact, Modified Capabilities, New Capabilities, What Changes, Why

### Community 147 - "proposal.md"
Cohesion: 0.29
Nodes (6): Capabilities, Impact, Modified Capabilities, New Capabilities, What Changes, Why

### Community 148 - "proposal.md"
Cohesion: 0.29
Nodes (6): Capabilities, Impact, Modified Capabilities, New Capabilities, What Changes, Why

### Community 149 - "README.md"
Cohesion: 0.33
Nodes (4): ADR-001: GraphRAG vs RAG puro, Alternativas consideradas, Consequências, Decisão

### Community 150 - "3. Configuração do Ambiente"
Cohesion: 0.33
Nodes (6): 3.1 Pré-requisitos, 3.2 Instalação das Dependências, 3.3 Configuração do Arquivo `.env`, 3.4 Verificação do Ollama, 3.5 Verificação do Neo4j, 3. Configuração do Ambiente

### Community 151 - "9. Testes e Validação"
Cohesion: 0.33
Nodes (6): 9.1 Testes Unitários, 9.2 Teste de Integração, 9.3 Verificação do Schema, 9.4 Teste de Carga, 9.5 Validação de Embeddings, 9. Testes e Validação

### Community 152 - "tasks.md"
Cohesion: 0.33
Nodes (5): 1. Parser — Estender formato longo, 2. Lookup Table, 3. Retrieval-Only Runner, 4. Integração com CLI existente, 5. Validação Científica

### Community 153 - "tasks.md"
Cohesion: 0.33
Nodes (5): 1. Reverse lookup construction, 2. Regex type capture, 3. Resolution integration, 4. Statistics and logging, 5. Verification

### Community 154 - "tasks.md"
Cohesion: 0.33
Nodes (5): 1. Parser — Estender formato longo, 2. Lookup Table, 3. Retrieval-Only Runner, 4. Integração com CLI existente, 5. Validação Científica

### Community 155 - "Casos Qualitativos"
Cohesion: 0.40
Nodes (4): Caso 1 — Busca vetorial vence, Caso 2 — Busca por grafo vence, Caso 3 — Modo híbrido é ótimo, Casos Qualitativos

### Community 156 - "ADR-002: Modelo de Embedding BAAI/bge-m3"
Cohesion: 0.40
Nodes (4): ADR-002: Modelo de Embedding BAAI/bge-m3, Alternativas consideradas, Consequências, Decisão

### Community 157 - "ADR-003: Neo4j como Banco de Grafo"
Cohesion: 0.40
Nodes (4): ADR-003: Neo4j como Banco de Grafo, Alternativas consideradas, Consequências, Decisão

### Community 158 - "ADR-004: Pesos Híbridos α/β (default α=0.6, β=0.4)"
Cohesion: 0.40
Nodes (4): ADR-004: Pesos Híbridos α/β (default α=0.6, β=0.4), Alternativas consideradas, Consequências, Decisão

### Community 159 - "ADR-005: Separação `enrich` vs `semantic` como Fases Distintas"
Cohesion: 0.40
Nodes (4): ADR-005: Separação `enrich` vs `semantic` como Fases Distintas, Alternativas consideradas, Consequências, Decisão

### Community 160 - "ADR-006: Agente LangGraph como Camada Opcional"
Cohesion: 0.40
Nodes (4): ADR-006: Agente LangGraph como Camada Opcional, Alternativas consideradas, Consequências, Decisão

### Community 161 - "ADR-007: Cypher Patterns vs Algoritmos de Grafo (PageRank, Louvain)"
Cohesion: 0.40
Nodes (4): ADR-007: Cypher Patterns vs Algoritmos de Grafo (PageRank, Louvain), Alternativas consideradas, Consequências, Decisão

### Community 162 - "7. Criação de Relacionamentos Semânticos"
Cohesion: 0.40
Nodes (5): 7.1 CLI de Relacionamentos Semânticos, 7.2 DISCUTE_SOBRE (Artigo → Tema), 7.3 MENTIONS (Norma → Conceito), 7.4 SIMILAR_TO (Chunk → Chunk), 7. Criação de Relacionamentos Semânticos

### Community 163 - "Apêndice A: Comandos Rápidos de Referência"
Cohesion: 0.40
Nodes (5): Apêndice A: Comandos Rápidos de Referência, Enriquecimento, Interface Gradio, Migração, Relacionamentos Semânticos

### Community 164 - "Métricas para o Paper"
Cohesion: 0.40
Nodes (4): Graph Metadata Coverage, Métricas para o Paper, Tabela Primária (F1 por modo e alpha), Tools executadas pelo cypher agent:

### Community 165 - "Legia GraphRAG — Comprehensive Documentation Summary"
Cohesion: 0.40
Nodes (4): 2. Graph Schema Details, Indexes, Legia GraphRAG — Comprehensive Documentation Summary, Overview

### Community 166 - "5. Key Insights and Recommendations"
Cohesion: 0.40
Nodes (5): 5. Key Insights and Recommendations, Architecture Strengths, Critical Issues to Address, Performance Observations, Recommendations for Paper

### Community 167 - "Core Services"
Cohesion: 0.40
Nodes (5): Core Services, Neo4j Configuration, Ollama Embedding, OpenRouter API, OpenSearch Configuration

### Community 168 - "Relationship Types"
Cohesion: 0.40
Nodes (5): Regulatory / Application, Relationship Types, Semantic between Normas (created in `enrich`), Semantic for search (created in `semantic`), Structural (created during migration)

### Community 169 - "Como rodar"
Cohesion: 0.40
Nodes (5): 1. Setup, 2. Subir o grafo (Neo4j + migração), 3. Avaliação experimental, 4. Análise topológica do grafo, Como rodar

### Community 170 - "analyze_integrity.py"
Cohesion: 0.60
Nodes (4): collect(), main(), Graph integrity analysis: detect and quantify structural bugs in the Neo4j graph, render_markdown()

### Community 171 - "launch_e2e_ablation.py"
Cohesion: 0.50
Nodes (4): count_e2e_runs(), main(), Launches the end-to-end alpha sweep in the background. Monitors progress by cou, Count runs in data/eval/results/ with mode='ablation' and LLM involved.

### Community 172 - "1. Introdução e Visão Geral"
Cohesion: 0.50
Nodes (4): 1.1 O que é o Legia GraphRAG?, 1.2 Arquitetura do Sistema, 1.3 Stack Tecnológico, 1. Introdução e Visão Geral

### Community 173 - "Paper Output Bundle (consolidated)"
Cohesion: 0.50
Nodes (3): Conteúdo, Paper Output Bundle (consolidated), Resumo dos achados

## Knowledge Gaps
- **654 isolated node(s):** `O que é`, `Por que GraphRAG para legislação?`, `1. Setup`, `2. Subir o grafo (Neo4j + migração)`, `3. Avaliação experimental` (+649 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `OllamaEmbedder` connect `OllamaEmbedder Implementation` to `Enrichment Pipeline CLI`, `News Ingest & Constraints`, `Main CLI Entry`, `Migration Neo4j Writer`, `Query Command & Driver`, `Ementa Embeddings Script`, `Chunk/Tema Embeddings Generation`, `Repopulate Error Handling`, `Migration Pipeline Class`, `Repopulate Pipeline Methods`, `LLM Config Module`, `Embedding Cache`, `Adaptive Batch Sizing`, `Repopulate Check Result`, `Ementa Extraction Logic`, `Tema Migration Helpers`, `Embeddings CLI Command`, `Migration Embedder Wrapper`, `Test Fake Embedder`?**
  _High betweenness centrality (0.062) - this node is a cross-community bridge._
- **Why does `require_env()` connect `Graph Diagnostic Scripts` to `Migration Pipeline Class`, `Migrate OpenSearch Package`, `OpenSearch Chunks Migration`, `Enrichment Pipeline CLI`, `Conceito Extraction`, `Main CLI Entry`, `Semantic Relationships Script`, `Retrieval Entity Extraction`, `Chunk Node Docs`, `legia_graphrag Core Module`, `Ementa Extraction Logic`, `Ementa Embeddings Script`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **Why does `RepopulatePipeline` connect `Repopulate Pipeline Methods` to `OllamaEmbedder Implementation`, `Repopulate Normas Pipeline`, `Main CLI Entry`, `Repopulate Check Result`, `Ementa Extraction Logic`, `Repopulate Error Handling`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Are the 18 inferred relationships involving `OllamaEmbedder` (e.g. with `OllamaEmbedderWrapper` and `ThroughputTracker`) actually correct?**
  _`OllamaEmbedder` has 18 INFERRED edges - model-reasoned connections that need verification._
- **Are the 12 inferred relationships involving `CheckpointManager` (e.g. with `Embedder` and `MigrationPipeline`) actually correct?**
  _`CheckpointManager` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Are the 3 inferred relationships involving `Neo4jWriter` (e.g. with `CheckpointManager` and `OllamaEmbedder`) actually correct?**
  _`Neo4jWriter` has 3 INFERRED edges - model-reasoned connections that need verification._
- **What connects `O que é`, `Por que GraphRAG para legislação?`, `1. Setup` to the rest of the system?**
  _654 weakly-connected nodes found - possible documentation gaps or missing edges._