# Arquitetura GraphRAG Híbrido - Legia

## 1. Visão Geral

### Problema Atual
O sistema atual (`legia-graphrag`) utiliza **apenas recuperação vetorial** (`VectorRetriever`) para buscar chunks de normas legislativas. Embora o grafo seja construído durante a ingestão com os nós `Norma`, `Artigo`, `Tema`, `Orgao` e suas relações (`HAS_ARTIGO`, `REGULAMENTA`, `ALTERA`, `REVOGA`, `APLICA_A`), esse grafo **não é explorado durante consultas**.

### Solução Proposta
Implementar um **GraphRAG Híbrido** que combina:
1. **Recuperação Vetorial** - Busca semântica de chunks por similaridade
2. **Recuperação por Grafo** - Queries Cypher explícitas para relações estruturadas
3. **Reranking Híbrido** - Combinação ponderada dos resultados
4. **Contexto Enriquecido** - Envio de informações estruturadas + semânticas para a LLM

---

## 2. Diagrama do Fluxo de Dados Híbrido

```mermaid
flowchart TB
    subgraph Input["Entrada do Usuário"]
        query["Consulta em Linguagem Natural"]
    end

    subgraph HybridQuery["Query Híbrida"]
        vectorSearch["Busca Vetorial\n(VectorRetriever)"]
        graphSearch["Busca por Grafo\n(Cypher Queries)"]
    end

    subgraph VectorPipeline["Pipeline Vetorial"]
        v_embed["Embedding da Consulta\n(BAAI/bge-m3)"]
        v_index["Consulta ao Índice Vetorial\n(legia - 1536 dim)"]
        v_results["Top-K Chunks\n(score de similaridade)"]
    end

    subgraph GraphPipeline["Pipeline de Grafo"]
        g_entity["Extração de Entidades\n(Norma, Artigo, Tema, Orgao)"]
        g_cypher["Execução de Queries Cypher"]
        g_results["Subgrafo Relevante\n(nós + relações)"]
    end

    subgraph Reranking["Reranking Híbrido"]
        normalize["Normalização de Scores"]
        combine["Combinação Ponderada"]
        deduplicate["Deduplicação"]
        final["Top-K Final\n(contexto enriquecido)"]
    end

    subgraph Generation["Geração de Resposta"]
        context["Contexto Combinado\n(vetorial + grafo)"]
        llm["LLM\n(qwen/qwen3.6-plus)"]
        answer["Resposta Final\ncom referências"]
    end

    query --> HybridQuery
    HybridQuery --> vectorSearch
    HybridQuery --> graphSearch
    
    vectorSearch --> v_embed
    v_embed --> v_index
    v_index --> v_results
    
    graphSearch --> g_entity
    g_entity --> g_cypher
    g_cypher --> g_results
    
    v_results --> normalize
    g_results --> normalize
    normalize --> combine
    combine --> deduplicate
    deduplicate --> final
    
    final --> context
    context --> llm
    llm --> answer

    classDef input fill:#4a90d9,stroke:#2c5f9e,color:#fff
    classDef process fill:#6a8ece,stroke:#4a7ab8,color:#fff
    classDef output fill:#90b4e4,stroke:#6a8ece,color:#fff

    class query input
    class vectorSearch,graphSearch,Reranking,Generation process
    class answer output
```

---

## 3. Especificação das Queries Cypher

### 3.1. Schema do Grafo Existente

```
Nodes:
  - Norma {id_norma, tipo, data, orgao, full_text}
  - Artigo {numero, texto}
  - Tema {nome}
  - Orgao {nome}

Relationships:
  - (Norma)-[:HAS_ARTIGO]->(Artigo)
  - (Tema)-[:REGULAMENTA]->(Norma)
  - (Norma)-[:ALTERA]->(Norma)
  - (Norma)-[:REVOGA]->(Norma)
  - (Norma)-[:APLICA_A]->(Orgao)
```

### 3.2. Queries Cypher Essenciais

#### Query 1: Rastreamento de Artigos
**Objetivo:** Dado um artigo mencionado na consulta, encontrar todas as normas que o contêm.

```cypher
MATCH (a:Artigo {numero: $artigo})-[:HAS_ARTIGO]-(n:Norma)
RETURN n, a
```

