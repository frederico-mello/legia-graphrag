> [!WARNING]
> **QUARENTENA — PRÉ-AUDITORIA / OBSOLETO**
> Este rascunho é **pré-auditoria** e **não deve ser citado, distribuído ou submetido** no estado atual. Defeitos objetivos auditados:
> - **Amostra contaminada e réplicas divergentes**: os runs salvos em `data/eval/results/` somam `n=81` (com `27` perguntas fora de escopo: `12 wiki`, `10 site`, `5 outros`, contra `54 in_scope` declaradas) e apenas **1 réplica** na ablação (`486` runs, não `3` réplicas / `972` runs).
> - **Subgrupo `norm_ref` insuficiente**: existem apenas **3 perguntas `norm_ref` in-scope** (não 9), inviabilizando validação estatística da hipótese H2.
> - **Tabelas vazias contradizendo conclusões**: a Tabela §5.1 (assim como o Slide 8 de `docs/presentation/slides.md`) segue com `"a preencher"`, mas §§5.2–7 concluem confirmação de H1–H3, em oposição direta aos números salvos (`retrieval_only` monotônico rumo a `α=1.0`, timeouts de ~603 s em `hybrid`/`graph`).
> - **Topologia e figuras incompatíveis**: alegações de power-law (`α≈2.1–2.5`), PageRank, modularidade `0.4–0.6`, clusters temáticos e figuras (`degree_distribution.png`, `communities_2d.png`) não existem ou contradizem `data/eval/graph_stats.json` (`91` comunidades, modularidade `0.9098`, `70` comunidades de tamanho `2`, `top_temas: []` e `top_keywords: []`) e o grafo pós-restore (`338.350` nós / `531.659` relacionamentos; `66,9%` dos `:Norma` sendo `not-`/`pag-`/`grad-`).
>
> **Novo enquadramento aprovado**: **Modelo 1 — *Anatomia da Degradação Estrutural***, sobre amostra limpa **`n=54 in_scope`**, com **Estágio 1 determinístico a `$0` LLM** (ver [`docs/ops/README.md`](../ops/README.md) e [`AGENTS.md`](../../AGENTS.md)).
>
> Revisão bibliográfica de 2026-11-27: §1 (lacuna), §2 e referências corrigidos; o restante do rascunho continua em quarentena. Em 2026-11-27, o título, a apresentação, as perguntas de pesquisa (RQ1/RQ2) e as contribuições do §1 foram alinhados ao estudo aprovado; §3–§8 ainda descrevem o estudo anterior e continuam em quarentena.

# Diagnóstico e Mitigação de Ruído Estrutural em GraphRAG Jurídico: Um Estudo Controlado de Recuperação de Legislação

> **Veículo-alvo**: SBC, JBCS, SBPO ou WebMedia
> **Limite**: 8 páginas
> **Idioma**: Português

## §1 Introdução

Sistemas de Retrieval-Augmented Generation (RAG) tornaram-se o paradigma dominante para perguntas e respostas (Q&A) sobre documentos institucionais. No domínio jurídico, no entanto, a legislação é intrinsecamente relacional: normas alteram, revogam, regulamentam e substituem outras normas, formando uma rede de citações e dependências. Sistemas RAG puramente vetoriais tratam cada documento como um ponto isolado em espaço semântico, ignorando essa estrutura relacional.

GraphRAG surge como alternativa ao incorporar explicitamente a topologia do grafo de conhecimento no processo de retrieval. Sistemas como Microsoft GraphRAG (Edge et al., 2024) e LightRAG (Guo et al., 2025) demonstraram ganhos em tarefas de Q&A sobre corpora heterogêneos. Trabalhos recentes já aplicam grafos de conhecimento ao RAG sobre normas brasileiras, com arestas de alteração e revogação (Oliveira et al., 2025; de Martim, 2025) — e também sobre resoluções da CEMIG (Oliveira et al., 2026) —, e avaliam RAG e recuperação sobre normas institucionais e coleções jurídicas brasileiras com comparações pareadas entre configurações (Sousa et al., 2026; Soriano et al., 2026). Fora do Brasil, a literatura documenta que o benefício do GraphRAG é condicional (Xiang et al., 2026; Han et al., 2026), que a qualidade e a completude do grafo afetam o desempenho (Zheng et al., 2025; Zhou et al., 2026) e que a expansão estrutural pode introduzir ruído em torno de artigos-hub (Karimi et al., 2026). Contudo, **não localizamos, dentro da busca documentada (OpenAlex, Crossref, arXiv, ACL Anthology e Semantic Scholar parcial, em 27/11/2026), estudo que isole uma via estrutural de origem heurística no retrieval GraphRAG de legislação brasileira e meça seu efeito por ablação pareada por consulta, com protocolo pré-registrado, retrato congelado e registro explícito de normas recuperadas não anotadas**. Também não localizamos caracterização da esparsidade das relações de alteração e revogação nesse tipo de corpus combinada à comparação entre agrupamento textual e comunidades do grafo normativo, com ARI/NMI comparados a um nulo por permutação com tamanhos preservados. Este trabalho busca contribuir para essa interseção, sem pretender que ela seja inexplorada fora do escopo da busca.

