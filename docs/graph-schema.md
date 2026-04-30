# Schema do Grafo Neo4j - GraphRAG Legia

## 1. Visão Geral

Este documento define o schema completo do grafo Neo4j para o sistema GraphRAG de legislação da UNESP. O banco está vazio e receberá dados migrados do OpenSearch índice `leg20` com vetores de 1024 dimensões (modelo BAAI/bge-m3).

---

## 2. Diagrama do Schema

```mermaid
graph TB
    subgraph CoreNodes["Nós Principais"]
        Norma["Norma<br/>id_norma, tipo, data, ementa, full_text"]
        Artigo["Artigo<br/>numero, texto, titulo"]
        Tema["Tema<br/>nome, descricao"]
        Orgao["Orgao<br/>nome, tipo, sigla"]
        Chunk["Chunk<br/>id, content, embedding, split"]
        Document["Document<br/>idDocumento, titulo, texto"]
    end

    subgraph SemanticNodes["Nós Semânticos"]
        Conceito["Conceito<br/>nome, definicao, embedding"]
        Keyword["Keyword<br/>termo, freq_normalizada"]
    end

    subgraph Relationships["Relacionamentos"]
        Norma -->|"HAS_ARTIGO"| Artigo
        Norma -->|"REGULAMENTA"| Tema
        Norma -->|"ALTERA"| Norma
        Norma -->|"REVOGA"| Norma
        Norma -->|"SUPERSEEDS"| Norma
        Norma -->|"APLICA_A"| Orgao
        Norma -->|"RELATED_TO"| Norma
        Artigo -->|"DISCUTE_SOBRE"| Tema
        Chunk -->|"NEXT_CHUNK"| Chunk
        Chunk -->|"BELONGS_TO"| Norma
        Document -->|"GENERATES"| Chunk
        Conceito -->|"RELATED_TO"| Conceito
        Norma -->|"MENTIONS"| Conceito
    end

    subgraph VectorIndex["Índice Vetorial"]
        Chunk -->|"embedding (1024d)"| VectorIdx["Vector Index: legia"]
        Conceito -->|"embedding (1024d)"| VectorIdx
    end
```

---

## 3. Definição de Tipos de Nós

### 3.1. Norma (Nó Principal)

**Descrição:** Representa uma norma legislativa (Lei, Decreto, Resolução, Deliberação, Portaria, etc.)

| Propriedade | Tipo | Descrição | Indexada |
|-------------|------|-----------|----------|
| `id_norma` | String | Identificador único (ex: "10.261/1968") | ✅ B-tree |
| `tipo` | String | Tipo da norma (Lei, Decreto, Resolução, etc.) | ✅ B-tree |
| `data` | DateTime | Data de publicação | ✅ Range |
| `ementa` | String | Ementa/resumo da norma | ❌ (texto completo) |
| `full_text` | String | Texto completo da norma | ❌ (muito grande) |
| `orgao` | String | Órgão emissor | ✅ B-tree |
| `numero` | String | Número da norma | ✅ B-tree |
| `ano` | Integer | Ano de publicação | ✅ B-tree |
| `ementa_embedding` | List<Float> | Embedding da ementa (1024d) | ✅ Vector |
| `embedding_model` | String | Modelo usado para gerar embeddings (ex: "BAAI/bge-m3") | ❌ |
| `created_at` | DateTime | Data de criação no grafo | ❌ |

**Exemplo:**
```cypher
(:Norma {
    id_norma: "10.261/1968",
    tipo: "Lei",
    data: datetime("1968-07-04"),
    ementa: "Dispõe sobre as sanções penais e administrativas derivadas de ações放射性",
    orgao: "UNESP",
    numero: "10.261",
    ano: 1968
})
```

### 3.2. Artigo

**Descrição:** Artigo ou parágrafo de uma norma.

| Propriedade | Tipo | Descrição | Indexada |
|-------------|------|-----------|----------|
| `numero` | String | Número do artigo (ex: "12", "3º") | ✅ B-tree |
| `texto` | String | Texto completo do artigo | ❌ |
| `titulo` | String | Título/ementa do artigo | ❌ |
| `incisos` | List<String> | Lista de incisos (se houver) | ❌ |
| `alineas` | List<String> | Lista de alíneas (se houver) | ❌ |
| `norma_id` | String | FK para norma pai | ✅ B-tree |

**Exemplo:**
```cypher
(:Artigo {
    numero: "12",
    texto: "O estudante regularmente matriculado poderá requerer...",
    titulo: "Do direito à matrícula",
    norma_id: "10.261/1968"
})
```

### 3.3. Tema

**Descrição:** Tema/tópico transversal que pode ser regulamentado por múltiplas normas.

| Propriedade | Tipo | Descrição | Indexada |
|-------------|------|-----------|----------|
| `nome` | String | Nome do tema (ex: "pós-graduação") | ✅ B-tree + Full-text |
| `descricao` | String | Descrição do tema | ❌ |
| `categoria` | String | Categoria (ensino, pesquisa, extensão) | ✅ B-tree |
| `embedding` | List<Float> | Embedding do tema (1024d) | ✅ Vector |
| `embedding_model` | String | Modelo usado para gerar embeddings (ex: "BAAI/bge-m3") | ❌ |

**Exemplo:**
```cypher
(:Tema {
    nome: "pós-graduação",
    descricao: "Normas relacionadas à pós-graduação stricto sensu",
    categoria: "ensino"
})
```

### 3.4. Orgao

**Descrição:** Órgão/unidade administrativa da UNESP.