#### Query 2: Normas Regulamentadas por Tema
**Objetivo:** Encontrar todas as normas regulamentadas por um tema específico.

```cypher
MATCH (t:Tema)-[:REGULAMENTA]-(n:Norma)
WHERE t.nome =~ $tema_pattern
RETURN n, t
```

#### Query 3: Normas Relacionadas (Alteração/Revogação)
**Objetivo:** Dada uma norma, encontrar normas que a alteram ou revogam.

```cypher
MATCH (n:Norma {id_norma: $norma_id})
MATCH (n)-[:ALTERA|REVOGA]-(other:Norma)
RETURN n, other
```

#### Query 4: Órgãos Aplicadores
**Objetivo:** Dada uma norma, encontrar os órgãos que a aplicam.

```cypher
MATCH (n:Norma {id_norma: $norma_id})-[:APLICA_A]-(o:Orgao)
RETURN n, o
```

#### Query 5: Caminho Completo (Artigo → Norma → Tema → Orgão)
**Objetivo:** Recuperar o contexto completo de um artigo.

```cypher
MATCH path = (a:Artigo {numero: $artigo})-[:HAS_ARTIGO]-(n:Norma)
                         -[:REGULAMENTA]-(t:Tema)
                         -[:APLICA_A]-(o:Orgao)
RETURN path
```

#### Query 6: Grafo Expandido a Partir de Keywords
**Objetivo:** Buscar por keywords e expandir o grafo por 2 hops.

```cypher
MATCH (node)
WHERE node.name =~ $keyword_pattern OR node.id_norma =~ $keyword_pattern
MATCH path = (node)-[*1..2]-(other)
RETURN DISTINCT path
```

### 3.3. Função Python para Execução de Queries

```python
def execute_cypher_queries(driver, query_text: str, entities: List[str]) -> Dict[str, Any]:
    """
    Executa queries Cypher baseadas em entidades extraídas.
    
    Args:
        driver: Driver do Neo4J
        query_text: Texto da consulta original
        entities: Lista de entidades extraídas (normas, artigos, temas, orgaos)
    
    Returns:
        Dict com os resultados de cada query
    """
    results = {
        "article_connections": [],
        "theme_norms": [],
        "related_norms": [],
        "applying_organs": [],
        "full_paths": [],
        "expanded_graph": []
    }
    
    # Para cada entidade extraída, executa queries relevantes
    for entity in entities:
        # Tenta identificar o tipo da entidade
        entity_type = identify_entity_type(driver, entity)
        
        if entity_type == "Artigo":
            results["article_connections"] = execute_query(
                driver, 
                "MATCH (a:Artigo {numero: $artigo})-[:HAS_ARTIGO]-(n:Norma) RETURN n, a",
                {"artigo": entity}
            )
        
        elif entity_type == "Norma":
            results["related_norms"] = execute_query(
                driver,
                "MATCH (n:Norma {id_norma: $norma_id}) MATCH (n)-[:ALTERA|REVOGA]-(other:Norma) RETURN n, other",
                {"norma_id": entity}
            )
            results["applying_organs"] = execute_query(
                driver,
                "MATCH (n:Norma {id_norma: $norma_id})-[:APLICA_A]-(o:Orgao) RETURN n, o",
                {"norma_id": entity}
            )
        
        elif entity_type == "Tema":
            results["theme_norms"] = execute_query(
                driver,
                "MATCH (t:Tema)-[:REGULAMENTA]-(n:Norma) WHERE t.nome =~ $tema_pattern RETURN n, t",
                {"tema_pattern": f".*{entity}.*"}
            )
    
    return results
```

---

## 4. Estratégia de Reranking Híbrido

### 4.1. Abordagem de Combinação

```
Score Híbrido = α * Score_Vetorial + β * Score_Grafo
```

| Parâmetro | Valor Sugerido | Justificativa |
|-----------|----------------|---------------|
| α (alpha) | 0.6 | Peso da busca vetorial (semântica) |
| β (beta) | 0.4 | Peso da busca por grafo (estrutura) |
| k (top_k) | 5-10 | Número final de resultados |

### 4.2. Normalização de Scores