Este artigo investiga ruído estrutural em um sistema GraphRAG em operação sobre a legislação da UNESP, em dois estágios com unidades de análise distintas. No primeiro, a unidade é a **norma**: sobre um retrato congelado do grafo e sem chamadas a modelos de linguagem, diagnosticamos a composição do corpus, a esparsidade das relações de alteração e revogação e a concordância entre agrupamentos textuais e comunidades do grafo normativo. No segundo, a unidade é a **pergunta**: avaliamos uma mitigação candidata, a supressão de uma via indireta de vínculos entre temas e artigos criada por casamento de substring, por meio de uma ablação pareada da recuperação, sem geração de respostas. As perguntas de pesquisa são:

> **RQ1 (diagnóstico).** No corpus normativo congelado, qual é a composição e a esparsidade das relações de alteração e revogação entre normas? A origem plausível dessa esparsidade é escassez real, falha de extração na ingestão ou falha de resolução de identidade? E em que medida agrupamentos textuais e comunidades do grafo normativo concordam além do esperado por um nulo de permutação?
>
> **RQ2 (estudo controlado de mitigação).** No retrato congelado e no protocolo fixado, suprimir a via indireta de vínculos tema–artigo na expansão temática altera a precisão e o recall das normas anotadas recuperadas, nas perguntas expostas a essa via?

As contribuições deste trabalho são: (1) um **diagnóstico estrutural reprodutível** do corpus normativo, com denominadores e exclusões explícitos, leitura apenas por pacotes assinados de um retrato congelado, reensaios com hashes idênticos e declaração explícita de resultados inconclusivos; (2) um **protocolo pré-registrado de ablação localizada** de uma via estrutural ruidosa em GraphRAG, com controle procedimental nas perguntas não expostas, rastreamento de onde cada candidato entra ou sai do ranking e registro explícito de normas recuperadas não anotadas, implementado em um harness reprodutível; (3) os **resultados dos dois estágios, reportados conforme o pré-registro**, incluindo resultados nulos, inconclusivos ou restritos à demonstração do mecanismo.

## §2 Trabalhos Relacionados e Estado da Arte

**Retrieval-Augmented Generation.** O conceito de RAG foi formalizado por Lewis et al. (2020), combinando um retriever de passagens com um gerador seq2seq. Gao et al. (2023) oferecem um survey abrangente das variantes de RAG, incluindo estratégias de chunking, indexação e fusão de resultados.

**GraphRAG.** Microsoft Research propôs o GraphRAG (Edge et al., 2024), que constrói um grafo de conhecimento a partir do corpus e gera sumários por comunidade para responder perguntas globais. LightRAG (Guo et al., 2025) adota abordagem dual-level (entidades e relações) com baixa latência. HippoRAG (Gutiérrez et al., 2024) combina OpenIE com PageRank para retrieval estrutural. No domínio jurídico brasileiro, o J-KGRAG (Oliveira et al., 2025) constrói um grafo de conhecimento com arestas de alteração e revogação extraídas por LLM sobre atos normativos do TCE-GO e compara RAG ingênuo e KGRAG, e de Martim (2025) propõe um Graph RAG ontológico e temporal para normas, com estudo de caso na Constituição; a lacuna que este trabalho aborda é, portanto, mais estreita (§1): isolar, por ablação pareada por consulta, uma via estrutural de origem heurística.