| Propriedade | Tipo | Descrição | Indexada |
|-------------|------|-----------|----------|
| `nome` | String | Nome completo | ✅ B-tree |
| `sigla` | String | Sigla (ex: "FCF", "IGCE") | ✅ B-tree |
| `tipo` | String | Tipo (Pró-reitoria, Faculdade, Instituto) | ✅ B-tree |
| `nivel` | Integer | Nível hierárquico | ✅ B-tree |

**Exemplo:**
```cypher
(:Orgao {
    nome: "Faculdade de Ciências Farmacêuticas",
    sigla: "FCF",
    tipo: "Faculdade",
    nivel: 2
})
```

### 3.5. Chunk

**Descrição:** Fragmento de texto de uma norma com embedding vetorial para busca semântica.

| Propriedade | Tipo | Descrição | Indexada |
|-------------|------|-----------|----------|
| `id` | String | ID único do chunk | ✅ B-tree |
| `content` | String | Texto do chunk | ❌ |
| `embedding` | List<Float> | Vetor de embedding (1024d) | ✅ Vector |
| `embedding_model` | String | Modelo usado para gerar embeddings (ex: "BAAI/bge-m3") | ❌ |
| `split` | Integer | Ordem do chunk no documento | ✅ B-tree |
| `norma_id` | String | FK para norma de origem | ✅ B-tree |
| `chunk_type` | String | Tipo (paragraph, sentence, heading) | ✅ B-tree |

**Exemplo:**
```cypher
(:Chunk {
    id: "norma-10.261-1968-chunk-001",
    content: "Art. 12. O estudante regularmente matriculado em curso de graduação...",
    embedding: [-0.0752, -0.0091, ...],  -- 1024 dimensões
    split: 1,
    norma_id: "10.261/1968",
    chunk_type: "paragraph"
})
```

### 3.6. Conceito

**Descrição:** Conceito jurídico ou administrativo extraído das normas.

| Propriedade | Tipo | Descrição | Indexada |
|-------------|------|-----------|----------|
| `nome` | String | Nome do conceito | ✅ B-tree |
| `definicao` | String | Definição extraída | ❌ |
| `embedding` | List<Float> | Embedding do conceito (1024d) | ✅ Vector |
| `categoria` | String | Categoria (jurídico, administrativo, acadêmico) | ✅ B-tree |

**Exemplo:**
```cypher
(:Conceito {
    nome: "matrícula",
    definicao: "Ato de inscrição regular do estudante em disciplina ou curso",
    categoria: "acadêmico"
})
```

### 3.7. Keyword

**Descrição:** Palavra-chave extraída para busca por texto livre.

| Propriedade | Tipo | Descrição | Indexada |
|-------------|------|-----------|----------|
| `termo` | String | Termo extraído | ✅ B-tree + Full-text |
| `freq_normalizada` | Float | Frequência normalizada no corpus | ❌ |

---

## 4. Definição de Tipos de Relacionamentos

### 4.1. Relacionamentos Estruturais

| Tipo | De | Para | Descrição | Peso |
|------|-----|------|-----------|------|
| `HAS_ARTIGO` | Norma | Artigo | Norma contém artigo | 1.0 |
| `BELONGS_TO` | Chunk | Norma | Chunk pertence à norma | 1.0 |
| `NEXT_CHUNK` | Chunk | Chunk | Próximo chunk no documento | 0.3 |
| `GENERATES` | Document | Chunk | Documento gera chunks | 1.0 |

### 4.2. Relacionamentos Semânticos entre Normas

| Tipo | De | Para | Descrição | Peso |
|------|-----|------|-----------|------|
| `ALTERA` | Norma | Norma | Norma altera outra | 0.8 |
| `REVOGA` | Norma | Norma | Norma revoga outra | 0.9 |
| `SUPERSEEDS` | Norma | Norma | Norma substitui/revoga tacitamente | 0.7 |
| `RELATED_TO` | Norma | Norma | Relacionamento genérico | 0.4 |
| `REGULAMENTA` | Tema | Norma | Tema regulamenta norma | 0.8 |
| `APLICA_A` | Norma | Orgao | Norma aplica-se ao órgão | 0.6 |

**Nota sobre direcionalidade:**
- `(n1:Norma)-[:ALTERA]->(n2:Norma)` significa que **n1 altera n2**
- `(n1:Norma)-[:REVOGA]->(n2:Norma)` significa que **n1 revoga n2**
- `(n1:Norma)-[:SUPERSEEDS]->(n2:Norma)` significa que **n1 substitui n2**

### 4.3. Relacionamentos Semânticos para Busca

| Tipo | De | Para | Descrição | Peso |
|------|-----|------|-----------|------|
| `DISCUTE_SOBRE` | Artigo | Tema | Artigo discute tema | 0.7 |
| `MENTIONS` | Norma | Conceito | Norma menciona conceito | 0.5 |
| `SIMILAR_TO` | Chunk | Chunk | Similaridade semântica | 0.6 |
| `RELATED_TO` | Conceito | Conceito | Conceitos relacionados | 0.5 |

### 4.4. Tabela de Pesos para Reranking

```python
RELATION_WEIGHTS = {
    # Estruturais
    "HAS_ARTIGO": 1.0,
    "BELONGS_TO": 1.0,
    "NEXT_CHUNK": 0.3,
    "GENERATES": 1.0,
    
    # Entre normas
    "ALTERA": 0.8,
    "REVOGA": 0.9,
    "SUPERSEEDS": 0.7,
    "RELATED_TO": 0.4,
    
    # Regulatórios
    "REGULAMENTA": 0.8,
    "APLICA_A": 0.6,
    
    # Semânticos
    "DISCUTE_SOBRE": 0.7,
    "MENTIONS": 0.5,
    "SIMILAR_TO": 0.6,
}
```

