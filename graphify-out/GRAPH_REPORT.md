# Graph Report - .  (2026-07-13)

## Corpus Check
- 103 files · ~333,809 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1507 nodes · 2582 edges · 89 communities (78 shown, 11 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 105 edges (avg confidence: 0.61)
- Token cost: 0 input · 0 output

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

## God Nodes (most connected - your core abstractions)
1. `OllamaEmbedder` - 60 edges
2. `CheckpointManager` - 42 edges
3. `Neo4jWriter` - 27 edges
4. `MigrationPipeline` - 26 edges
5. `extract_entities()` - 26 edges
6. `RepopulatePipeline` - 25 edges
7. `rerank_hybrid()` - 25 edges
8. `SearchSource` - 25 edges
9. `_convert_gradio_item()` - 25 edges
10. `TestConvertGradioItem` - 23 edges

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

## Communities (89 total, 11 thin omitted)

### Community 0 - "Semantic Relationships CLI"
Cohesion: 0.05
Nodes (55): _import_embedder(), _init_checkpoint(), main(), _parse_args(), Namespace, CLI para criacao de relacionamentos semanticos avancados.  Uso:     python -m se, Tenta importar o embedder. Retorna None se nao disponivel., Inicializa e gerencia o checkpoint baseado nos argumentos. (+47 more)

### Community 1 - "Retrieval Chunk Extraction"
Cohesion: 0.07
Nodes (44): extract_chunks_from_graph(), _extract_chunks_from_items(), Any, Extracao de chunks de texto a partir de resultados do grafo Neo4j., Extrai chunks de uma lista de itens com peso baseado na relacao., Extrai chunks de texto dos resultados do grafo.      Args:         graph_results, Constantes de configuracao do retrieval hibrido., execute_cypher() (+36 more)

### Community 2 - "Retrieval Agent Core"
Cohesion: 0.07
Nodes (48): get_llm(), Cria instância do LLM abstrato baseado na configuração.      Args:         **ove, format_answer_prompt(), Helper para formatar prompt de resposta.      Args:         context: Contexto ob, classify_query_node(), _combine_and_rerank(), create_retrieval_agent(), decompose_query_node() (+40 more)

### Community 3 - "Cypher Agent Prompts"
Cohesion: 0.07
Nodes (43): ChatOpenAI, build_cypher_agent_prompt(), format_tool_descriptions(), get_system_prompt_with_tools(), PromptValue, Legia GraphRAG - Cypher Agent Prompts  Prompts centralizados para o agente Cyphe, Retorna o system prompt com as descrições das tools formatadas.      Args:, Constrói o prompt completo para o agente Cypher.      Args:         tool_descrip (+35 more)

### Community 4 - "OllamaEmbedder Implementation"
Cohesion: 0.06
Nodes (25): _EmbedderBase, _format_error(), OllamaEmbedder, Exception, Embedder com verificação única de startup e lock de provider.      Estratégia OT, Inicializa o embedder com verificação única de startup.          Args:, Verifica se o Ollama está respondendo com uma chamada mínima.          Returns:, Retorna o último provedor utilizado: 'ollama' ou 'openrouter'. (+17 more)

### Community 5 - "OpenSearch Chunks Migration"
Cohesion: 0.08
Nodes (23): main(), MigrationPipeline, MigrationStats, Neo4jWriter, OpenSearchClient, Any, Writer para inserção de dados no Neo4j., Cria índices e constraints no Neo4j. (+15 more)

### Community 6 - "Enrichment Pipeline CLI"
Cohesion: 0.08
Nodes (37): _execute_pipeline_steps(), _execute_step(), get_checkpoint_status(), init_checkpoint(), is_step_done(), main(), mark_pipeline_completed(), mark_step_done() (+29 more)

### Community 7 - "News Ingest & Constraints"
Cohesion: 0.09
Nodes (34): main(), Valida que um label Neo4j esta na whitelist de labels permitidas.      Usar ante, Valida que uma propriedade Neo4j esta na whitelist.      Usar antes de interpola, validate_neo4j_label(), validate_neo4j_property(), create_vector_indexes(), Criacao de constraints e indices no Neo4J., Cria indices vetoriais no Neo4J para busca semantica.      Cria indices para: (+26 more)

### Community 8 - "Conceito Extraction"
Cohesion: 0.09
Nodes (22): ConceitoExtractor, ConceitoInfo, ConceitosStats, ConceitoWriter, EmbeddingGenerator, main(), process_conceitos(), _process_single_norma() (+14 more)

### Community 9 - "Repopulate Normas Pipeline"
Cohesion: 0.07
Nodes (18): OpenSearchChunkReader, Lê chunks do OpenSearch e agrupa por idDocumento., Itera sobre todos os chunks usando PIT API.          Yields:             Tupla (, CheckpointManager, Marca o pipeline inteiro como concluído., Retorna o status atual do checkpoint., Exibe o status atual do checkpoint., Salva os sort values do último documento processado. (+10 more)

### Community 10 - "Main CLI Entry"
Cohesion: 0.10
Nodes (31): ArgumentParser, build_parser(), _check_neo4j_connection(), cmd_clear(), cmd_enrich(), cmd_migrate(), cmd_repopulate(), _cmd_repopulate_verify() (+23 more)

### Community 11 - "Migration Neo4j Writer"
Cohesion: 0.09
Nodes (16): Match, Neo4jWriter, Writer para inserção de dados no Neo4j, Constrói lista de dicts de artigos para UNWIND., Constrói lista de dicts de chunks para UNWIND., Constrói lista de dicts de temas para UNWIND., Extrai sigla a partir do nome do órgão., Atualiza estatísticas com contagens do batch (thread-safe). (+8 more)

### Community 12 - "Retrieval Entity Extraction"
Cohesion: 0.09
Nodes (30): combine_semantic_results(), _ensure_chunk_fulltext_index(), _extract_article_entities(), _extract_norm_entities(), fulltext_search_conceitos(), fulltext_search_normas(), _parse_entity_parts(), Any (+22 more)

### Community 13 - "Graph Retrieval & Semantic Terms"
Cohesion: 0.08
Nodes (22): _do_graph_retrieval(), Realiza busca no grafo baseada no tipo de query., extract_semantic_terms(), _is_year_token(), Extrai termos semânticos de uma consulta para busca por fallback.      Quando ne, Retorna True se o token for um ano de 4 digitos (1900-2099).      Usado por extr, Testes para o Hybrid GraphRAG Testa as funcoes do pacote retrieval/ isoladamente, Testes para preservacao de anos em extract_semantic_terms (Fix 1). (+14 more)

### Community 14 - "Theme & Acronym Entities"
Cohesion: 0.09
Nodes (21): _deduplicate_entities(), _extract_acronym_entities(), extract_entities(), _extract_theme_entities(), _normalize_query_for_themes(), Normaliza query removendo acentos para matching de temas., Extrai siglas de orgaos/comites/programas (ex: PROFNIT, EGD, NDSI).      Apenas, Extrai entidades de temas comuns do dominio legislativo. (+13 more)

### Community 15 - "Year Token Extraction"
Cohesion: 0.09
Nodes (17): _extract_year_tokens(), Extrai anos de 4 dígitos (1900-2099) de uma query.      Detecta referencias temp, Testes para _extract_year_tokens e _is_year_token (Fix 1)., Extrai um único ano da query., Extrai múltiplos anos na ordem de aparição., Retorna lista vazia quando não há ano., Números com menos de 4 dígitos são ignorados., Números com mais de 4 dígitos são ignorados. (+9 more)

### Community 16 - "Query Command & Driver"
Cohesion: 0.10
Nodes (28): cmd_query(), Executa uma consulta contra o grafo knowledge graph.      Suporta modos:       -, get_embedder(), Retorna singleton do OllamaEmbedder (ou OpenRouterEmbedder).      O probe do Oll, ChatMessage, create_openrouter_llm(), get_neo4j_driver(), ingest_legislacao() (+20 more)

### Community 17 - "Hybrid Reranking Tests"
Cohesion: 0.10
Nodes (16): Combina e reranking resultados vetoriais e do grafo.      Args:         vector_c, rerank_hybrid(), Testes para reranking hibrido, Testa deduplicacao de resultados, Testa ponderacao dos pesos, Chunks vindos apenas do vetor sao marcados como source='vector'., Chunks vindos apenas do grafo sao marcados como source='graph'., Chunks presentes em ambas as fontes sao marcados como source='both'. (+8 more)

### Community 18 - "TF-IDF Keyword Enrichment"
Cohesion: 0.10
Nodes (19): enrich_keywords(), extract_keywords_tfidf(), Enriquecimento: Keywords via TF-IDF., Extrai keywords usando TF-IDF (versao otimizada com sparse matrix .A1).      Arg, Cria nos Keyword a partir dos textos dos Chunks usando TF-IDF.      Extrai as ke, _format_count(), _format_duration(), _get_bar_width() (+11 more)

### Community 19 - "legia_graphrag Core Module"
Cohesion: 0.11
Nodes (26): close_neo4j_driver(), _extract_node_from_item(), extract_single_field(), extract_text_from_node(), format_context_items(), get_node_properties_dict(), is_valid_text(), _process_node_text() (+18 more)

### Community 20 - "Keyword Generator LLM"
Cohesion: 0.10
Nodes (17): _generate_keyword_context(), Gera contexto de keywords via LLM. Retorna string vazia em caso de erro., _format_history_context(), KeywordGenerator, _parse_llm_json_response(), Any, Geração de keywords via LLM para o Legia GraphRAG.  Este módulo extrai keywords, Gera keywords via LLM para enrichment da busca.      Usa o mesmo LLM configurado (+9 more)

### Community 21 - "Gradio History Conversion Tests"
Cohesion: 0.14
Nodes (5): _convert_gradio_item(), Any, Converte um item do historico do Gradio para lista de mensagens {role, content}., Testes para _convert_gradio_item, TestConvertGradioItem

### Community 22 - "Hybrid Search Config"
Cohesion: 0.11
Nodes (17): _normalize_search_sources(), Normaliza search_sources para uma lista de SearchSource., Any, Resolve se a busca por grafo esta habilitada conforme a fonte., Resolve configuracao de busca baseada na fonte.      Returns:         Tuple de (, _resolve_search_config(), _resolve_use_graph(), str (+9 more)

### Community 23 - "Retrieval Pipeline Steps"
Cohesion: 0.15
Nodes (23): Runnable, create_context_assembly_step(), create_entity_extraction_step(), create_format_context_step(), create_generate_answer_step(), create_graph_pipeline(), create_hybrid_pipeline(), create_hybrid_pipeline_with_validation() (+15 more)

### Community 24 - "Ementa Embeddings Script"
Cohesion: 0.13
Nodes (16): _build_update_rows(), _fetch_pending_batch(), generate_embeddings(), main(), OllamaEmbedderWrapper, Rastreia métricas de items/segundo e faz log periódico., Registra mais 'count' itens processados., Retorna resumo final do throughput. (+8 more)

### Community 25 - "Norma-Norma Relationships"
Cohesion: 0.13
Nodes (20): _batch_create_relationships(), _count_normas(), _create_batch_rels(), create_norma_norma_relationships(), _extract_refs_from_batch(), _fetch_chunk_contents(), _fetch_norma_texts(), Enriquecimento: Normas e relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS (+12 more)

### Community 26 - "Chunk/Tema Embeddings Generation"
Cohesion: 0.13
Nodes (17): _count_pending_chunks(), _fetch_unembedded_chunks(), generate_chunk_embeddings(), generate_tema_embeddings(), _prepare_embedding_rows(), Geracao de Embeddings para Chunks e Temas via Ollama.  Otimizacoes de performanc, Prepara rows para UNWIND a partir dos embeddings gerados.      Returns:, Atualiza embeddings no Neo4j via UNWIND.      Returns:         Numero de nos atu (+9 more)

### Community 27 - "Migration Pipeline Run"
Cohesion: 0.13
Nodes (10): Query Neo4j for Norma count. Returns (count, error_message)., Verify a single sample document against Neo4j. Returns sample_entry., Verifica a sincronizacao entre os dados do OpenSearch e Neo4j.          Etapas:, Exibe mensagem informativa detalhada quando os dados         estao sincronizados, Prepare document data dict from raw OpenSearch doc., Executa a migração completa usando pipeline producer-consumer.          OTIMIZAÇ, Cria um índice B-tree com tratamento de erro padronizado., Cria um índice vetorial com tratamento de erro padronizado. (+2 more)

### Community 28 - "Graph Diagnostic Scripts"
Cohesion: 0.14
Nodes (12): Script para verificar propriedades dos nós Tema, Artigo, Norma e Orgao, Script para verificar o estado do grafo Neo4J, Script para verificar dados no Neo4J, Script para verificar propriedades das Normas, Script para verificar relacionamentos no Neo4J, Script para investigar o schema completo do Neo4J, clear_database_in_batches(), main() (+4 more)

### Community 29 - "Repopulate Error Handling"
Cohesion: 0.15
Nodes (13): DocumentErrorRecord, _format_exception(), _now_iso(), Exception, Record a fatal document processing error., Registro de erro no processamento de um documento individual., Gera embeddings em batch e atualiza Neo4j atomicamente, com retry.          Args, Retorna timestamp UTC no formato ISO 8601. (+5 more)

### Community 30 - "ZeroEntropy Reranker Client"
Cohesion: 0.15
Nodes (14): _apply_rerank_scores(), _call_rerank_api(), _extract_documents(), Any, Reranker ZeroEntropy Zerank 2 para refinamento de resultados de busca.  O rerank, Cliente para o reranker ZeroEntropy Zerank 2.      Realiza chamada REST ao endpo, Inicializa o reranker.          Args:             api_key: Chave da API. Se None, Constrói headers HTTP para a requisição. (+6 more)

### Community 31 - "Gradio UI Launcher"
Cohesion: 0.15
Nodes (15): main(), Legia GraphRAG - Interface Gradio Arquivo separado para rodar a interface web do, Executa a aplicação Gradio, cmd_ui(), Inicia a interface Gradio do Legia GraphRAG.      Equivalente a: python legia_gr, get_query_limiter(), Rate Limiter simples para proteger as APIs do Legia GraphRAG.  Implementa um sli, Retorna a instância singleton do rate limiter (lazy initialization).      Lê as (+7 more)

### Community 32 - "Migration Pipeline Class"
Cohesion: 0.16
Nodes (10): main(), MigrationPipeline, Pipeline principal de migração OpenSearch → Neo4j.      Otimizações Avançadas:, Ajusta dinamicamente o batch size baseado no desempenho recente.          Usa um, Process a full batch, save checkpoint, log progress.         Returns updated tot, Phase 1: Collect texts that need embedding from the batch.         Returns (text, Encode texts with embedder, returning [None]*N on failure., Phase 3: Distribute generated embeddings back to batch documents. (+2 more)

### Community 33 - "Repopulate Pipeline Methods"
Cohesion: 0.16
Nodes (10): Log progress every 1000 docs., Process a single document: extract texts, update Neo4j, queue embeddings., Executa a repopulação completa.          Args:             dry_run: Se True, ape, Print sections for docs and batches with definitive failures.         Returns (d, Imprime relatório final detalhado com todos os erros,         retries e ações to, Pipeline para repopular ementa e full_text nas Normas., Step 1: Query Neo4j for Norma counts.         Returns (total, with_ementa, with_, Step 3: Sample random Norma nodes if volume is large.         Returns sample_dat (+2 more)

### Community 34 - "LLM Config Module"
Cohesion: 0.18
Nodes (16): clear_caches(), _get_env(), _get_env_float(), _get_env_int(), get_keyword_llm_config(), get_llm_config(), LLMConfig, Configuração centralizada para LLM e Embeddings do Legia GraphRAG.  Permite troc (+8 more)

### Community 35 - "OpenSearch Client"
Cohesion: 0.14
Nodes (10): OpenSearchClient, Tenta usar Point-In-Time (PIT) API para iterar sobre documentos.          Return, Fallback: search_after com possivel scroll API., Processa documentos via scroll API., Cliente OpenSearch para extracao de dados., Processa documentos via search_after em loop., Itera sobre todos os documentos usando Point-In-Time (PIT) API ou search_after., Inicializa o cliente OpenSearch.          Args:             uri: URI do OpenSear (+2 more)

### Community 36 - "Pipeline Context Builders"
Cohesion: 0.12
Nodes (17): _build_keywords_section(), _build_metadata_section(), _build_regeneration_instruction(), _build_results_section(), _check_context_and_scores(), _check_hallucination_indicators(), _check_norm_references(), _extract_norm_refs() (+9 more)

### Community 37 - "Hybrid Score Boost"
Cohesion: 0.14
Nodes (12): _apply_hybrid_scores(), _get_norma_tipo_boost(), Calcula score hibrido e aplica boost de autoridade da norma em cada chunk., Retorna o multiplicador de autoridade para um chunk.      Busca o tipo da norma, Testes para _apply_hybrid_scores., Apos chamada, cada entry tem a chave 'hybrid_score'., Lei Complementar' (boost 1.35) e aplicado sobre o base_score., Tipo desconhecido recebe boost 1.0 (sem efeito). (+4 more)

### Community 38 - "Chunk Merge Logic"
Cohesion: 0.15
Nodes (11): _merge_chunks(), Combina chunks vetoriais e do grafo em um dict unico, deduplicando por ID., Testes para _merge_chunks., Chunk presente apenas no vetor recebe source='vector'., Chunk presente apenas no grafo recebe source='graph'., Chunk presente nas duas fontes recebe source='both'., Quando o mesmo id aparece varias vezes no grafo, usa o max., Vector chunk sem 'id' e ignorado silenciosamente. (+3 more)

### Community 39 - "Prompts Module Core"
Cohesion: 0.14
Nodes (16): Enum, format_answer_prompt_with_history(), format_classification_prompt(), get_system_prompt(), PromptValue, str, QueryType, Legia GraphRAG - Prompt Templates  Este módulo centraliza todos os prompts do si (+8 more)

### Community 40 - "Retrieval Agent Tests"
Cohesion: 0.15
Nodes (8): FunctionDef, Testes de contrato para o agente LangGraph de retrieval.  Valida a assinatura de, Valida a assinatura publica de create_retrieval_agent., create_retrieval_agent() deve aceitar zero argumentos (sem driver)., create_retrieval_agent nao deve ter parametro 'driver'., run_retrieval_agent deve continuar aceitando driver e embedder., run_retrieval_agent mantem parametros opcionais com defaults., TestCreateRetrievalAgentContract

### Community 41 - "Hybrid Retrieval Steps"
Cohesion: 0.16
Nodes (13): create_graph_retrieval_step(), create_hybrid_retrieval_step(), _CustomRunnable, _extract_result_label(), _format_single_result(), Any, Executa o pipeline assincronamente.      Args:         pipeline: LCEL pipeline c, Cria step de retrieval híbrido vector + graph.      Args:         driver: Neo4j (+5 more)

### Community 42 - "LLM Factory"
Cohesion: 0.16
Nodes (12): _get_env(), LLMFactory, LLMFactoryError, Any, ValueError, Factory para criação de LLMs abstratos no Legia GraphRAG.  Suporta múltiplos pro, Constrói kwargs específicos para cada provedor., Retorna lista de provedores suportados. (+4 more)

### Community 43 - "Embedder Config Tests"
Cohesion: 0.12
Nodes (8): Testes para a configuracao de dimensao do embedder.  Valida que OLLAMA_EMBED_DIM, Testes para OLLAMA_EMBED_DIMENSIONS configuravel via env., Sem OLLAMA_EMBED_DIMENSIONS no env, o default deve ser 1024., OLLAMA_EMBED_DIMENSIONS deve respeitar a variavel de ambiente., Valor nao-numerico em OLLAMA_EMBED_DIMENSIONS deve levantar ValueError., _MODEL_NAME_MAP deve apontar os aliases para OLLAMA_EMBED_MODEL., Sem OLLAMA_EMBED_MODEL no env, usa 'bge-m3:latest'., TestEmbedderDimensions

### Community 44 - "Semantic Relationships Script"
Cohesion: 0.19
Nodes (14): create_aplica_a_relationships(), _create_regulamenta_for_tema(), create_regulamenta_relationships(), _find_matching_temas(), _get_norma_chunks_text(), main(), Script para criar relacionamentos semânticos entre Normas, Temas e Órgãos.  Este, Cria relacionamentos APLICA_A entre Norma e Orgao.      Cria relacionamento entr (+6 more)

### Community 45 - "UI Source Normalization Tests"
Cohesion: 0.23
Nodes (4): _normalize_sources(), Normaliza o parametro 'source' do Gradio para uma lista de SearchSource.      Ar, Testes para _normalize_sources, TestNormalizeSources

### Community 46 - "Embedding Cache"
Cohesion: 0.15
Nodes (8): _EmbeddingCache, _get_ollama_base_url(), Embedder canônico do projeto Legia GraphRAG. Usa Ollama local com modelo bge-m3:, Retorna estatísticas do cache., Retorna OLLAMA_BASE_URL ou levanta erro se não configurada.      Lazy: só valida, LRU cache thread-safe para embeddings, keyed by SHA256 hash do texto., Gera uma chave de cache baseada no hash SHA256 do texto., Armazena um embedding no cache. Evicta o LRU se necessário.

### Community 47 - "Article Extraction"
Cohesion: 0.20
Nodes (13): _check_and_count_chunks(), _create_articles_and_relationships(), extract_articles_batch(), _extract_articles_from_batch(), _fetch_chunk_batch(), Enriquecimento: Artigos - Extracao de artigos dos chunks., Extrai artigos de todos os chunks em batch (versao otimizada com UNWIND).      U, Verifica se ha chunks e retorna a contagem.      Retorna 0 e mostra mensagem se (+5 more)

### Community 48 - "Effective Weight Computation"
Cohesion: 0.19
Nodes (9): _compute_effective_weights(), Ajusta pesos alpha/beta quando apenas uma fonte tem resultados.      Sem este aj, Testes para _compute_effective_weights., Sem entradas, ambos os pesos sao zero., Com apenas vetor, alpha e promovido a 1.0 e beta a 0.0., Com apenas grafo, beta e promovido a 1.0 e alpha a 0.0., Com ambas as fontes, pesos originais sao preservados., Pesos customizados (nao default) sao preservados quando ambos presentes. (+1 more)

### Community 49 - "Gradio History Format Tests"
Cohesion: 0.24
Nodes (4): _formatar_historico_gradio(), Converte histórico do Gradio para o formato de mensagens LLM.      Suporta tanto, Testes para _formatar_historico_gradio, TestFormatarHistoricoGradio

### Community 50 - "Adaptive Batch Sizing"
Cohesion: 0.17
Nodes (7): Lock, Retorna o batch size adaptativo atual (thread-safe)., Rastreia métricas de items/segundo e faz log periódico., Registra mais 'count' itens processados (thread-safe)., Imprime resumo da migração, Retorna resumo final do throughput., ThroughputTracker

### Community 51 - "Repopulate Check Result"
Cohesion: 0.17
Nodes (8): CheckResult, main(), Resultado da verificação prévia de sincronização Neo4j <-> OpenSearch., Retorna uma string formatada para exibição do resultado., Retorna o total de documentos no índice., Step 2: Query OpenSearch for chunk count., Step 4: Evaluate whether repopulation is needed.         Returns (synced, reason, Verifica se há necessidade real de repopulação comparando o estado         do Ne

### Community 52 - "Ementa Extraction Logic"
Cohesion: 0.20
Nodes (10): BatchErrorRecord, build_document_texts(), extract_ementa(), Registro de erro no processamento de um batch de embeddings., Extrai a ementa do início do texto de um chunk.      A ementa é o texto antes do, Remove o cabeçalho comum (título + ementa) de um chunk,     retornando apenas o, Constrói ementa e full_text a partir de uma lista de chunks.      A ementa é ext, strip_common_header() (+2 more)

### Community 53 - "Embeddings Factory"
Cohesion: 0.18
Nodes (9): EmbeddingsFactory, EmbeddingsFactoryError, Any, ValueError, Factory para criação de Embeddings abstratos no Legia GraphRAG.  Suporta múltipl, Retorna lista de provedores suportados., Erro específico do EmbeddingsFactory., Factory para criar instâncias de Embeddings.      Usa o OllamaEmbedder do src/em (+1 more)

### Community 54 - "OpenSpec Command Workflows"
Cohesion: 0.33
Nodes (11): OpenSpec spec-driven change workflow, opsx-apply command, opsx-archive command, opsx-explore command, opsx-propose command, opsx-sync command, openspec-apply-change skill, openspec-archive-change skill (+3 more)

### Community 55 - "Tema Migration Helpers"
Cohesion: 0.18
Nodes (7): Pattern, MigrationStats, Estatísticas da migração, Fill missing tema embeddings via batch fallback encoding., Prepara os dados de uma norma e chama write_norma.          Centraliza a lógica, Compila (lazy) os padrões regex de temas uma única vez., Extrai temas do texto usando palavras-chave comuns.         Usa regex compilada

### Community 56 - "Embeddings CLI Command"
Cohesion: 0.27
Nodes (10): cmd_embeddings(), Generate ementa embeddings if not already done., Generate chunk embeddings if not already done., Generate tema embeddings if not already done., Run all three embedding types sequentially., Gera embeddings pendentes para Normas (ementa), Chunks ou Temas.      Equivalent, _run_all_embeddings(), _run_chunk_embedding() (+2 more)

### Community 57 - "Query Sanitization"
Cohesion: 0.27
Nodes (8): create_sanitize_step(), Cria step de sanitização da query.      Returns:         Runnable que recebe dic, Utilities module for Legia GraphRAG.  Contains sanitization, helpers, and other, Funções de sanitização e segurança para queries do usuário.  Extraídas de legia_, Valida e sanitiza a consulta do usuario.      Remove caracteres de controle, blo, Envolve a consulta do usuario com delimitadores de seguranca.      Adiciona marc, sanitize_query(), wrap_query_with_boundaries()

### Community 58 - "Graph Schema Docs"
Cohesion: 0.22
Nodes (9): Document Node (Deprecated), MigrationPipeline (OpenSearch -> Neo4j), Norma Node Type, OpenSearch index leg20 (migration source), MigrationPipeline (orchestrator), MigrationStats dataclass, Neo4jWriter (loader), OpenSearchClient (extractor) (+1 more)

### Community 59 - "Sliding Window Rate Limiter"
Cohesion: 0.28
Nodes (5): Rate limiter com sliding window in-memory thread-safe.      Exemplo:         lim, Remove timestamps expirados e deleta entrada se ficar vazia.          Thread-saf, Verifica se o cliente pode fazer uma requisicao.          Thread-safe: usa Lock, Retorna quantas requisicoes ainda restam na janela atual.          Thread-safe:, SimpleRateLimiter

### Community 60 - "Codacy CLI Installer"
Cohesion: 0.39
Nodes (6): download(), download_cli(), download_file(), get_latest_version(), handle_rate_limit(), cli.sh script

### Community 61 - "Path Injection Fix Change"
Cohesion: 0.25
Nodes (8): Decision: base dir = os.getcwd() (vs PROJECT_ROOT), resolve_safe_path() design, SonarCloud pythonsecurity:S8707 (path traversal), safe-path-resolution capability (proposal), resolve_safe_path() requirement (change spec), Tasks: fix-path-injection-ingest-news, OpenSpec spec-driven schema config, resolve_safe_path() canonical spec

### Community 62 - "Pipeline Checkpoint State"
Cohesion: 0.29
Nodes (4): Verifica se uma etapa já foi concluída., Marca uma etapa como concluída., Executa uma etapa verificando o checkpoint.          Returns:             bool:, Valida que step_name está na lista de etapas conhecidas.          Previne Cypher

### Community 63 - "Min-Max Score Normalization"
Cohesion: 0.29
Nodes (6): normalize_min_max(), Normaliza scores usando Min-Max scaling para [0, 1].      Usa min_ref e max_ref, Testes para normalizacao Min-Max, Testa se a normalizacao esta no intervalo [0, 1], Testa normalizacao com scores constantes, TestNormalizeMinMax

### Community 64 - "Migration Embedder Wrapper"
Cohesion: 0.33
Nodes (4): Embedder, Gera embedding para um único texto, Wrapper para geracao de embeddings usando OllamaEmbedder., Gera embeddings para uma lista de textos.         Usa OllamaEmbedder.embed_batch

### Community 65 - "Test Fake Embedder"
Cohesion: 0.33
Nodes (4): _FakeEmbedder, Embedder falso para testes.      Gera embeddings determinísticos baseados no has, Gera embedding determinístico para uma query., Gera embeddings determinísticos para uma lista de textos.

### Community 66 - "Hybrid Retrieval Docs"
Cohesion: 0.33
Nodes (6): HybridRetriever (vector + graph), RELATION_WEIGHTS Reranking Table, Hybrid alpha/beta weighting (DEFAULT_ALPHA=0.6, DEFAULT_BETA=0.4), hybrid_retrieve() function, SIMILAR_TO refactored to use Neo4j vector index (O(n^2) -> O(n*k)), neo4j-graphrag dependency

### Community 67 - "Embeddings Config"
Cohesion: 0.40
Nodes (5): EmbeddingsConfig, get_embeddings_config(), Configuração de Embeddings via variáveis de ambiente., Cria config lendo do ambiente., Retorna configuração de embeddings (cacheado) - lê do ambiente.

### Community 68 - "Migrate OpenSearch Package"
Cohesion: 0.47
Nodes (3): Configuracoes do pacote migrate_opensearch.  Fornece todas as constantes de conf, Pacote migrate_opensearch — extracao de dados do OpenSearch leg20.  Fornece:, Cliente OpenSearch para extracao de dados do indice leg20.  Fornece a classe Ope

### Community 69 - "Codacy Quality Config"
Cohesion: 0.60
Nodes (5): Codacy CLI Configuration, Codacy Languages Tool Config, Codacy Semgrep Security Rules, Codacy code quality and security platform, Shadow AI Detection ruleset

### Community 70 - "Repopulate Embedder Wrapper"
Cohesion: 0.40
Nodes (3): OllamaEmbedderWrapper, Wrapper para OllamaEmbedder com suporte a batch., Gera embeddings para uma lista de textos.          Args:             texts: List

### Community 71 - "Keyword LLM Factory"
Cohesion: 0.40
Nodes (5): get_embeddings(), get_keyword_llm(), Any, Cria instância do LLM para geração de keywords.      Usa KEYWORD_LLM_MODEL do en, Cria instância do Embeddings abstrato baseado na configuração.      Args:

### Community 72 - "Search Sources Enum"
Cohesion: 0.40
Nodes (3): Fontes de busca disponíveis no Legia GraphRAG.  Enum que define as fontes de dad, # TODO: Reabilitar quando houver dados de site, Testes para as funcoes de UI (src/ui.py)  Cobre _normalize_sources, _convert_gra

### Community 73 - "Migration Stats"
Cohesion: 0.50
Nodes (3): MigrationStats, Estatisticas da migracao OpenSearch -> Neo4j.  Fornece o dataclass MigrationStat, Estatisticas da migracao.

### Community 74 - "Relation Weights Tests"
Cohesion: 0.50
Nodes (3): Testes para pesos das relacoes, Testa pesos das relacoes (valores oficiais do schema), TestRelationWeights

## Knowledge Gaps
- **22 isolated node(s):** `AGENTS.md project instructions`, `graphify knowledge graph tool`, `Shadow AI Detection ruleset`, `Artigo Node Type`, `Chunk Node Type` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `OllamaEmbedder` connect `OllamaEmbedder Implementation` to `Enrichment Pipeline CLI`, `News Ingest & Constraints`, `Repopulate Normas Pipeline`, `Main CLI Entry`, `Migration Neo4j Writer`, `Query Command & Driver`, `Ementa Embeddings Script`, `Chunk/Tema Embeddings Generation`, `Repopulate Error Handling`, `Migration Pipeline Class`, `Repopulate Pipeline Methods`, `Embedding Cache`, `Adaptive Batch Sizing`, `Repopulate Check Result`, `Ementa Extraction Logic`, `Embeddings Factory`, `Tema Migration Helpers`, `Embeddings CLI Command`, `Migration Embedder Wrapper`, `Test Fake Embedder`, `Repopulate Embedder Wrapper`?**
  _High betweenness centrality (0.158) - this node is a cross-community bridge._
- **Why does `SearchSource` connect `Hybrid Search Config` to `Retrieval Chunk Extraction`, `Prompts Module Core`, `Search Sources Enum`, `UI Source Normalization Tests`, `Query Command & Driver`, `Gradio History Format Tests`, `legia_graphrag Core Module`, `Gradio History Conversion Tests`, `Gradio UI Launcher`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Why does `Neo4jWriter` connect `Migration Neo4j Writer` to `Migration Pipeline Class`, `OpenSearch Client`, `OllamaEmbedder Implementation`, `Repopulate Normas Pipeline`, `Adaptive Batch Sizing`, `Tema Migration Helpers`, `Migration Pipeline Run`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **Are the 18 inferred relationships involving `OllamaEmbedder` (e.g. with `OllamaEmbedderWrapper` and `ThroughputTracker`) actually correct?**
  _`OllamaEmbedder` has 18 INFERRED edges - model-reasoned connections that need verification._
- **Are the 12 inferred relationships involving `CheckpointManager` (e.g. with `Embedder` and `MigrationPipeline`) actually correct?**
  _`CheckpointManager` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Are the 3 inferred relationships involving `Neo4jWriter` (e.g. with `CheckpointManager` and `OllamaEmbedder`) actually correct?**
  _`Neo4jWriter` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Are the 3 inferred relationships involving `MigrationPipeline` (e.g. with `CheckpointManager` and `OllamaEmbedder`) actually correct?**
  _`MigrationPipeline` has 3 INFERRED edges - model-reasoned connections that need verification._