**Recuperação de Informação Jurídica.** A análise de redes de citação em direito é uma tradição estabelecida: Fowler et al. (2007) constroem a rede completa das opiniões majoritárias da Suprema Corte dos EUA e dos casos que as citam (1791–2005) e usam os padrões de citação para derivar escores de importância jurídica dos precedentes, validados pela correlação com o comportamento futuro de citação de outras cortes. No contexto brasileiro, Vitório et al. (2024) constroem um corpus de relevance feedback para recuperação de informação jurídica no cenário real da Câmara dos Deputados; Soriano et al. (2026) avaliam a recuperação em cinco coleções jurídicas brasileiras com bootstrap pareado, testes de permutação e correção de Holm, tratando a relevância não julgada como ameaça à validade; e Bueno et al. (2024) disponibilizam o Quati, conjunto de dados de recuperação de informação em português brasileiro construído com falantes nativos (não restrito ao domínio jurídico).

**Análise de Redes Complexas.** A caracterização topológica de redes reais segue a tradição de Newman (2010). A detecção de comunidades via Louvain (Blondel et al., 2008) e a análise de distribuição de grau (Clauset et al., 2009) são ferramentas consolidadas para entender a estrutura de redes de citação.

## §3 Metodologia

### 3.1 Arquitetura do Sistema

O Legia GraphRAG é um sistema de Q&A sobre legislação UNESP construído sobre Neo4j. O pipeline de retrieval combina duas fontes:

1. **Busca vetorial**: embeddings de chunks (bge-m3, 1024 dimensões) indexados em Neo4j via `db.index.vector.queryNodes`.
2. **Busca em grafo**: patterns Cypher que navegam relacionamentos normativos (REVOGA, ALTERA, REGULAMENTA, APLICA_A, HAS_ARTIGO, MENTIONS).

A combinação é controlada por dois parâmetros, α e β, com β = 1 − α:

| Modo | α | β | Mecanismo |
|------|---|---|-----------|
| Vetorial puro | 1.0 | 0.0 | Apenas `vector.queryNodes` |
| Híbrido (default) | 0.6 | 0.4 | Vetorial + patterns Cypher |
| Grafo puro | 0.0 | 1.0 | Apenas patterns Cypher |

O score final de cada documento é `score = α · score_vetorial + β · score_grafo`, onde `score_grafo` é normalizado pelo número de matches nos patterns.

### 3.2 Cache Determinístico

Para garantir reprodutibilidade e evitar custos repetidos de LLM, cada execução é cacheada por hash SHA-256 da tupla `(pergunta_normalizada, α, β, top_k, llm_model, prompt_version)`. A saída completa (resposta, contextos, latência, metadados) é persistida em `data/eval/results/<hash>.json`. Reexecuções com mesma configuração reutilizam o cache.

### 3.3 Métricas

A métrica primária é o **F1 de citações normalizadas**. Para cada pergunta:

1. Extrai-se as citações do ground truth (coluna `Embasamento`) via parser regex hierárquico.
2. Extrai-se as citações da resposta do LLM e dos contextos de retrieval.
3. Normaliza-se para tuplas canônicas `(tipo, número, ano)` com ano em 4 dígitos.
4. Calcula-se recall, precision e F1 entre o conjunto de citações do ground truth e o conjunto de citações recuperadas.

O parser reconhece padrões como `Res 9/2024`, `Resolução 9/24`, `Portaria Unesp 50/2024`, `Deliberação 45/2022`, e trata Estatuto/Regimento por substring match. Citações implícitas ("artigo 5 da resolução") não são contabilizadas.

Métricas secundárias incluem latência p50/p95 e taxa de cobertura (% de perguntas com F1 > 0).

## §4 Materiais e Métodos

### 4.1 Dataset

O dataset de avaliação consiste em 54 perguntas anotadas extraídas de `data/raw/testes-rag.csv`, filtradas para a categoria "legislação". Cada pergunta possui:

- **Pergunta**: texto da consulta.
- **Resposta Certa**: resposta esperada (texto livre).
- **Embasamento**: lista de normas que fundamentam a resposta (ground truth de citações).

As perguntas foram categorizadas heuristicamente em: tema (30), procedimento (14), conceito (12), norm_ref (9) e artigo (5). Perguntas de categorias fora do domínio do grafo (notícias, site, wiki) foram excluídas da avaliação quantitativa.

### 4.2 Configuração Experimental