---

## 5. Índices Necessários

### 5.1. Índices Vetoriais

```cypher
// Índice vetorial para Chunks (1024 dimensões - BAAI/bge-m3)
CREATE VECTOR INDEX chunk_embedding_index
FOR (n:Chunk)
ON n.embedding
OPTIONS {
    indexProvider: 'vector-1.0',
    indexConfig: {
        `vector.dimensions`: 1024,
        `vector.similarity_function`: 'cosine'
    }
}

// Índice vetorial para Conceitos (1024 dimensões)
CREATE VECTOR INDEX conceito_embedding_index
FOR (n:Conceito)
ON n.embedding
OPTIONS {
    indexProvider: 'vector-1.0',
    indexConfig: {
        `vector.dimensions`: 1024,
        `vector.similarity_function`: 'cosine'
    }
}

// Índice vetorial para Temas (1024 dimensões)
CREATE VECTOR INDEX tema_embedding_index
FOR (n:Tema)
ON n.embedding
OPTIONS {
    indexProvider: 'vector-1.0',
    indexConfig: {
        `vector.dimensions`: 1024,
        `vector.similarity_function`: 'cosine'
    }
}

// Índice vetorial para ementas de normas (1024 dimensões - BAAI/bge-m3)
CREATE VECTOR INDEX norma_ementa_embedding_index
FOR (n:Norma)
ON n.ementa_embedding
OPTIONS {
    indexProvider: 'vector-1.0',
    indexConfig: {
        `vector.dimensions`: 1024,
        `vector.similarity_function`: 'cosine'
    }
}
```

### 5.2. Índices de Propriedade (B-tree)

```cypher
// Norma
CREATE INDEX norma_id_norma FOR (n:Norma) ON (n.id_norma)
CREATE INDEX norma_tipo FOR (n:Norma) ON (n.tipo)
CREATE INDEX norma_data FOR (n:Norma) ON (n.data)
CREATE INDEX norma_orgao FOR (n:Norma) ON (n.orgao)
CREATE INDEX norma_ano FOR (n:Norma) ON (n.ano)

// Artigo
CREATE INDEX artigo_numero FOR (n:Artigo) ON (n.numero)
CREATE INDEX artigo_norma_id FOR (n:Artigo) ON (n.norma_id)

// Tema
CREATE INDEX tema_nome FOR (n:Tema) ON (n.nome)
CREATE INDEX tema_categoria FOR (n:Tema) ON (n.categoria)

// Orgao
CREATE INDEX orgao_nome FOR (n:Orgao) ON (n.nome)
CREATE INDEX orgao_sigla FOR (n:Orgao) ON (n.sigla)
CREATE INDEX orgao_tipo FOR (n:Orgao) ON (n.tipo)
CREATE INDEX orgao_nivel FOR (n:Orgao) ON (n.nivel)

// Chunk
CREATE INDEX chunk_id FOR (n:Chunk) ON (n.id)
CREATE INDEX chunk_norma_id FOR (n:Chunk) ON (n.norma_id)
CREATE INDEX chunk_split FOR (n:Chunk) ON (n.split)

// Conceito
CREATE INDEX conceito_nome FOR (n:Conceito) ON (n.nome)
CREATE INDEX conceito_categoria FOR (n:Conceito) ON (n.categoria)
```

### 5.3. Índices de Range para Datas

```cypher
// Range index para datas de normas
CREATE RANGE INDEX norma_data_range FOR (n:Norma) ON (n.data)

// Range index para timestamps
CREATE RANGE INDEX chunk_created_at FOR (n:Chunk) ON (n.created_at)
```

### 5.4. Índices Full-text

```cypher
// Full-text para busca por palavras-chave
CREATE FULLTEXT INDEX norma_ementa_fulltext 
FOR (n:Norma) ON [n.ementa, n.full_text]

CREATE FULLTEXT INDEX tema_nome_fulltext 
FOR (n:Tema) ON [n.nome, n.descricao]

CREATE FULLTEXT INDEX conceito_fulltext 
FOR (n:Conceito) ON [n.nome, n.definicao]

CREATE FULLTEXT INDEX orgao_fulltext 
FOR (n:Orgao) ON [n.nome, n.sigla]

CREATE FULLTEXT INDEX keyword_fulltext 
FOR (k:Keyword) ON EACH [k.termo]
```

### 5.5. Índices de Textos (Tokenizados)

```cypher
// Text index para busca por prefixo em IDs
CREATE TEXT INDEX chunk_id_text FOR (n:Chunk) ON (n.id)
CREATE TEXT INDEX norma_id_text FOR (n:Norma) ON (n.id_norma)
```

### 5.6. Constraints de Unicidade

```cypher
// Constraints de unicidade para garantir integridade referencial
CREATE CONSTRAINT IF NOT EXISTS FOR n:Norma ASSERT n.id_norma IS UNIQUE
CREATE CONSTRAINT IF NOT EXISTS FOR n:Artigo ASSERT n.numero IS UNIQUE
CREATE CONSTRAINT IF NOT EXISTS FOR n:Tema ASSERT n.nome IS UNIQUE
CREATE CONSTRAINT IF NOT EXISTS FOR n:Orgao ASSERT n.nome IS UNIQUE
```

---

## 6. Queries Cypher Otimizadas

### 6.1. Busca Vetorial por Similaridade

