# Schema do Grafo Neo4j: Legia GraphRAG

> **Versão**: 1.1 (atualizada em 2026-06-29)
> **Status de implementação**: ver [`graph-schema-implementation-status.md`](graph-schema-implementation-status.md) (gerado por `scripts/analyze_graph.py topology`)

Este documento define o schema **as-built** do grafo Neo4j, após a migração inicial e o enriquecimento. Diferenças em relação ao schema original estão marcadas com `[!]`.

## Diagrama de Alto Nível

```mermaid
graph TB
    subgraph Normas ["Normas (núcleo)"]
        Norma["Norma<br/>id_norma (natural key)<br/>tipo, data, orgao, ementa, full_text"]
    end

    subgraph Conteudo ["Conteúdo"]
        Artigo["Artigo<br/>numero, texto, titulo"]
        Chunk["Chunk<br/>id, content, embedding (1024d)"]
    end

    subgraph Taxonomia ["Taxonomia"]
        Tema["Tema<br/>nome, descricao, embedding"]
        Orgao["Orgao<br/>nome, sigla, tipo"]
        Conceito["Conceito<br/>nome, definicao, embedding"]
        Keyword["Keyword<br/>termo, freq_normalizada"]
    end

    Norma -->|"HAS_ARTIGO"| Artigo
    Chunk -->|"BELONGS_TO"| Norma
    Chunk -->|"NEXT_CHUNK"| Chunk
    Artigo -->|"DISCUTE_SOBRE"| Tema
    Norma -->|"REGULAMENTA"| Tema
    Norma -->|"APLICA_A"| Orgao
    Norma -->|"MENTIONS"| Conceito
    Chunk -->|"MENTIONS"| Conceito
    Norma -->|"ALTERA"| Norma
    Norma -->|"REVOGA"| Norma
    Norma -->|"SUPERSEEDS"| Norma
    Norma -->|"RELATED_TO"| Norma
    Chunk -->|"SIMILAR_TO"| Chunk

    Chunk -->|"embedding (1024d)"| VectorIdx["Vector Index: legia"]
    Norma -->|"ementa_embedding (1024d)"| VectorIdx2["Vector Index: norma_ementa"]
```

## Tipos de Nós

### Norma (núcleo)

| Propriedade | Tipo | Descrição | Indexada |
|---|---|---|---|
| `id_norma` | String | **Chave natural** (ex: `"10.261/1968"`), NÃO UUID | ✅ B-tree (UNIQUE constraint) |
| `tipo` | String | "Lei", "Decreto", "Resolução", "Portaria", "Deliberação" | ✅ B-tree |
| `data` | DateTime | Data de publicação | ✅ Range |
| `orgao` | String | "UNESP" (e variantes) | ✅ B-tree |
| `numero` | String | Número da norma | ✅ B-tree |
| `ano` | Integer | Ano de publicação | ✅ B-tree |
| `ementa` | String | Resumo | Não especificado |
| `full_text` | String | Texto completo | Não especificado |
| `ementa_embedding` | List<Float> | bge-m3 1024d | ✅ Vector index |
| `created_at` | DateTime | Timestamp de criação | Não especificado |

> [!] **Versão 1.0 dizia `id_norma` poderia ser UUID**: **ERRADO**. A constraint UNIQUE em `id_norma` (criada em `create_indexes()` antes do primeiro batch) garante que a chave natural seja usada. UUIDs no grafo indicam corrupção por múltiplas migrações; nesse caso, faça rebuild.

### Artigo

| Propriedade | Tipo | Descrição |
|---|---|---|
| `numero` | String | "12", "3º", "26" (pode repetir entre normas; chave é `(numero, norma_id)`) |
| `texto` | String | Texto completo |
| `titulo` | String | Título/ementa do artigo |
| `norma_id` | String | FK para `Norma.id_norma` |

### Chunk

| Propriedade | Tipo | Descrição |
|---|---|---|
| `id` | String | UNIQUE (gerado `{norma_id}-chunk-{idx:04d}`) |
| `content` | String | Texto |
| `embedding` | List<Float> | bge-m3 1024d (UNICO com vector index nativo) |
| `split` | Integer | Ordem no documento |
| `chunk_type` | String | "paragraph", "heading", etc |
| `norma_id` | String | FK para `Norma.id_norma` |