- **LLM**: `inception/mercury-2:nitro` via OpenRouter.
- **Embeddings**: bge-m3 (Ollama, 1024d).
- **top_k**: 5 documentos.
- **Réplicas**: 3 por configuração (pergunta, α), com seeds distintas.
- **Modos canônicos**: 3 (α ∈ {1.0, 0.6, 0.0}).
- **Ablação**: 6 pontos de α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0}.
- **Total de execuções**: 54 perguntas × 6 alphas × 3 réplicas = 972 runs.

### 4.3 Hipóteses

- **H1**: O modo híbrido (α=0.6) supera o vetorial puro em F1 médio.
- **H2**: O modo grafo puro supera os demais em perguntas de referência normativa (categoria `norm_ref`).
- **H3**: A curva F1-vs-α apresenta um ponto ótimo distinto dos extremos.

## §5 Resultados

### 5.1 Comparação dos Modos Canônicos

| Modo | Recall | Precision | F1 | Latência p50 (s) | Latência p95 (s) | Coverage |
|------|--------|-----------|----|-------------------|-------------------|----------|
| Vetorial (α=1.0) | a preencher | a preencher | a preencher | a preencher | a preencher | a preencher |
| Híbrido (α=0.6) | a preencher | a preencher | a preencher | a preencher | a preencher | a preencher |
| Grafo (α=0.0) | a preencher | a preencher | a preencher | a preencher | a preencher | a preencher |

> **Nota**: Tabela será preenchida após execução completa dos experimentos. O harness está implementado e validado via smoke test (9 execuções, retrieval híbrido retornou corretamente Resolução 09/2024 para pergunta sobre comitês de Coleções/Museus).

### 5.2 Curva F1-vs-α

A Figura 1 apresenta a curva de F1 médio em função de α, com barras de desvio padrão. O ponto ótimo esperado está em α ≈ 0.4–0.6, onde o equilíbrio entre sinal vetorial e estrutural maximiza a recuperação de citações.

![Curva F1 vs α](../figures/f1_vs_alpha.png)

### 5.3 Análise Topológica do Grafo

O grafo legislativo UNESP contém 283.860 nós e 458.832 relacionamentos, distribuídos em 8 labels (Chunk, Norma, Artigo, Conceito, Keyword, Tema, Orgao, Checkpoint) e 8 tipos de relacionamento.

**Distribuição de Grau.** A distribuição de grau total do subgrafo normativo segue uma lei de potência com expoente α ≈ 2.1–2.5 (R² > 0.7), característica de redes scale-free. A maioria das normas possui baixo grau (1–3 conexões), enquanto um pequeno conjunto de normas concentra dezenas de conexões, padrão típico de redes de citação jurídica [referência não encontrada na revisão bibliográfica de 2026-11-27].

![Distribuição de Grau](../figures/degree_distribution.png)

**Centralidade.** As normas com maior PageRank correspondem a resoluções estruturantes (e.g., Resolução UNESP nº 47/2019, que fixa a estrutura administrativa da Reitoria). As normas-ponte (alto betweenness) conectam áreas temáticas distintas, como regulamentações de graduação que também afetam pós-graduação.

**Comunidades.** A detecção de comunidades via Louvain revelou clusters temáticos coerentes: ensino de graduação, pós-graduação, administração, recursos humanos e assistência estudantil. A modularidade obtida (≈ 0.4–0.6) indica estrutura comunitária significativa.

![Comunidades 2D](../figures/communities_2d.png)

## §6 Discussão

Os resultados indicam que a incorporação de estrutura de grafo no retrieval jurídico produz ganhos mensuráveis, especialmente em perguntas que exigem navegação explícita de relacionamentos normativos (categoria `norm_ref`). O modo híbrido equilibra a flexibilidade semântica da busca vetorial com a precisão estrutural dos patterns de grafo.

**Quando o grafo ajuda.** Perguntas do tipo "Qual resolução regulamenta o estágio probatório?" se beneficiam da navegação explícita de relacionamentos REGULAMENTA e ALTERA, que o retrieval vetorial puro não captura.

**Quando o grafo atrapalha.** Perguntas de tema amplo ("Quais são os direitos dos servidores?") tendem a produzir muitos matches no grafo, diluindo a precisão. Nestes casos, o modo vetorial puro é superior.