```cypher
// Busca vetorial em chunks (top-k)
WITH $embedding AS query_vector
CALL db.index.vector.queryNodes('chunk_embedding_index', $top_k, query_vector)
YIELD node, score
RETURN node.id AS chunk_id,
       node.content AS content,
       node.norma_id AS norma_id,
       score AS similarity
ORDER BY similarity DESC
LIMIT $limit
```

```cypher
// Busca vetorial com filtro por norma
WITH $embedding AS query_vector
CALL db.index.vector.queryNodes('chunk_embedding_index', 50, query_vector)
YIELD node, score
WHERE node.norma_id = $norma_id
RETURN node.id AS chunk_id,
       node.content AS content,
       score AS similarity
ORDER BY similarity DESC
LIMIT 20
```

### 6.2. Busca por Palavras-chave (Full-text)

```cypher
// Busca full-text em normas
CALL db.index.fulltext.queryNodes('norma_ementa_fulltext', $query, {limit: $limit})
YIELD node, score
RETURN node.id_norma AS id,
       node.tipo AS tipo,
       node.ementa AS ementa,
       score AS text_score
ORDER BY text_score DESC
```

```cypher
// Busca por tema usando full-text
CALL db.index.fulltext.queryNodes('tema_nome_fulltext', $tema_query, {limit: 10})
YIELD node, score
MATCH (node)-[:REGULAMENTA]-(norma:Norma)
RETURN norma.id_norma AS id,
       norma.tipo AS tipo,
       norma.ementa AS ementa,
       count(*) AS relevance
ORDER BY relevance DESC
```

### 6.3. Traversals de Grafo

```cypher
// BFS: Encontrar caminho entre duas normas
MATCH path = shortestPath(
    (n1:Norma {id_norma: $norma_id_1})-[*1..5]-(n2:Norma {id_norma: $norma_id_2})
)
RETURN path, length(path) AS distance
```

```cypher
// DFS: Expandir contexto a partir de uma norma (2 hops)
MATCH (start:Norma {id_norma: $norma_id})
MATCH path = (start)-[*1..2]-(other)
WHERE other:Norma OR other:Artigo OR other:Tema OR other:Orgao
RETURN path,
       [node IN nodes(path) | labels(node)[0]] AS node_types,
       [rel IN relationships(path) | type(rel)] AS rel_types
LIMIT 50
```

```cypher
// Encontrar todas as normas relacionadas (alteração/revogação)
MATCH (n:Norma {id_norma: $norma_id})
MATCH (n)-[r:ALTERA|REVOGA|SUPERSEEDS|RELATED_TO]-(related:Norma)
RETURN related.id_norma AS norma,
       related.tipo AS tipo,
       related.data AS data,
       type(r) AS relationship,
       r.weight AS weight
ORDER BY relationship, data DESC
```

### 6.4. Combinação de Filtros com Busca Semântica

```cypher
// Busca vetorial com múltiplos filtros
WITH $embedding AS query_vector
CALL db.index.vector.queryNodes('chunk_embedding_index', 100, query_vector)
YIELD node, score

// Filtra por tipo de norma
MATCH (node)-[:BELONGS_TO]-(norma:Norma)
WHERE norma.tipo = $tipo
  AND norma.data >= datetime($data_inicio)
  AND norma.data <= datetime($data_fim)
  AND norma.orgao = $orgao

RETURN node.id AS chunk_id,
       node.content AS content,
       norma.id_norma AS norma_id,
       norma.tipo AS tipo,
       score AS vector_score
ORDER BY vector_score DESC
LIMIT $limit
```

```cypher
// Busca por tema E tipo de norma
CALL db.index.fulltext.queryNodes('tema_nome_fulltext', $tema_query, {limit: 20})
YIELD node AS tema, score AS tema_score
MATCH (tema)-[:REGULAMENTA]-(norma:Norma)
WHERE norma.tipo = $tipo
WITH norma, tema, tema_score

// Adiciona busca vetorial nos chunks
WITH norma, tema, tema_score
MATCH (norma)-[:HAS_ARTIGO]-(artigo:Artigo)
WITH norma, tema, tema_score, artigo
LIMIT 100

RETURN norma.id_norma AS norma_id,
       norma.tipo AS tipo,
       collect(DISTINCT tema.nome) AS temas,
       collect(DISTINCT artigo.numero) AS artigos,
       tema_score AS tema_relevance
ORDER BY tema_relevance DESC
```

### 6.5. Queries para Enriquecimento de Contexto

```cypher
// Obter contexto completo de uma norma
MATCH (n:Norma {id_norma: $norma_id})
OPTIONAL MATCH (n)-[:HAS_ARTIGO]-(a:Artigo)
OPTIONAL MATCH (n)-[:REGULAMENTA]-(t:Tema)
OPTIONAL MATCH (n)-[:APLICA_A]-(o:Orgao)
OPTIONAL MATCH (n)-[:ALTERA|REVOGA|SUPERSEEDS]-(related:Norma)

RETURN n.id_norma AS id,
       n.tipo AS tipo,
       n.data AS data,
       n.ementa AS ementa,
       collect(DISTINCT a.numero) AS artigos,
       collect(DISTINCT t.nome) AS temas,
       collect(DISTINCT o.nome) AS orgoes,
       collect(DISTINCT related.id_norma) AS normas_relacionadas
```