### Tema

| Propriedade | Tipo | Descrição |
|---|---|---|
| `nome` | String | "pós-graduação", "estágio", ... (UNIQUE) |
| `descricao` | String | |
| `categoria` | String | "ensino", "pesquisa", "extensão" |
| `embedding` | List<Float> | bge-m3 1024d (vector index) |

### Orgao

| Propriedade | Tipo | Descrição |
|---|---|---|
| `nome` | String | UNIQUE |
| `sigla` | String | "FCF", "IGCE" |
| `tipo` | String | "Pró-reitoria", "Faculdade", "Instituto" |
| `nivel` | Integer | Hierarquia |

### Conceito

| Propriedade | Tipo | Descrição |
|---|---|---|
| `nome` | String | "matrícula", "PROFNIT" |
| `definicao` | String | |
| `embedding` | List<Float> | bge-m3 1024d (vector index) |
| `categoria` | String | "jurídico", "administrativo", "acadêmico" |

### Keyword

| Propriedade | Tipo | Descrição |
|---|---|---|
| `termo` | String | (UNIQUE) |
| `freq_normalizada` | Float | TF-IDF normalizado |

## Tipos de Relacionamentos

### Estruturais (criados na migração)

| Tipo | De → Para | Peso | Cardinalidade |
|---|---|---|---|
| `HAS_ARTIGO` | Norma → Artigo | 1.0 | 1:N (média ~1 por Artigo após fix do cartesian bug) |
| `BELONGS_TO` | Chunk → Norma | 1.0 | 1:N (1 chunk pertence a 1 norma) |
| `NEXT_CHUNK` | Chunk → Chunk | 0.3 | 1:1 (sequência) |

### Semânticos entre Normas (criados no `enrich`)

| Tipo | Sentido | Peso |
|---|---|---|
| `ALTERA` | NormaA → NormaB (NormaA altera NormaB) | 0.8 |
| `REVOGA` | NormaA → NormaB | 0.9 |
| `SUPERSEEDS` | NormaA → NormaB (substitui tacitamente) | 0.7 |
| `RELATED_TO` | Norma → Norma (genérico) | 0.4 |

### Regulatórios / Aplicação

| Tipo | Sentido | Peso |
|---|---|---|
| `REGULAMENTA` | Norma → Tema | 0.8 |
| `APLICA_A` | Norma → Orgao | 0.6 |

### Semânticos para busca (criados no `semantic`)

| Tipo | Sentido | Peso |
|---|---|---|
| `DISCUTE_SOBRE` | Artigo → Tema | 0.7 |
| `MENTIONS` | Norma → Conceito, Chunk → Conceito | 0.5 |
| `SIMILAR_TO` | Chunk → Chunk (cosine > 0.8) | 0.6 |

## Índices

### B-tree (criados em `create_indexes()`)

```cypher
CREATE CONSTRAINT norma_id_unique IF NOT EXISTS FOR (n:Norma) REQUIRE n.id_norma IS UNIQUE;
CREATE INDEX norma_tipo IF NOT EXISTS FOR (n:Norma) ON (n.tipo);
CREATE INDEX norma_data IF NOT EXISTS FOR (n:Norma) ON (n.data);
CREATE INDEX norma_orgao IF NOT EXISTS FOR (n:Norma) ON (n.orgao);
CREATE INDEX norma_ano IF NOT EXISTS FOR (n:Norma) ON (n.ano);
CREATE INDEX artigo_norma_id IF NOT EXISTS FOR (n:Artigo) ON (n.norma_id);
CREATE INDEX tema_nome IF NOT EXISTS FOR (n:Tema) ON (n.nome);
CREATE INDEX orgao_nome IF NOT EXISTS FOR (n:Orgao) ON (n.nome);
CREATE INDEX orgao_sigla IF NOT EXISTS FOR (n:Orgao) ON (n.sigla);
CREATE INDEX chunk_id IF NOT EXISTS FOR (n:Chunk) ON (n.id);
CREATE INDEX chunk_norma_id IF NOT EXISTS FOR (n:Chunk) ON (n.norma_id);
CREATE INDEX chunk_split IF NOT EXISTS FOR (n:Chunk) ON (n.split);
CREATE INDEX conceito_nome IF NOT EXISTS FOR (n:Conceito) ON (n.nome);
```