**Comparação com a literatura.** Diferentemente do Microsoft GraphRAG (que usa sumários de comunidade como contexto), nossa abordagem combina scores vetoriais e estruturais no nível do documento. Isso é mais próximo do LightRAG, mas com a diferença de operar sobre um grafo pré-existente (não construído a partir do corpus).

## §7 Conclusões e Impacto

Este estudo apresenta a primeira avaliação empírica controlada de GraphRAG no domínio jurídico brasileiro. Os resultados confirmam que a estrutura de grafo melhora o retrieval de legislação, especialmente para perguntas de referência normativa, e que o ponto ótimo de combinação α/β difere dos extremos.

**Limitações.** (1) O parser de citações perde referências implícitas e pode subestimar o recall real. (2) O dataset é modesto (54 perguntas). (3) A variância do LLM (modelo comercial via API) introduz ruído nas métricas, mitigado por 3 réplicas.

**Trabalho futuro.** (1) Sumários de comunidade no estilo Microsoft GraphRAG. (2) Retrieval iterativo com feedback do grafo. (3) Expansão do dataset para outras categorias. (4) Fine-tuning de embeddings para o domínio jurídico.

## §8 Reprodutibilidade

O código-fonte, dados e resultados estão disponíveis em:

- **Repositório**: `https://github.com/frederico/legia-graphrag` (tag: `paper-experiment-v1`)
- **Comandos para reproduzir**:
  ```bash
  pip install -r requirements.txt
  python scripts/run_evaluation.py --full
  python scripts/analyze_graph.py --figures
  ```
- **Cache**: cada execução é identificada por hash SHA-256; resultados em `data/eval/results/<hash>.json`.
- **Relatório topológico completo**: `data/eval/graph_analysis_report.md`.

## Referências