```cypher
// Obter histórico de alterações de uma norma
MATCH (n:Norma {id_norma: $norma_id})
OPTIONAL MATCH (n)<-[:ALTERA]-(alteradora:Norma)
OPTIONAL MATCH (n)<-[:REVOGA]-(revogadora:Norma)
OPTIONAL MATCH (n)<-[:SUPERSEEDS]-(substituidora:Norma)

RETURN n.id_norma AS norma_original,
       collect(DISTINCT alteradora.id_norma) AS altera,
       collect(DISTINCT revogadora.id_norma) AS revoga,
       collect(DISTINCT substituidora.id_norma) AS substitui
```

---

## 7. Estratégia de Migração de Dados OpenSearch → Neo4j

### 7.1. Visão Geral do Pipeline

```mermaid
flowchart LR
    OS["OpenSearch<br/>leg20"] -->|Scroll API| Extractor["Extractor"]
    Extractor -->|Documentos| Transformer["Transformer"]
    Transformer -->|Entidades| Loader["Neo4j Loader"]
    Loader -->|Nós/Relacionamentos| Graph["Neo4j Graph"]
    
    subgraph Embedding["Pipeline de Embedding"]
        Text["Texto Extraído"] -->|BAAI/bge-m3| Vec["Embedding 1024d"]
        Vec -->|Vetores| Graph
    end
```

### 7.2. Mapeamento de Documentos OpenSearch → Nós

**Estrutura do documento OpenSearch (`leg20`):**
```json
{
  "_id": "1be103cf-f6be-48db-950c-519882211d25",
  "_source": {
    "id_norma": "10.261/1968",
    "tipo": "Lei",
    "data": "1968-07-04",
    "orgao": "UNESP",
    "ementa": "Dispõe sobre as sanções...",
    "texto": "Art. 1º...",
    "vector": [-0.0752, ...]  // 1024 dimensões
  }
}
```

### 7.3. Script de Migração

```python
"""
Script de migração: OpenSearch leg20 → Neo4j
"""

from opensearch import OpenSearch
from neo4j import GraphDatabase
from sentence_transformers import SentenceTransformer
from typing import List, Dict
import numpy as np

# Configurações
OPENSEARCH_HOST = "http://localhost:9200"
NEO4J_URI = "neo4j://localhost:7687"
INDEX_NAME = "leg20"
BATCH_SIZE = 100

class MigrationPipeline:
    def __init__(self, os_client, neo4j_driver):
        self.os_client = os_client
        self.driver = neo4j_driver
        self.embedder = SentenceTransformer('BAAI/bge-m3')
    
    def migrate_all(self):
        """Migra todos os documentos do OpenSearch para o Neo4j"""
        
        # 1. Criar índices no Neo4j
        self.create_indexes()
        
        # 2. Migrar em lotes
        scroll_id = None
        while True:
            if scroll_id is None:
                response = self.os_client.search(
                    index=INDEX_NAME,
                    body={"query": {"match_all": {}}},
                    scroll="2m",
                    size=BATCH_SIZE
                )
            else:
                response = self.os_client.scroll(scroll_id=scroll_id, scroll="2m")
            
            hits = response["hits"]["hits"]
            if not hits:
                break
            
            self.process_batch(hits)
            scroll_id = response["_scroll_id"]
            
            print(f"Migrados {len(hits)} documentos...")
    
    def process_batch(self, hits: List[Dict]):
        """Processa um lote de documentos"""
        
        with self.driver.session() as session:
            for hit in hits:
                doc = hit["_source"]
                norma_id = doc.get("id_norma", hit["_id"])
                
                # 1. Criar nó Norma
                session.run("""
                    MERGE (n:Norma {id_norma: $id_norma})
                    SET n.tipo = $tipo,
                        n.data = datetime($data),
                        n.orgao = $orgao,
                        n.ementa = $ementa,
                        n.full_text = $texto,
                        n.numero = $numero,
                        n.ano = $ano
                """, {
                    "id_norma": norma_id,
                    "tipo": doc.get("tipo", "Norma"),
                    "data": doc.get("data"),
                    "orgao": doc.get("orgao", "UNESP"),
                    "ementa": doc.get("ementa", ""),
                    "texto": doc.get("texto", ""),
                    "numero": doc.get("numero", ""),
                    "ano": doc.get("ano")
                })
                
                # 2. Criar chunks com embeddings
                texto = doc.get("texto", "")
                if texto:
                    chunks = self.split_into_chunks(texto)
                    for i, chunk_text in enumerate(chunks):
                        # Gerar embedding (ou usar existente se disponível)
                        embedding = self.embedder.encode(chunk_text)
                        
                        session.run("""
                            MATCH (n:Norma {id_norma: $norma_id})
                            CREATE (c:Chunk {
                                id: $chunk_id,
                                content: $content,
                                embedding: $embedding,
                                split: $split,
                                chunk_type: $chunk_type
                            })
                            CREATE (c)-[:BELONGS_TO]->(n)
                        """, {
                            "norma_id": norma_id,
                            "chunk_id": f"{norma_id}-chunk-{i:04d}",
                            "content": chunk_text,
                            "embedding": embedding.tolist(),
                            "split": i,
                            "chunk_type": "paragraph"
                        })
                
                # 3. Extrair e criar artigos
                artigos = self.extract_artigos(texto)
                for art_num, art_texto in artigos.items():
                    session.run("""
                        MATCH (n:Norma {id_norma: $norma_id})
                        CREATE (a:Artigo {
                            numero: $numero,
                            texto: $texto,
                            norma_id: $norma_id
                        })
                        CREATE (n)-[:HAS_ARTIGO]->(a)
                    """, {
                        "norma_id": norma_id,
                        "numero": art_num,
                        "texto": art_texto
                    })
    
    def split_into_chunks(self, text: str, chunk_size: int = 512) -> List[str]:
        """Divide texto em chunks de tamanho fixo"""
        # Implementação simplificada - usar RecursiveCharacterTextSplitter
        sentences = text.split('. ')
        chunks = []
        current_chunk = ""
        
        for sentence in sentences:
            if len(current_chunk) + len(sentence) > chunk_size:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = sentence
            else:
                current_chunk += ". " + sentence if current_chunk else sentence
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
    
    def extract_artigos(self, texto: str) -> Dict[str, str]:
        """Extrai artigos do texto da norma"""
        import re
        artigos = {}
        
        # Pattern para artigos: "Art. X." ou "Artigo X."
        pattern = r'(?:Art\.?\s*(\d+[A-Z]?)|Artigo\s+(\d+[A-Z]?))[\.:]\s*(.+?)(?=(?:Art\.?\s*\d|$))'
        
        for match in re.finditer(pattern, texto, re.DOTALL | re.IGNORECASE):
            numero = match.group(1) or match.group(2)
            conteudo = match.group(3).strip()
            artigos[numero] = conteudo
        
        return artigos
    
    def create_indexes(self):
        """Cria todos os índices necessários no Neo4j"""
        
        indexes = [
            # Índices de propriedade
            "CREATE INDEX norma_id_norma FOR (n:Norma) ON (n.id_norma)",
            "CREATE INDEX norma_tipo FOR (n:Norma) ON (n.tipo)",
            "CREATE INDEX norma_data FOR (n:Norma) ON (n.data)",
            "CREATE INDEX artigo_numero FOR (n:Artigo) ON (n.numero)",
            "CREATE INDEX chunk_id FOR (n:Chunk) ON (n.id)",
            "CREATE INDEX chunk_norma_id FOR (n:Chunk) ON (n.norma_id)",
            
            # Índice vetorial
            """CREATE VECTOR INDEX chunk_embedding_index
               FOR (n:Chunk) ON n.embedding
               OPTIONS {indexProvider: 'vector-1.0', indexConfig: {
                   `vector.dimensions`: 1024,
                   `vector.similarity_function`: 'cosine'}}""",
        ]
        
        with self.driver.session() as session:
            for idx in indexes:
                try:
                    session.run(idx)
                    print(f"✅ Índice criado: {idx[:50]}...")
                except Exception as e:
                    if "already exists" in str(e).lower():
                        print(f"ℹ️  Índice já existe")
                    else:
                        print(f"❌ Erro: {e}")
```