```python
def normalize_scores(vector_scores: Dict[str, float], graph_scores: Dict[str, float]) -> Tuple[List[Dict], List[Dict]]:
    """
    Normaliza scores vetoriais e graph para [0, 1] usando Min-Max.
    
    Args:
        vector_scores: Dict de {chunk_id: score}
        graph_scores: Dict de {chunk_id: score}
    
    Returns:
        Tuple de (vector_normalized, graph_normalized)
    """
    if not vector_scores or not graph_scores:
        return vector_scores, graph_scores
    
    # Min-Max normalization
    v_min, v_max = min(vector_scores.values()), max(vector_scores.values())
    g_min, g_max = min(graph_scores.values()), max(graph_scores.values())
    
    v_range = v_max - v_min if v_max != v_min else 1
    g_range = g_max - g_min if g_max != g_min else 1
    
    v_normalized = {(k, (v - v_min) / v_range) for k, v in vector_scores.items()}
    g_normalized = {(k, (v - g_min) / g_range) for k, v in graph_scores.items()}
    
    return v_normalized, g_normalized
```

### 4.3. Score do Grafo

O score do grafo será baseado em:

1. **Grau de Conexão** - Número de relações diretas com entidades da consulta
2. **Profundidade** - Quanto mais "central" o nó no grafo, maior o score
3. **Tipo de Relação** - Diferentes relações têm pesos diferentes:
   - `HAS_ARTIGO` = 1.0 (relação direta)
   - `REGULAMENTA` = 0.8 (relação temática)
   - `ALTERA` = 0.6 (relação de modificação)
   - `REVOGA` = 0.5 (relação de revogação)
   - `APLICA_A` = 0.7 (relação de aplicação)

```python
def calculate_graph_score(node, relationships: List[Dict]) -> float:
    """
    Calcula score baseado em relações do nó.
    
    Args:
        node: O nó do grafo
        relationships: Lista de relações do nó
    
    Returns:
        Score normalizado [0, 1]
    """
    WEIGHTS = {
        "HAS_ARTIGO": 1.0,
        "REGULAMENTA": 0.8,
        "ALTERA": 0.6,
        "REVOGA": 0.5,
        "APLICA_A": 0.7
    }
    
    score = 0
    for rel in relationships:
        rel_type = rel.get("type", "")
        score += WEIGHTS.get(rel_type, 0.3)
    
    # Normaliza pelo número máximo possível de relações
    max_possible = len(WEIGHTS) * max_weight
    return min(score / max_possible, 1.0) if max_possible > 0 else 0
```

### 4.4. Deduplicação

Como chunks podem aparecer em ambos os resultados (vetorial e grafo), é necessário deduplicar:

```python
def deduplicate_results(vector_results: List[Dict], graph_results: List[Dict], top_k: int) -> List[Dict]:
    """
    Combina e deduplica resultados.
    
    Prioriza:
    1. Itens que aparecem em AMBOS os resultados (score híbrido)
    2. Itens que aparecem apenas no vetor
    3. Itens que aparecem apenas no grafo
    """
    combined = {}
    
    # Processa resultados vetoriais
    for item in vector_results:
        item_id = item["id"]
        combined[item_id] = {
            "item": item,
            "vector_score": item["score"],
            "graph_score": 0.0,
            "source": "vector"
        }
    
    # Processa resultados do grafo
    for item in graph_results:
        item_id = item["id"]
        if item_id in combined:
            combined[item_id]["graph_score"] = item["score"]
            combined[item_id]["source"] = "both"
        else:
            combined[item_id] = {
                "item": item,
                "vector_score": 0.0,
                "graph_score": item["score"],
                "source": "graph"
            }
    
    # Calcula score híbrido e ordena
    for item_id, data in combined.items():
        data["hybrid_score"] = ALPHA * data["vector_score"] + BETA * data["graph_score"]
    
    # Retorna top_k
    sorted_items = sorted(combined.values(), key=lambda x: x["hybrid_score"], reverse=True)
    return [item["item"] for item in sorted_items[:top_k]]
```

---

## 5. Função `query_hybrid_graphrag`

### 5.1. Assinatura e Documentação