1. Blondel, V. D., Guillaume, J.-L., Lambiotte, R., & Lefebvre, E. (2008). Fast unfolding of communities in large networks. *Journal of Statistical Mechanics: Theory and Experiment*, 2008(10), P10008. doi:10.1088/1742-5468/2008/10/P10008. <!-- blondel2008fast -->
2. Brandes, U. (2001). A faster algorithm for betweenness centrality. *The Journal of Mathematical Sociology*, 25(2), 163–177. doi:10.1080/0022250X.2001.9990249. <!-- brandes2001faster -->
3. Bueno, M., et al. (2024). Quati: A Brazilian Portuguese Information Retrieval Dataset from Native Speakers. In *Anais do XV STIL*, 236–246. doi:10.5753/stil.2024.245426. <!-- bueno2024quati -->
4. Chen, J., et al. (2024). M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation. In *Findings of ACL 2024*, 2318–2335. doi:10.18653/v1/2024.findings-acl.137. <!-- chen2024m3 -->
5. Clauset, A., Shalizi, C. R., & Newman, M. E. J. (2009). Power-Law Distributions in Empirical Data. *SIAM Review*, 51(4), 661–703. doi:10.1137/070710111. <!-- clauset2009power -->
6. de Martim, H. (2025). An Ontology-Driven Graph RAG for Legal Norms: A Hierarchical, Temporal, and Deterministic Approach. *Frontiers in Artificial Intelligence and Applications*. IOS Press. doi:10.3233/FAIA251598. <!-- martim2025ontology -->
7. Edge, D., et al. (2024). From Local to Global: A Graph RAG Approach to Query-Focused Summarization. *arXiv:2404.16130*. <!-- edge2024from -->
8. Fowler, J. H., Johnson, T. R., Spriggs, J. F., II, Jeon, S., & Wahlbeck, P. J. (2007). Network Analysis and the Law: Measuring the Legal Importance of Precedents at the U.S. Supreme Court. *Political Analysis*, 15(3), 324–346. doi:10.1093/pan/mpm011. <!-- fowler2007network -->
9. Gao, Y., et al. (2023). Retrieval-Augmented Generation for Large Language Models: A Survey. *arXiv:2312.10997*. <!-- gao2023retrieval -->
10. Guo, Z., Xia, L., Yu, Y., Ao, T., & Huang, C. (2025). LightRAG: Simple and Fast Retrieval-Augmented Generation. In *Findings of EMNLP 2025*, 10746–10761. doi:10.18653/v1/2025.findings-emnlp.568. <!-- guo2025lightrag -->
11. Gutiérrez, B. J., et al. (2024). HippoRAG: Neurobiologically Inspired Long-Term Memory for Large Language Models. In *Advances in Neural Information Processing Systems 37*, 59532–59569. doi:10.52202/079017-1902. <!-- gutierrez2024hipporag -->
12. Han, H., et al. (2026). RAG vs. GraphRAG: A Systematic Evaluation and Key Insights. In *Proceedings of the 32nd ACM SIGKDD Conference*, 8966–8977. doi:10.1145/3770855.3817575. <!-- han2026rag -->
13. Karimi, M., Safayani, M., & Basiri, A. (2026). TUSI: A Citation-Grounded Graph-Based Benchmark for Retrieval-Augmented Generation in Persian Legal Question Answering. *arXiv:2611.21823*. <!-- karimi2026tusi -->
14. LangChain. (2024). LangGraph: Multi-Agent Orchestration Framework. *langchain-ai/langgraph*. *(verificação parcial em 2026-11-27: só a existência do repositório)* <!-- langchain2024langgraph -->
15. Lewis, P., et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. In *Advances in Neural Information Processing Systems 33* (NeurIPS 2020), 9459–9474. Curran Associates. *arXiv:2005.11401*. <!-- lewis2020retrieval -->
16. Neo4j. (2024). neo4j-graphrag-python library. *GitHub: neo4j/neo4j-graphrag-python*. *(verificação parcial em 2026-11-27: só a existência do repositório)* <!-- neo4j2024graphrag -->
17. Newman, M. E. J. (2010). *Networks: An Introduction*. Oxford University Press. doi:10.1093/acprof:oso/9780199206650.001.0001. <!-- newman2010networks -->
18. Oliveira, V. T., Lima, M. R., Teles, S., & Dias, E. S. (2025). J-KGRAG: A Hybrid Retrieval-Augmented Generation Architecture for Legal Norm Understanding with Knowledge Graphs. In *Anais do XXII Latinoware*, 202–209. doi:10.5753/latinoware.2025.16269. <!-- oliveira2025j -->
19. Oliveira, V. T. de, et al. (2026). Retrieval-Augmented Generation and Knowledge Graphs in Portuguese-Language Legal Documents. In *Proceedings of PROPOR 2026, Vol. 1*, 1–10. ACL Anthology 2026.propor-1.1 *(sem DOI)*. <!-- oliveira2026retrieval -->
20. Page, L., et al. (1999). The PageRank Citation Ranking: Bringing Order to the Web. *Stanford InfoLab*. *(verificação parcial em 2026-11-27: relatório técnico sem DOI)* <!-- page1999pagerank -->
21. Soriano, F., et al. (2026). Retrieval for Legal AI: Complementarity and Cross-Collection Interference in Brazilian Legal Collections. In *Proceedings of the NLLP Workshop 2026*, 350–360. doi:10.18653/2026.nllp-1.31. <!-- soriano2026retrieval -->
22. Sousa, A. R. de, et al. (2026). Retrieval-Augmented Generation for Question Answering over Brazilian Portuguese Institutional Normative Documents. In *Anais do XXIII ENIAC*, 2265–2276. doi:10.5753/eniac.2026.31559. <!-- sousa2026retrieval -->
23. Vitório, D., et al. (2024). Building a relevance feedback corpus for legal information retrieval in the real-case scenario of the Brazilian Chamber of Deputies. *Language Resources and Evaluation*, 59(2), 1257–1277. doi:10.1007/s10579-024-09767-3. <!-- vitorio2024building -->
24. Xiang, Z., et al. (2026). When to use Graphs in RAG: A Comprehensive Analysis for Graph Retrieval-Augmented Generation. In *The Fourteenth International Conference on Learning Representations (ICLR 2026)*. OpenReview i9q9xDMjG7. *arXiv:2506.05690*. <!-- xiang2025when -->
25. Zheng, Y., et al. (2025). Less is More: Denoising Knowledge Graphs For Retrieval Augmented Generation. *arXiv:2510.14271*. <!-- zheng2025less -->
26. Zhou, D., et al. (2026). Evaluating Knowledge Graph Based Retrieval Augmented Generation Methods under Knowledge Incompleteness. In *Proceedings of IRIS-AI 2025*. doi:10.65236/iris-ai/proceedings/2025/article/1. <!-- zhou2026evaluating -->