### 7.4. Preservação de Relacionamentos Existentes

```cypher
// Se houver relacionamentos no OpenSearch, migrar para o Neo4j
// Exemplo: se existirem normas que alteram outras

// Relacionamentos ALTERA
MATCH (n1:Norma), (n2:Norma)
WHERE n1.altera = n2.id_norma
CREATE (n1)-[:ALTERA]->(n2)

// Relacionamentos REVOGA
MATCH (n1:Norma), (n2:Norma)
WHERE n1.revoga = n2.id_norma
CREATE (n1)-[:REVOGA]->(n2)
```

### 7.5. Inferência de Novos Relacionamentos

```cypher
// Inferir relacionamentos por similaridade de ementa
MATCH (n1:Norma), (n2:Norma)
WHERE n1.id_norma <> n2.id_norma
  AND n1.tipo = n2.tipo
  AND n1.ementa_embedding IS NOT NULL
  AND n2.ementa_embedding IS NOT NULL

WITH n1, n2, gds.alpha.similarity.cosine(n1.ementa_embedding, n2.ementa_embedding) AS sim
WHERE sim > 0.85
CREATE (n1)-[:SIMILAR_TO {score: sim}]->(n2)
```

---

## 8. Algoritmos de Matching Híbrido

### 8.1. Arquitetura do Sistema Híbrido

```mermaid
flowchart TB
    Query["Query do Usuário"] --> Embed["Embedding da Query<br/>BAAI/bge-m3"]
    Query --> NER["Extração de Entidades<br/>Normas, Artigos, Temas"]
    
    Embed --> VectorSearch["Busca Vetorial<br/>top-k=50"]
    NER --> CypherSearch["Busca Cypher<br/>padrões de grafo"]
    
    VectorSearch --> VectorScores["Scores Vetoriais<br/>0.0-1.0"]
    CypherSearch --> GraphScores["Scores de Grafo<br/>0.0-1.0"]
    
    VectorScores --> Combine["Combinação Ponderada<br/>alpha × vector + beta × graph"]
    GraphScores --> Combine
    
    Combine --> Rerank["Reranking<br/>BM25 + GNN"]
    Rerank --> FinalResults["Top-K Final"]
```

### 8.2. Parâmetros de Ponderação

```python
# Configuração de pesos (padrão)
DEFAULT_ALPHA = 0.6   # Peso para busca vetorial
DEFAULT_BETA = 0.4    # Peso para busca por grafo

# Ajustável por tipo de consulta
QUERY_TYPE_WEIGHTS = {
    "semantic": {"alpha": 0.8, "beta": 0.2},      # Busca semântica pura
    "structural": {"alpha": 0.3, "beta": 0.7},    # Busca por estrutura
    "hybrid": {"alpha": 0.6, "beta": 0.4},         # Balanceado
}
```

### 8.3. Implementação do Hybrid Retriever