```python
def query_hybrid_graphrag(pergunta: str, top_k: int = 5, alpha: float = 0.6, beta: float = 0.4) -> str:
    """
    Query híbrida no GraphRAG - combina recuperação vetorial e por grafo.
    
    Args:
        pergunta: A pergunta para buscar no GraphRAG.
        top_k: Número de resultados a retornar.
        alpha: Peso da busca vetorial (padrão: 0.6).
        beta: Peso da busca por grafo (padrão: 0.4).
    
    Returns:
        String com a resposta formatada, incluindo contexto vetorial,
        contexto de grafo e resposta da LLM.
    
    Example:
        >>> result = query_hybrid_graphrag("Quais normas regulamentam pos-graduacao?", top_k=5)
        >>> print(result)
    """
```

### 5.2. Fluxo da Função

```python
def query_hybrid_graphrag(pergunta: str, top_k: int = 5, alpha: float = 0.6, beta: float = 0.4) -> str:
    """Query híbrida - Vector + Graph RAG."""
    
    # 1. Setup
    setup_openrouter_env()
    driver = setup_neo4j_connection()
    llm = OpenAILLM(model_name="qwen/qwen3.6-plus", api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_API_URL)
    embedder = OpenRouterEmbedder(model_name=EMBEDDING_MODEL)
    
    # 2. Busca Vetorial (mantém o atual)
    vector_retriever = VectorRetriever(driver, VECTOR_INDEX_NAME, embedder)
    vector_result = vector_retriever.retrieve(query_text=pergunta, top_k=top_k * 2)  # *2 para ter margem
    vector_chunks = format_context_items(vector_result)
    
    # 3. Busca por Grafo (novo)
    entities = extract_entities(pergunta)  # Usa LLM ou heurística
    graph_results = execute_cypher_queries(driver, pergunta, entities)
    graph_chunks = extract_chunks_from_graph(graph_results)
    
    # 4. Reranking Híbrido
    combined = rerank_hybrid(vector_chunks, graph_chunks, alpha, beta, top_k)
    
    # 5. Geração de Resposta
    rag = GraphRAG(retriever=vector_retriever, llm=llm)
    result = rag.search(query_text=pergunta, retriever_config={"top_k": top_k}, return_context=True)
    
    # 6. Formatação Final
    resposta = format_hybrid_response(result, combined, vector_chunks, graph_chunks)
    return resposta
```

---

## 6. Plano de Implementação

### Fase 1: Fundações (Backend)

- [ ] **6.1.1** Criar arquivo `hybrid_retriever.py` com:
  - Função `execute_cypher_queries()`
  - Função `extract_entities()` (heurística + LLM)
  - Função `identify_entity_type()` (verifica tipo no Neo4J)
  - Função `calculate_graph_score()`

- [ ] **6.1.2** Implementar `rerank_hybrid()` em `hybrid_retriever.py`:
  - Normalização Min-Max
  - Combinação ponderada (α, β)
  - Deduplicação

### Fase 2: Integração

- [ ] **6.2.1** Implementar `query_hybrid_graphrag()` em `legia_graphrag.py`:
  - Assinatura compatível com `query_neo4j_graphrag()`
  - Chamada ao vector retriever
  - Chamada ao graph retriever
  - Reranking e formatação

- [ ] **6.2.2** Criar `format_hybrid_response()` para incluir:
  - Contexto vetorial
  - Contexto de grafo (relações, caminhos)
  - Resposta da LLM
  - Referências cruzadas

### Fase 3: Interface

- [ ] **6.3.1** Atualizar `teste-gradio.py`:
  - Adicionar toggle "Modo Híbrido"
  - Adicionar sliders para α e β
  - Atualizar função de busca

- [ ] **6.3.2** Adicionar exemplos de consulta híbrida:
  - "Quais normas alteram a norma X?"
  - "Mostre todas as relações entre normas de pos-graduacao"
  - "Qual o caminho entre tema X e norma Y?"

### Fase 4: Testes

- [ ] **6.4.1** Criar `test_hybrid_retriever.py`:
  - Testar queries Cypher individuais
  - Testar reranking
  - Testar deduplicação

- [ ] **6.4.2** Testes end-to-end:
  - Comparar resultados vetorial vs híbrido
  - Verificar qualidade das respostas
  - Medir latência

---

## 7. Interface Sugerida

### 7.1. API (legia_graphrag.py)