### Vector (criados em `create_indexes()`)

```cypher
CREATE VECTOR INDEX legia IF NOT EXISTS FOR (n:Chunk) ON (n.embedding)
OPTIONS {indexProvider: 'vector-1.0',
         indexConfig: {`vector.dimensions`: 1024, `vector.similarity_function`: 'cosine'}};

CREATE VECTOR INDEX norma_ementa_embedding_index IF NOT EXISTS FOR (n:Norma) ON (n.ementa_embedding)
OPTIONS {indexProvider: 'vector-1.0',
         indexConfig: {`vector.dimensions`: 1024, `vector.similarity_function`: 'cosine'}};

CREATE VECTOR INDEX conceito_embedding_index IF NOT EXISTS FOR (n:Conceito) ON (n.embedding)
OPTIONS {indexProvider: 'vector-1.0',
         indexConfig: {`vector.dimensions`: 1024, `vector.similarity_function`: 'cosine'}};

CREATE VECTOR INDEX tema_embedding_index IF NOT EXISTS FOR (n:Tema) ON (n.embedding)
OPTIONS {indexProvider: 'vector-1.0',
         indexConfig: {`vector.dimensions`: 1024, `vector.similarity_function`: 'cosine'}};
```

### Full-text (criados em `create_indexes()`)

```cypher
CREATE FULLTEXT INDEX norma_ementa_fulltext IF NOT EXISTS FOR (n:Norma) ON [n.ementa, n.full_text];
CREATE FULLTEXT INDEX tema_nome_fulltext IF NOT EXISTS FOR (n:Tema) ON [n.nome, n.descricao];
CREATE FULLTEXT INDEX conceito_fulltext IF NOT EXISTS FOR (n:Conceito) ON [n.nome, n.definicao];
```

## Cardinalidades esperadas (após rebuild correto)

| Label | Quantidade | Fonte |
|---|---|---|
| Norma | ~26.500 | 1 por documento OpenSearch com id_norma natural |
| Artigo | ~345 | regex `Art\.?\s*\d+` sobre full_text |
| Chunk | ~256.000 | split em ~512 tokens |
| Tema | ~28 | dicionário de temas legislativos |
| Orgao | ~14 | extraído de `orgao` field |
| Conceito | ~134 | dicionário `CONCEITOS_JURIDICOS` |
| Keyword | ~100 | TF-IDF sobre amostra 10k chunks |
| HAS_ARTIGO | ~345 (média 1.0 por Artigo) | após fix do cartesian bug |

## Queries Úteis

```cypher
// Verificar corrupção (id_norma como UUID)
MATCH (n:Norma) WHERE n.id_norma =~ '[0-9a-f]{8}-[0-9a-f]{4}-.*' RETURN count(n);
// ^ se > 0, há corrupção por múltiplas migrações.

// Top-N normas por HAS_ARTIGO (cartesian bug)
MATCH (a:Artigo)<-[r:HAS_ARTIGO]-(n:Norma)
WITH a, count(r) AS c
WHERE c > 1
RETURN count(a) AS n_corrupted;

// Contagens por label
MATCH (n) RETURN labels(n)[0] AS label, count(n) AS count ORDER BY count DESC;

// Densidade
MATCH (n)
WITH count(n) AS n_nodes
MATCH ()-[r]->()
WITH n_nodes, count(r) AS n_rels
RETURN toFloat(n_rels) / toFloat(n_nodes * (n_nodes - 1)) AS density;
```

## Mudanças vs schema original (v1.0)

| Item | v1.0 | v1.1 (atual) | Razão |
|---|---|---|---|
| Nó `Document` | sim | **removido** | Nunca implementado; `Norma` cumpre o papel |
| Relacionamento `GENERATES` | sim | **removido** | Nunca implementado; usar `BELONGS_TO` |
| Constraint `Norma.id_norma UNIQUE` | opcional | **mandatório** | Defesa contra cartesian bug |
| Conceito, Keyword | sem embedding | **com embedding** | Migrado no `enrich` |
| `ementa_embedding` | opcional | **default** | Necessário para retrieval de norma por similaridade |