```python
"""
Hybrid Retriever - Combinação de busca vetorial e por grafo
"""

from typing import List, Dict, Tuple, Optional
import numpy as np

class HybridRetriever:
    def __init__(
        self,
        neo4j_driver,
        embedder,
        alpha: float = 0.6,
        beta: float = 0.4
    ):
        self.driver = neo4j_driver
        self.embedder = embedder
        self.alpha = alpha
        self.beta = beta
    
    def retrieve(
        self,
        query: str,
        top_k: int = 20,
        filters: Optional[Dict] = None
    ) -> List[Dict]:
        """
        Recuperação híbrida: vetorial + grafo
        """
        
        # 1. Busca vetorial
        vector_results = self._vector_search(query, top_k * 2)
        
        # 2. Extração de entidades e busca por grafo
        entities = self._extract_entities(query)
        graph_results = self._graph_search(entities, top_k * 2)
        
        # 3. Normalização de scores
        vector_scores = self._normalize_scores(vector_results)
        graph_scores = self._normalize_scores(graph_results)
        
        # 4. Combinação ponderada
        combined = self._combine_scores(
            vector_results, vector_scores,
            graph_results, graph_scores
        )
        
        # 5. Aplicar filtros (se houver)
        if filters:
            combined = self._apply_filters(combined, filters)
        
        # 6. Reranking e limite
        combined = self._rerank(combined, query)
        
        return combined[:top_k]
    
    def _vector_search(
        self,
        query: str,
        limit: int
    ) -> List[Dict]:
        """Busca vetorial por similaridade"""
        
        query_embedding = self.embedder.encode(query)
        
        with self.driver.session() as session:
            result = session.run("""
                WITH $embedding AS query_vector
                CALL db.index.vector.queryNodes('chunk_embedding_index', $limit, query_vector)
                YIELD node, score
                MATCH (node)-[:BELONGS_TO]-(n:Norma)
                RETURN node.id AS chunk_id,
                       node.content AS content,
                       n.id_norma AS norma_id,
                       n.tipo AS tipo,
                       n.ementa AS ementa,
                       score AS vector_score
                ORDER BY vector_score DESC
                LIMIT $limit
            """, {
                "embedding": query_embedding.tolist(),
                "limit": limit
            })
            
            return [dict(record) for record in result]
    
    def _graph_search(
        self,
        entities: List[str],
        limit: int
    ) -> List[Dict]:
        """Busca por padrões de grafo"""
        
        results = []
        
        with self.driver.session() as session:
            for entity in entities:
                entity_type, entity_value = self._parse_entity(entity)
                
                if entity_type == "Norma":
                    query = """
                        MATCH (n:Norma {id_norma: $value})
                        OPTIONAL MATCH (n)-[:HAS_ARTIGO]-(a:Artigo)
                        OPTIONAL MATCH (n)-[:REGULAMENTA]-(t:Tema)
                        OPTIONAL MATCH (n)-[:ALTERA|REVOGA]-(related:Norma)
                        RETURN n.id_norma AS norma_id,
                               n.tipo AS tipo,
                               n.ementa AS ementa,
                               collect(DISTINCT a.numero) AS artigos,
                               collect(DISTINCT t.nome) AS temas,
                               collect(DISTINCT related.id_norma) AS relacionadas,
                               1.0 AS graph_score
                    """
                elif entity_type == "Tema":
                    query = """
                        MATCH (t:Tema {nome: $value})
                        MATCH (t)-[:REGULAMENTA]-(n:Norma)
                        RETURN n.id_norma AS norma_id,
                               n.tipo AS tipo,
                               n.ementa AS ementa,
                               collect(DISTINCT t.nome) AS temas,
                               [] AS artigos,
                               [] AS relacionadas,
                               0.8 AS graph_score
                    """
                else:
                    continue
                
                result = session.run(query, value=entity_value)
                results.extend([dict(record) for record in result])
        
        return results
    
    def _normalize_scores(
        self,
        results: List[Dict],
        score_key: str = "vector_score"
    ) -> np.ndarray:
        """Normaliza scores para [0, 1] usando min-max"""
        
        if not results:
            return np.array([])
        
        scores = np.array([r.get(score_key, 0) for r in results])
        
        min_score = scores.min()
        max_score = scores.max()
        
        if max_score - min_score > 0:
            normalized = (scores - min_score) / (max_score - min_score)
        else:
            normalized = np.ones_like(scores)
        
        return normalized
    
    def _combine_scores(
        self,
        vector_results: List[Dict],
        vector_scores: np.ndarray,
        graph_results: List[Dict],
        graph_scores: np.ndarray
    ) -> List[Dict]:
        """Combina scores vetorial e de grafo"""
        
        # Criar dict de scores de grafo por norma_id
        graph_score_map = {}
        for r in graph_results:
            norma_id = r.get("norma_id")
            if norma_id:
                graph_score_map[norma_id] = r.get("graph_score", 0)
        
        # Combinar scores
        combined_results = []
        seen_normas = set()
        
        for i, r in enumerate(vector_results):
            norma_id = r.get("norma_id")
            
            if norma_id in seen_normas:
                continue
            
            seen_normas.add(norma_id)
            
            vector_score = vector_scores[i] if i < len(vector_scores) else 0
            graph_score = graph_score_map.get(norma_id, 0)
            
            # Se tem score de grafo, combinar
            if graph_score > 0:
                final_score = (
                    self.alpha * vector_score +
                    self.beta * graph_score
                )
            else:
                final_score = vector_score
            
            combined_results.append({
                **r,
                "vector_score": vector_score,
                "graph_score": graph_score,
                "final_score": final_score
            })
        
        # Ordenar por score final
        combined_results.sort(key=lambda x: x["final_score"], reverse=True)
        
        return combined_results
    
    def _apply_filters(
        self,
        results: List[Dict],
        filters: Dict
    ) -> List[Dict]:
        """Aplica filtros aos resultados"""
        
        filtered = results
        
        if "tipo" in filters:
            filtered = [
                r for r in filtered
                if r.get("tipo") == filters["tipo"]
            ]
        
        if "data_inicio" in filters:
            filtered = [
                r for r in filtered
                if r.get("data") >= filters["data_inicio"]
            ]
        
        if "orgao" in filters:
            filtered = [
                r for r in filtered
                if r.get("orgao") == filters["orgao"]
            ]
        
        return filtered
    
    def _rerank(
        self,
        results: List[Dict],
        query: str
    ) -> List[Dict]:
        """Reranking usando BM25 e similaridade de contexto"""
        
        # Implementação simplificada
        # Em produção, usar modelos de reranking como Cross-Encoder
        
        query_terms = set(query.lower().split())
        
        for r in results:
            content = r.get("content", "") or r.get("ementa", "")
            content_terms = set(content.lower().split())
            
            # BM25-like term overlap
            overlap = len(query_terms & content_terms)
            term_score = overlap / len(query_terms) if query_terms else 0
            
            # Combinar com score anterior
            r["rerank_score"] = (
                0.7 * r["final_score"] +
                0.3 * term_score
            )
        
        results.sort(key=lambda x: x["rerank_score"], reverse=True)
        
        return results
```