```python
# API existente (mantida para compatibilidade)
def query_neo4j_graphrag(pergunta: str, top_k: int = 5) -> str

# Nova API híbrida
def query_hybrid_graphrag(
    pergunta: str, 
    top_k: int = 5, 
    alpha: float = 0.6, 
    beta: float = 0.4,
    include_graph_context: bool = True
) -> str
```

### 7.2. Gradio (teste-gradio.py)

```python
def hybrid_search(query: str, top_k: int = 5, alpha: float = 0.6, beta: float = 0.4, use_hybrid: bool = False):
    """
    Função de busca híbrida para Gradio.
    
    Args:
        query: Consulta do usuário
        top_k: Número de resultados
        alpha: Peso vetorial
        beta: Peso grafo
        use_hybrid: Usar modo híbrido (True) ou apenas vetorial (False)
    
    Returns:
        String com resposta formatada
    """
    if use_hybrid:
        result = query_hybrid_graphrag(query, top_k, alpha, beta)
    else:
        result = query_neo4j_graphrag(query, top_k)
    return result
```

### 7.3. UI Elements Sugeridos

```python
with gr.Row():
    with gr.Column():
        use_hybrid = gr.Checkbox(label="🔗 Modo Híbrido (Vector + Graph)", value=False)
    
    with gr.Column():
        alpha_slider = gr.Slider(minimum=0.0, maximum=1.0, value=0.6, step=0.1, label="Peso Vetorial (α)")
        beta_slider = gr.Slider(minimum=0.0, maximum=1.0, value=0.4, step=0.1, label="Peso Grafo (β)")
```

---

## 8. Exemplos de Queries e Resultados Esperados

### Exemplo 1: "Quais normas regulamentam pos-graduacao?"

| Fonte | Resultado Esperado |
|-------|-------------------|
| Vetorial | Chunks contendo "pos-graduacao" por similaridade |
| Grafo | Nós `Tema` com nome "pos-graduacao" → relações `REGULAMENTA` → Nós `Norma` |
| Híbrido | Combinação dos dois, com normas regulamentadas tendo score mais alto |

### Exemplo 2: "Mostre as normas que alteram a norma 1234"

| Fonte | Resultado Esperado |
|-------|-------------------|
| Vetorial | Chunks mencionando "1234" e "altera" |
| Grafo | `Norma{id_norma: "1234"}` → relações `ALTERA` → Normas relacionadas |
| Híbrido | Grafo tem vantagem aqui (relação explícita) |

### Exemplo 3: "Contexto do artigo 5 da norma 5728"

| Fonte | Resultado Esperado |
|-------|-------------------|
| Vetorial | Chunks contendo "artigo 5" e "5728" |
| Grafo | `Artigo{numero: "5"}` ← `HAS_ARTIGO` ← `Norma{id_norma: "5728"}` |
| Híbrido | Grafo fornece estrutura exata, vetor fornece contexto textual |

---

## 9. Considerações Técnicas

### 9.1. Performance

- **Latência:** Busca por grafo adiciona overhead, mas queries Cypher bem indexadas são rápidas
- **Indexação:** Garantir que índices Neo4J existam para `Norma.id_norma`, `Artigo.numero`, `Tema.nome`
- **Cache:** Considerar cache de resultados de queries Cypher frequentes

### 9.2. Escalabilidade

- **Grafo grande:** Usar `LIMIT` nas queries Cypher para evitar resultados excessivos
- **Concorrência:** Cada query é independente (vetorial + grafo), pode ser paralelizada

### 9.3. Manutenção

- **Configuração:** α e β devem ser configuráveis via `.env`
- **Logging:** Registrar scores de cada fonte para debugging
- **Fallback:** Se grafo falhar, retornar apenas resultado vetorial

---

## 10. Resumo do Plano

| Etapa | Arquivos Alterados | Tempo Estimado |
|-------|-------------------|----------------|
| Fase 1: Fundações | `hybrid_retriever.py` (novo) | 2-3 horas |
| Fase 2: Integração | `legia_graphrag.py` | 1-2 horas |
| Fase 3: Interface | `teste-gradio.py` | 1 hora |
| Fase 4: Testes | `test_hybrid_retriever.py` (novo) | 1-2 horas |

**Total:** ~5-8 horas de implementação