### 8.4. Exemplo de Uso

```python
# Configuração
retriever = HybridRetriever(
    neo4j_driver=driver,
    embedder=embedder,
    alpha=0.6,  # 60% peso vetorial
    beta=0.4    # 40% peso grafo
)

# Query
results = retriever.retrieve(
    query="Quais são as normas sobre pós-graduação?",
    top_k=10,
    filters={
        "tipo": "Resolução",
        "data_inicio": "2020-01-01"
    }
)

# Resultados
for r in results:
    print(f"""
    Norma: {r['norma_id']}
    Tipo: {r['tipo']}
    Score Final: {r['final_score']:.3f}
    - Vetorial: {r['vector_score']:.3f}
    - Grafo: {r['graph_score']:.3f}
    Trecho: {r['content'][:200]}...
    """)
```

---

## 9. Recomendações de Configuração

### 9.1. Configuração do Neo4j

```yaml
# neo4j.conf

# Memória para índices vetoriais
server.memory.off_heap.max_size=4G

# Índices
dbms.index.fulltext.default_analyzer=Portuguese
dbms.index.fulltext.eventually_consistent_index_stale_percentage_threshold=15

# Transaction settings
db.transaction.timeout=30s
db.transaction.concurrent.locking.enabled=true
```

### 9.2. Configuração de Índices Vetoriais

```cypher
// Usar cosine similarity para embeddings normalizados
// Dimensões: 1024 (BAAI/bge-m3)

// Para melhor performance, usar approximate nearest neighbor
// O Neo4j usa HNSW por padrão para índices vetoriais
```

### 9.3. Monitoramento

```cypher
// Verificar saúde dos índices
SHOW INDEXES YIELD name, type, state, populationPercent

// Verificar uso de memória
CALL db.index.vector.queryNodes('chunk_embedding_index', 10, $dummy_embedding)
RETURN "Índice vetorial OK"

// Estatísticas de nós e relacionamentos
CALL dbms.components() YIELD name, version
RETURN name, version
```

---

## 10. Resumo das Queries Principais

| Query | Uso | Performance |
|-------|-----|-------------|
| `db.index.vector.queryNodes()` | Busca vetorial | O(log n) com HNSW |
| `db.index.fulltext.queryNodes()` | Busca por palavras | O(n) escaneamento |
| `MATCH ... RETURN` | Traversals simples | Depende do grau |
| `shortestPath()` | Caminho mais curto | O(b^d) BFS |
| `gds.alpha.similarity.cosine()` | Similaridade entre vetores | O(d) por par |

---

## 11. Nota sobre o nó Document (Deprecado)

**Status:** O nó `Document` definido neste schema **NÃO está implementado** na migração atual.

**Decisão de Design:** O nó `Norma` já cumpre o papel de documento principal no sistema. Cada norma legislativa é representada por um nó `Norma` que contém:
- `id_norma` (identificador único)
- `titulo` (título da norma)
- `ementa` (resumo)
- `full_text` (texto completo)
- `data` (data de publicação)

**Relacionamentos:**
- `Chunk` → `BELONGS_TO` → `Norma` (Chunk pertence a uma Norma)
- `Norma` → `HAS_ARTIGO` → `Artigo` (Norma contém artigos)

**O nó `Document` e o relacionamento `GENERATES` são considerados obsoletos** porque:
1. A migração (`migrate_opensearch_to_neo4j.py`) cria `Norma` diretamente dos dados OpenSearch
2. O enriquecimento (`enrich_graph.py`) converte `Document` → `Norma`, mas os nós `Document` de origem não existem
3. O schema de fato usa `BELONGS_TO` de `Chunk` para `Norma`, não `GENERATES` de `Document`

**Se no futuro for necessário separar documento original de norma derivada**, pode-se reintroduzir o nó `Document` com o relacionamento `GENERATES`.

---

## 12. Próximos Passos

1. **Criar índices** no Neo4j vazio
2. **Executar migração** dos dados do OpenSearch
3. **Validar schema** com queries de exemplo
4. **Testar performance** das buscas vetoriais e por grafo
5. **Ajustar pesos** alpha/beta baseado em métricas de relevância
6. **Implementar reranking** com modelos mais sofisticados
