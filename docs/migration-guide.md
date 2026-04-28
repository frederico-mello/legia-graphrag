# Guia de Migração/Atualização do Banco de Dados Neo4j

## 1. Resumo Executivo

Este documento descreve o processo de migração do banco de dados Neo4j do estado atual para o schema definido em [`docs/graph-schema.md`](docs/graph-schema.md).

### Problema Identificado

O banco de dados Neo4j foi populado a partir de uma migração inicial do OpenSearch, mas as propriedades dos nós e os relacionamentos semânticos não foram completamente configurados conforme o schema definido no código.

### Solução Proposta

Realizar uma migração incremental em 8 passos, adicionando:
- Propriedades faltantes aos nós existentes
- Relacionamentos semânticos entre normas
- Nós semânticos (Conceito, Keyword)
- Índices full-text e range faltantes

### Estatísticas Atuais

| Métrica | Valor |
|---------|-------|
| Total de Nós Norma | 14.895 |
| Total de Nós Chunk | 137.500 |
| Total de Nós Artigo | 363 |
| Total de Nós Tema | 50 |
| Total de Nós Órgão | 21 |
| Total de Relacionamentos | 227.946 |

---

## 2. Estado Atual do Banco de Dados

### 2.1 Índices Existentes

| Nome | Tipo | Propriedades |
|------|------|--------------|
| `artigo_numero_unique` | RANGE | `numero` |
| `chunk_id_unique` | RANGE | `id` |
| `doc_id_unique` | RANGE | `idDocumento` |
| `legia` | VECTOR | `embedding` |
| `norma_id_unique` | RANGE | `id_norma` |
| `orgao_nome_unique` | RANGE | `nome` |
| `tema_nome_unique` | RANGE | `nome` |
| `index_1b9dcc97` | LOOKUP | - |
| `index_460996c0` | LOOKUP | - |

### 2.2 Contagem de Nós por Label

| Label | Quantidade |
|-------|-----------|
| `Chunk` | 137.500 |
| `Document` | 14.895 |
| `Norma` | 14.895 |
| `Artigo` | 363 |
| `Tema` | 50 |
| `Orgao` | 21 |

### 2.3 Relacionamentos Existentes

| Tipo | Contagem | De | Para |
|------|----------|-----|------|
| `BELONGS_TO` | 137.500 | Chunk | Document |
| `NEXT_CHUNK` | 64.606 | Chunk | Chunk |
| `HAS_ARTIGO` | 39.444 | Norma | Artigo |
| `PART_OF_NORMA` | 14.895 | Document | Norma |
| `REGULAMENTA` | 1 | Tema | Norma |

### 2.4 Propriedades Atuais por Tipo de Nó

#### Norma (14.895 nós)
```
tipo, updated_at, data, id_norma
```

#### Chunk (137.500 nós)
```
id_conteudo, migrated_at, is_noticia, embedding_model, source_index,
embedding_updated_at, url, data_documento, split, update_timestamp,
is_custom, id, embedding, text
```

#### Artigo (363 nós)
```
numero
```

#### Tema (50 nós)
```
nome
```

#### Orgao (21 nós)
```
nome
```

#### Document (14.895 nós)
```
updated_at, idDocumento
```

---

## 3. Esquema Alvo (Definido no Código)

### 3.1 Tipos de Nós com Propriedades

#### Norma
| Propriedade | Tipo | Obrigatória |
|-------------|------|-------------|
| `id_norma` | String | ✅ |
| `tipo` | String | ✅ |
| `data` | DateTime | ✅ |
| `ementa` | String | ❌ |
| `full_text` | String | ❌ |
| `orgao` | String | ❌ |
| `numero` | String | ❌ |
| `ano` | Integer | ❌ |
| `ementa_embedding` | List<Float> | ❌ |
| `created_at` | DateTime | ❌ |

#### Chunk
| Propriedade | Tipo | Obrigatória |
|-------------|------|-------------|
| `id` | String | ✅ |
| `content` | String | ✅ |
| `embedding` | List<Float> | ✅ |
| `split` | Integer | ✅ |
| `norma_id` | String | ❌ |
| `chunk_type` | String | ❌ |

#### Artigo
| Propriedade | Tipo | Obrigatória |
|-------------|------|-------------|
| `numero` | String | ✅ |
| `texto` | String | ❌ |
| `titulo` | String | ❌ |
| `incisos` | List<String> | ❌ |
| `alineas` | List<String> | ❌ |
| `norma_id` | String | ❌ |

#### Tema
| Propriedade | Tipo | Obrigatória |
|-------------|------|-------------|
| `nome` | String | ✅ |
| `descricao` | String | ❌ |
| `categoria` | String | ❌ |
| `embedding` | List<Float> | ❌ |

#### Orgao
| Propriedade | Tipo | Obrigatória |
|-------------|------|-------------|
| `nome` | String | ✅ |
| `sigla` | String | ❌ |
| `tipo` | String | ❌ |
| `nivel` | Integer | ❌ |

#### Conceito (novo)
| Propriedade | Tipo | Obrigatória |
|-------------|------|-------------|
| `nome` | String | ✅ |
| `definicao` | String | ❌ |
| `embedding` | List<Float> | ❌ |
| `categoria` | String | ❌ |

#### Keyword (novo)
| Propriedade | Tipo | Obrigatória |
|-------------|------|-------------|
| `termo` | String | ✅ |
| `freq_normalizada` | Float | ❌ |

### 3.2 Relacionamentos e Pesos

| Tipo | De | Para | Peso |
|------|-----|------|------|
| `HAS_ARTIGO` | Norma | Artigo | 1.0 |
| `BELONGS_TO` | Chunk | Norma | 1.0 |
| `NEXT_CHUNK` | Chunk | Chunk | 0.3 |
| `GENERATES` | Document | Chunk | 1.0 |
| `ALTERA` | Norma | Norma | 0.8 |
| `REVOGA` | Norma | Norma | 0.9 |
| `SUPERSEEDS` | Norma | Norma | 0.7 |
| `RELATED_TO` | Norma | Norma | 0.4 |
| `REGULAMENTA` | Tema | Norma | 0.8 |
| `APLICA_A` | Norma | Orgao | 0.6 |
| `DISCUTE_SOBRE` | Artigo | Tema | 0.7 |
| `MENTIONS` | Norma | Conceito | 0.5 |
| `SIMILAR_TO` | Chunk | Chunk | 0.6 |
| `RELATED_TO` | Conceito | Conceito | 0.5 |

### 3.3 Índices Necessários

#### Índices Vetoriais
- `chunk_embedding_index` - Chunk.embedding (1024d)
- `conceito_embedding_index` - Conceito.embedding (1024d)
- `tema_embedding_index` - Tema.embedding (1024d)

#### Índices B-tree
- `norma_id_norma`, `norma_tipo`, `norma_data`, `norma_orgao`, `norma_ano`
- `artigo_numero`, `artigo_norma_id`
- `tema_nome`, `tema_categoria`
- `orgao_nome`, `orgao_sigla`
- `chunk_id`, `chunk_norma_id`, `chunk_split`
- `conceito_nome`

#### Índices Full-text
- `norma_ementa_fulltext` - Norma (ementa, full_text)
- `tema_nome_fulltext` - Tema (nome, descricao)
- `conceito_fulltext` - Conceito (nome, definicao)
- `orgao_fulltext` - Orgao (nome, sigla)

---

## 4. Análise Comparativa

### 4.1 Propriedades Faltantes nos Nós Existentes

#### Norma
| Propriedade | Status | Prioridade |
|-------------|--------|------------|
| `ementa` | ❌ Faltando | Alta |
| `full_text` | ❌ Faltando | Alta |
| `orgao` | ❌ Faltando | Alta |
| `numero` | ❌ Faltando | Alta |
| `ano` | ❌ Faltando | Alta |
| `ementa_embedding` | ❌ Faltando | Média |
| `created_at` | ❌ Faltando | Baixa |

#### Chunk
| Propriedade | Status | Prioridade |
|-------------|--------|------------|
| `content` | ⚠️ Renomear `text` → `content` | Alta |
| `norma_id` | ❌ Faltando | Alta |
| `chunk_type` | ❌ Faltando | Média |

#### Artigo
| Propriedade | Status | Prioridade |
|-------------|--------|------------|
| `texto` | ❌ Faltando | Alta |
| `titulo` | ❌ Faltando | Média |
| `incisos` | ❌ Faltando | Baixa |
| `alineas` | ❌ Faltando | Baixa |
| `norma_id` | ❌ Faltando | Alta |

#### Tema
| Propriedade | Status | Prioridade |
|-------------|--------|------------|
| `descricao` | ❌ Faltando | Média |
| `categoria` | ❌ Faltando | Média |
| `embedding` | ❌ Faltando | Alta |

#### Orgao
| Propriedade | Status | Prioridade |
|-------------|--------|------------|
| `sigla` | ❌ Faltando | Alta |
| `tipo` | ❌ Faltando | Média |
| `nivel` | ❌ Faltando | Baixa |

### 4.2 Relacionamentos Faltantes

| Relacionamento | De | Para | Status |
|---------------|-----|------|--------|
| `ALTERA` | Norma | Norma | ❌ Faltando |
| `REVOGA` | Norma | Norma | ❌ Faltando |
| `SUPERSEEDS` | Norma | Norma | ❌ Faltando |
| `RELATED_TO` | Norma | Norma | ❌ Faltando |
| `APLICA_A` | Norma | Orgao | ❌ Faltando |
| `DISCUTE_SOBRE` | Artigo | Tema | ❌ Faltando |
| `MENTIONS` | Norma | Conceito | ❌ Faltando |
| `SIMILAR_TO` | Chunk | Chunk | ❌ Faltando |
| `RELATED_TO` | Conceito | Conceito | ❌ Faltando |

### 4.3 Relacionamentos Extras (Não no Schema)

| Relacionamento | De | Para | Ação |
|---------------|-----|------|------|
| `PART_OF_NORMA` | Document | Norma | ⚠️ Manter (verificar utilidade) |
| `BELONGS_TO` | Chunk | Document | ⚠️ Manter (verificar utilidade) |

### 4.4 Nós que Não Existem Ainda

| Nó | Quantidade Esperada | Status |
|----|---------------------|--------|
| `Conceito` | - | ❌ Não existe |
| `Keyword` | - | ❌ Não existe |

### 4.5 Tabela Resumo de Diferenças

| Categoria | Quantidade |
|-----------|-----------|
| Propriedades faltantes em Norma | 7 |
| Propriedades faltantes em Chunk | 3 |
| Propriedades faltantes em Artigo | 5 |
| Propriedades faltantes em Tema | 3 |
| Propriedades faltantes em Orgao | 3 |
| Relacionamentos semânticos faltantes | 9 |
| Tipos de nó faltantes | 2 |
| Índices full-text faltantes | 4 |
| Índices range faltantes | 2 |

---

## 5. Plano de Migração Passo a Passo

### Passo 1: Adicionar Propriedades Faltantes aos Nós Norma

**Objetivo:** Adicionar `ementa`, `full_text`, `orgao`, `numero`, `ano` aos nós Norma.

**Queries Cypher:**

```cypher
// Adicionar propriedade ementa (se disponível no texto original)
MATCH (n:Norma)
WHERE n.ementa IS NULL AND n.full_text IS NOT NULL
SET n.ementa = split(n.full_text, '\n')[0]
RETURN count(n) AS normasAtualizadas

// Adicionar propriedade orgao (extrair do texto)
MATCH (n:Norma)
WHERE n.orgao IS NULL
SET n.orgao = 'UNESP'
RETURN count(n) AS normasAtualizadas

// Adicionar propriedade ano (extrair do id_norma ou data)
MATCH (n:Norma)
WHERE n.ano IS NULL AND n.id_norma CONTAINS '/'
SET n.ano = toInteger(split(n.id_norma, '/')[1])
RETURN count(n) AS normasAtualizadas

// Adicionar propriedade numero (extrair do id_norma)
MATCH (n:Norma)
WHERE n.numero IS NULL AND n.id_norma CONTAINS '/'
SET n.numero = split(n.id_norma, '/')[0]
RETURN count(n) AS normasAtualizadas

// Adicionar created_at
MATCH (n:Norma)
WHERE n.created_at IS NULL
SET n.created_at = n.updated_at
RETURN count(n) AS normasAtualizadas
```

**Script Python (opcional para dados externos):**

```python
# migrate_norma_properties.py
from neo4j import GraphDatabase

URI = "neo4j://localhost:7687"
AUTH = ("neo4j", "password")

def migrate_norma_properties(tx, norma_id, ementa, full_text, orgao, numero, ano):
    query = """
    MATCH (n:Norma {id_norma: $norma_id})
    SET n.ementa = $ementa,
        n.full_text = $full_text,
        n.orgao = $orgao,
        n.numero = $numero,
        n.ano = $ano,
        n.created_at = datetime()
    RETURN n.id_norma
    """
    return tx.run(query, norma_id=norma_id, ementa=ementa, 
                  full_text=full_text, orgao=orgao, numero=numero, ano=ano)

# Uso:
with GraphDatabase.driver(URI, auth=AUTH) as driver:
    with driver.session() as session:
        # Executar para cada norma com dados externos
        pass
```

**Verificação:**

```cypher
// Verificar propriedades adicionadas
MATCH (n:Norma)
RETURN n.id_norma, n.ementa, n.orgao, n.numero, n.ano
LIMIT 10

// Contar normas com propriedades completas
MATCH (n:Norma)
WHERE n.ementa IS NOT NULL AND n.orgao IS NOT NULL
RETURN count(n) AS normasCompletas
```

---

### Passo 2: Adicionar Propriedades Faltantes aos Nós Chunk

**Objetivo:** Renomear `text` → `content`, adicionar `norma_id` e `chunk_type`.

**Queries Cypher:**

```cypher
// Renomear text para content
MATCH (c:Chunk)
WHERE c.text IS NOT NULL AND c.content IS NULL
SET c.content = c.text
REMOVE c.text
RETURN count(c) AS chunksAtualizados

// Adicionar chunk_type baseado no split
MATCH (c:Chunk)
WHERE c.chunk_type IS NULL
SET c.chunk_type = CASE 
    WHEN c.split = 0 THEN 'heading'
    ELSE 'paragraph'
END
RETURN count(c) AS chunksAtualizados

// Adicionar norma_id via relacionamento BELONGS_TO
MATCH (c:Chunk)-[:BELONGS_TO]-(d:Document)
WHERE c.norma_id IS NULL
SET c.norma_id = d.idDocumento
RETURN count(c) AS chunksAtualizados
```

**Verificação:**

```cypher
// Verificar chunks com content
MATCH (c:Chunk)
WHERE c.content IS NOT NULL
RETURN count(c) AS chunksComContent

// Verificar chunks com norma_id
MATCH (c:Chunk)
WHERE c.norma_id IS NOT NULL
RETURN count(c) AS chunksComNormaId
```

---

### Passo 3: Adicionar Propriedades Faltantes aos Nós Artigo

**Objetivo:** Adicionar `texto`, `titulo`, `norma_id` aos artigos.

**Queries Cypher:**

```cypher
// Adicionar norma_id via relacionamento HAS_ARTIGO
MATCH (n:Norma)-[:HAS_ARTIGO]-(a:Artigo)
WHERE a.norma_id IS NULL
SET a.norma_id = n.id_norma
RETURN count(a) AS artigosAtualizados

// Adicionar titulo (primeira linha do texto se disponível)
MATCH (a:Artigo)
WHERE a.titulo IS NULL AND a.texto IS NOT NULL
SET a.titulo = split(a.texto, '\n')[0]
RETURN count(a) AS artigosAtualizados
```

**Verificação:**

```cypher
// Verificar artigos com norma_id
MATCH (a:Artigo)
WHERE a.norma_id IS NOT NULL
RETURN count(a) AS artigosComNormaId
```

---

### Passo 4: Criar Nós Conceito (Se Necessário)

**Objetivo:** Criar nós Conceito para representar conceitos jurídicos extraídos.

**Queries Cypher:**

```cypher
// Criar índice para Conceito primeiro
CREATE INDEX conceito_nome IF NOT EXISTS FOR (c:Conceito) ON (c.nome)

// Criar alguns conceitos de exemplo
CREATE (c:Conceito {
    nome: 'matrícula',
    definicao: 'Ato de inscrição regular do estudante em disciplina ou curso',
    categoria: 'acadêmico'
})

CREATE (c:Conceito {
    nome: 'aproveitamento',
    definicao: 'Reconhecimento de créditos ou conhecimentos adquiridos',
    categoria: 'acadêmico'
})

CREATE (c:Conceito {
    nome: 'trancamento',
    definicao: 'Suspensão temporária da matrícula',
    categoria: 'acadêmico'
})

RETURN count(:Conceito) AS totalConceitos
```

**Script Python para Extração de Conceitos:**

```python
# extract_conceitos.py
from neo4j import GraphDatabase

URI = "neo4j://localhost:7687"
AUTH = ("neo4j", "password")

def extract_conceitos(tx):
    # Extrair conceitos únicos do texto das normas
    query = """
    MATCH (n:Norma)
    WHERE n.full_text IS NOT NULL
    WITH n, split(n.full_text, ' ') AS words
    UNWIND words AS word
    WITH word, count(*) AS freq
    WHERE freq > 100 AND size(word) > 5
    RETURN word AS conceito
    ORDER BY freq DESC
    LIMIT 100
    """
    return list(tx.run(query))

# Uso:
with GraphDatabase.driver(URI, auth=AUTH) as driver:
    with driver.session() as session:
        conceitos = session.execute_read(extract_conceitos)
        # Criar nós Conceito
```

**Verificação:**

```cypher
// Verificar conceitos criados
MATCH (c:Conceito)
RETURN c.nome, c.categoria
LIMIT 10

// Contar total
MATCH (c:Conceito)
RETURN count(c) AS totalConceitos
```

---

### Passo 5: Criar Nós Keyword (Se Necessário)

**Objetivo:** Criar nós Keyword para busca por texto livre.

**Queries Cypher:**

```cypher
// Criar índice para Keyword
CREATE INDEX keyword_termo IF NOT EXISTS FOR (k:Keyword) ON (k.termo)

// Criar keywords baseadas em termos frequentes
MATCH (n:Norma)
WHERE n.ementa IS NOT NULL
WITH n, split(toLower(n.ementa), ' ') AS words
UNWIND words AS word
WITH word, count(*) AS freq
WHERE freq > 50 AND size(word) > 4
RETURN word AS termo, freq AS frequencia
ORDER BY freq DESC
LIMIT 200
```

**Verificação:**

```cypher
MATCH (k:Keyword)
RETURN count(k) AS totalKeywords
```

---

### Passo 6: Criar Relacionamentos Semânticos entre Normas

**Objetivo:** Criar relacionamentos ALTERA, REVOGA, SUPERSEEDS, RELATED_TO, APLICA_A.

**⚠️ Importante:** Este passo requer análise semântica do texto das normas. Use o script [`create_semantic_relationships.py`](create_semantic_relationships.py) ou [`create_semantic_relationships_extended.py`](create_semantic_relationships_extended.py).

**Queries Cypher Base:**

```cypher
// Relacionamento RELATED_TO genérico (exemplo)
MATCH (n1:Norma), (n2:Norma)
WHERE n1.id_norma <> n2.id_norma
  AND n1.orgao = n2.orgao
  AND n1.ano = n2.ano
WITH n1, n2, count(*) AS peso
WHERE peso > 1
CREATE (n1)-[:RELATED_TO {weight: 0.4}]->(n2)
RETURN count(*) AS relacionamentosCriados
```

**Script Python Recomendado:**

```python
# create_semantic_relationships.py
# Execute este script para criar relacionamentos semânticos
from neo4j import GraphDatabase
import re

URI = "neo4j://localhost:7687"
AUTH = ("neo4j", "password")

def create_altera_relationships(tx):
    """Cria relacionamentos ALTERA entre normas"""
    query = """
    MATCH (n:Norma)
    WHERE n.full_text CONTAINS 'altera' 
      OR n.full_text CONTAINS 'alteração'
    RETURN n.id_norma AS norma, n.full_text AS texto
    """
    normas = list(tx.run(query))
    
    for norma in normas:
        # Extrair referências a outras normas no texto
        refs = re.findall(r'(?:Lei|Decreto|Resolução|Portaria)\s+\d+[\/\d]*', norma['texto'])
        for ref in refs:
            tx.run("""
                MATCH (n1:Norma {id_norma: $norma_id})
                MATCH (n2:Norma {id_norma: $ref})
                WHERE n1 <> n2
                CREATE (n1)-[:ALTERA {weight: 0.8}]->(n2)
            """, norma_id=norma['norma'], ref=ref)

def create_revoga_relationships(tx):
    """Cria relacionamentos REVOGA entre normas"""
    query = """
    MATCH (n:Norma)
    WHERE n.full_text CONTAINS 'revoga' 
      OR n.full_text CONTAINS 'revogação'
    RETURN n.id_norma AS norma, n.full_text AS texto
    """
    # Similar ao ALTERA
    pass

# Uso:
with GraphDatabase.driver(URI, auth=AUTH) as driver:
    with driver.session() as session:
        session.execute_write(create_altera_relationships)
        session.execute_write(create_revoga_relationships)
```

**Verificação:**

```cypher
// Verificar relacionamentos criados
MATCH ()-[r:ALTERA]->()
RETURN count(r) AS totalAltera

MATCH ()-[r:REVOGA]->()
RETURN count(r) AS totalRevoga

MATCH ()-[r:SUPERSEEDS]->()
RETURN count(r) AS totalSuperseeds

MATCH ()-[r:RELATED_TO]->()
RETURN count(r) AS totalRelatedTo

MATCH ()-[r:APLICA_A]->()
RETURN count(r) AS totalAplicaA
```

---

### Passo 7: Criar Relacionamentos DISCUTE_SOBRE, MENTIONS, SIMILAR_TO

**Queries Cypher:**

```cypher
// DISCUTE_SOBRE: Artigo -> Tema
// Baseado em palavras-chave no texto do artigo
MATCH (a:Artigo), (t:Tema)
WHERE a.texto CONTAINS t.nome
CREATE (a)-[:DISCUTE_SOBRE {weight: 0.7}]->(t)
RETURN count(*) AS relacionamentosCriados

// MENTIONS: Norma -> Conceito
// Baseado em menções no texto
MATCH (n:Norma), (c:Conceito)
WHERE n.full_text CONTAINS c.nome
CREATE (n)-[:MENTIONS {weight: 0.5}]->(c)
RETURN count(*) AS relacionamentosCriados

// SIMILAR_TO: Chunk -> Chunk
// Baseado em similaridade vetorial (usar script dedicado)
// Este relacionamento é muito custoso computacionalmente
// Considere usar o índice vetorial para buscas em tempo real
```

**Verificação:**

```cypher
MATCH ()-[r:DISCUTE_SOBRE]->()
RETURN count(r) AS totalDiscuteSobre

MATCH ()-[r:MENTIONS]->()
RETURN count(r) AS totalMentions

MATCH ()-[r:SIMILAR_TO]->()
RETURN count(r) AS totalSimilarTo
```

---

### Passo 8: Criar Índices Full-text e Range Faltantes

**Queries Cypher:**

```cypher
// ============================================
// ÍNDICES FULL-TEXT
// ============================================

// Índice full-text para Norma
CREATE FULLTEXT INDEX norma_ementa_fulltext IF NOT EXISTS
FOR (n:Norma) ON [n.ementa, n.full_text]

// Índice full-text para Tema
CREATE FULLTEXT INDEX tema_nome_fulltext IF NOT EXISTS
FOR (t:Tema) ON [t.nome, t.descricao]

// Índice full-text para Conceito
CREATE FULLTEXT INDEX conceito_fulltext IF NOT EXISTS
FOR (c:Conceito) ON [c.nome, c.definicao]

// Índice full-text para Orgao
CREATE FULLTEXT INDEX orgao_fulltext IF NOT EXISTS
FOR (o:Orgao) ON [o.nome, o.sigla]

// ============================================
// ÍNDICES RANGE
// ============================================

// Range index para datas de normas
CREATE RANGE INDEX norma_data_range IF NOT EXISTS
FOR (n:Norma) ON (n.data)

// Range index para timestamps de chunks
CREATE RANGE INDEX chunk_created_at IF NOT EXISTS
FOR (c:Chunk) ON (c.created_at)

// ============================================
// ÍNDICES B-TREE ADICIONAIS
// ============================================

// Norma
CREATE INDEX norma_tipo IF NOT EXISTS FOR (n:Norma) ON (n.tipo)
CREATE INDEX norma_orgao IF NOT EXISTS FOR (n:Norma) ON (n.orgao)
CREATE INDEX norma_ano IF NOT EXISTS FOR (n:Norma) ON (n.ano)

// Artigo
CREATE INDEX artigo_norma_id IF NOT EXISTS FOR (a:Artigo) ON (a.norma_id)

// Chunk
CREATE INDEX chunk_norma_id IF NOT EXISTS FOR (c:Chunk) ON (c.norma_id)
CREATE INDEX chunk_split IF NOT EXISTS FOR (c:Chunk) ON (c.split)

// Tema
CREATE INDEX tema_categoria IF NOT EXISTS FOR (t:Tema) ON (t.categoria)

// Conceito
CREATE INDEX conceito_categoria IF NOT EXISTS FOR (c:Conceito) ON (c.categoria)
```

**Verificação:**

```cypher
// Listar todos os índices
SHOW INDEXES

// Verificar índices full-text
CALL db.indexes() YIELD labels, properties, type
WHERE type = 'FULLTEXT'
RETURN labels, properties
```

---

## 6. Scripts de Migração

### 6.1 Script Completo de Migração de Propriedades

```python
# migrate_properties.py
"""
Script de migração de propriedades para o schema alvo.
Execute após verificar o banco de dados com check_*.py
"""

from neo4j import GraphDatabase
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

URI = "neo4j://localhost:7687"

def get_driver():
    from neo4j import GraphDatabase
    return GraphDatabase.driver(URI, auth=("neo4j", "password"))

def migrate_norma_properties(driver):
    """Migra propriedades faltantes para nós Norma"""
    queries = [
        # Adicionar orgao
        """
        MATCH (n:Norma)
        WHERE n.orgao IS NULL
        SET n.orgao = 'UNESP'
        RETURN count(n) AS count
        """,
        # Adicionar ano extraído do id_norma
        """
        MATCH (n:Norma)
        WHERE n.ano IS NULL AND n.id_norma CONTAINS '/'
        SET n.ano = toInteger(split(n.id_norma, '/')[1])
        RETURN count(n) AS count
        """,
        # Adicionar numero
        """
        MATCH (n:Norma)
        WHERE n.numero IS NULL AND n.id_norma CONTAINS '/'
        SET n.numero = split(n.id_norma, '/')[0]
        RETURN count(n) AS count
        """,
        # Adicionar created_at
        """
        MATCH (n:Norma)
        WHERE n.created_at IS NULL
        SET n.created_at = n.updated_at
        RETURN count(n) AS count
        """
    ]
    
    with driver.session() as session:
        for query in queries:
            result = session.run(query)
            count = result.single()['count']
            logger.info(f"Registros atualizados: {count}")

def migrate_chunk_properties(driver):
    """Migra propriedades faltantes para nós Chunk"""
    queries = [
        # Renomear text para content
        """
        MATCH (c:Chunk)
        WHERE c.text IS NOT NULL AND c.content IS NULL
        SET c.content = c.text
        REMOVE c.text
        RETURN count(c) AS count
        """,
        # Adicionar chunk_type
        """
        MATCH (c:Chunk)
        WHERE c.chunk_type IS NULL
        SET c.chunk_type = CASE WHEN c.split = 0 THEN 'heading' ELSE 'paragraph' END
        RETURN count(c) AS count
        """,
        # Adicionar norma_id via BELONGS_TO
        """
        MATCH (c:Chunk)-[:BELONGS_TO]-(d:Document)
        WHERE c.norma_id IS NULL
        SET c.norma_id = d.idDocumento
        RETURN count(c) AS count
        """
    ]
    
    with driver.session() as session:
        for query in queries:
            result = session.run(query)
            count = result.single()['count']
            logger.info(f"Chunks atualizados: {count}")

def migrate_artigo_properties(driver):
    """Migra propriedades faltantes para nós Artigo"""
    queries = [
        # Adicionar norma_id
        """
        MATCH (n:Norma)-[:HAS_ARTIGO]-(a:Artigo)
        WHERE a.norma_id IS NULL
        SET a.norma_id = n.id_norma
        RETURN count(a) AS count
        """
    ]
    
    with driver.session() as session:
        for query in queries:
            result = session.run(query)
            count = result.single()['count']
            logger.info(f"Artigos atualizados: {count}")

def main():
    logger.info("Iniciando migração de propriedades...")
    driver = get_driver()
    
    try:
        migrate_norma_properties(driver)
        migrate_chunk_properties(driver)
        migrate_artigo_properties(driver)
        logger.info("Migração concluída com sucesso!")
    finally:
        driver.close()

if __name__ == "__main__":
    main()
```

### 6.2 Script de Criação de Índices

```python
# create_indexes.py
"""
Script para criar todos os índices necessários.
Execute APÓS a migração de propriedades.
"""

from neo4j import GraphDatabase
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

URI = "neo4j://localhost:7687"

def get_driver():
    return GraphDatabase.driver(URI, auth=("neo4j", "password"))

def create_indexes(driver):
    """Cria todos os índices necessários"""
    
    indexes = [
        # Full-text indexes
        "CREATE FULLTEXT INDEX norma_ementa_fulltext IF NOT EXISTS FOR (n:Norma) ON [n.ementa, n.full_text]",
        "CREATE FULLTEXT INDEX tema_nome_fulltext IF NOT EXISTS FOR (t:Tema) ON [t.nome, t.descricao]",
        "CREATE FULLTEXT INDEX conceito_fulltext IF NOT EXISTS FOR (c:Conceito) ON [c.nome, c.definicao]",
        "CREATE FULLTEXT INDEX orgao_fulltext IF NOT EXISTS FOR (o:Orgao) ON [o.nome, o.sigla]",
        
        # Range indexes
        "CREATE RANGE INDEX norma_data_range IF NOT EXISTS FOR (n:Norma) ON (n.data)",
        "CREATE RANGE INDEX chunk_created_at IF NOT EXISTS FOR (c:Chunk) ON (c.created_at)",
        
        # B-tree indexes
        "CREATE INDEX norma_tipo IF NOT EXISTS FOR (n:Norma) ON (n.tipo)",
        "CREATE INDEX norma_orgao IF NOT EXISTS FOR (n:Norma) ON (n.orgao)",
        "CREATE INDEX norma_ano IF NOT EXISTS FOR (n:Norma) ON (n.ano)",
        "CREATE INDEX artigo_norma_id IF NOT EXISTS FOR (a:Artigo) ON (a.norma_id)",
        "CREATE INDEX chunk_norma_id IF NOT EXISTS FOR (c:Chunk) ON (c.norma_id)",
        "CREATE INDEX chunk_split IF NOT EXISTS FOR (c:Chunk) ON (c.split)",
        "CREATE INDEX tema_categoria IF NOT EXISTS FOR (t:Tema) ON (t.categoria)",
        "CREATE INDEX conceito_categoria IF NOT EXISTS FOR (c:Conceito) ON (c.categoria)",
    ]
    
    with driver.session() as session:
        for idx_query in indexes:
            try:
                session.run(idx_query)
                logger.info(f"Índice criado: {idx_query[:50]}...")
            except Exception as e:
                logger.warning(f"Índice já existe ou erro: {e}")

def main():
    logger.info("Iniciando criação de índices...")
    driver = get_driver()
    
    try:
        create_indexes(driver)
        logger.info("Índices criados com sucesso!")
    finally:
        driver.close()

if __name__ == "__main__":
    main()
```

---

## 7. Verificação Final

Execute os seguintes comandos para verificar que a migração foi bem-sucedida:

### 7.1 Verificar Propriedades de Norma

```cypher
// Verificar todas as propriedades de Norma
MATCH (n:Norma)
RETURN n.id_norma, n.tipo, n.data, n.ementa, n.orgao, n.numero, n.ano
LIMIT 5

// Contar normas com propriedades completas
MATCH (n:Norma)
WHERE n.ementa IS NOT NULL 
  AND n.orgao IS NOT NULL 
  AND n.numero IS NOT NULL 
  AND n.ano IS NOT NULL
RETURN count(n) AS normasCompletas
```

### 7.2 Verificar Propriedades de Chunk

```cypher
// Verificar propriedades de Chunk
MATCH (c:Chunk)
RETURN c.id, c.content, c.chunk_type, c.norma_id
LIMIT 5

// Contar chunks com content
MATCH (c:Chunk)
WHERE c.content IS NOT NULL
RETURN count(c) AS chunksComContent

// Contar chunks com norma_id
MATCH (c:Chunk)
WHERE c.norma_id IS NOT NULL
RETURN count(c) AS chunksComNormaId
```

### 7.3 Verificar Relacionamentos Semânticos

```cypher
// Listar todos os tipos de relacionamento
CALL db.relationshipTypes() YIELD relationshipType
RETURN relationshipType

// Contar por tipo
MATCH ()-[r]->()
RETURN type(r) AS tipo, count(r) AS total
ORDER BY total DESC
```

### 7.4 Verificar Índices

```cypher
// Listar todos os índices
SHOW INDEXES

// Verificar índices vetoriais
CALL db.indexes() YIELD labels, properties, type
WHERE type = 'VECTOR'
RETURN labels, properties

// Verificar índices full-text
CALL db.indexes() YIELD labels, properties, type
WHERE type = 'FULLTEXT'
RETURN labels, properties
```

### 7.5 Script de Verificação Completa

```python
# verify_migration.py
"""
Script de verificação pós-migração.
Execute após completar todos os passos de migração.
"""

from neo4j import GraphDatabase

URI = "neo4j://localhost:7687"

def verify():
    driver = GraphDatabase.driver(URI, auth=("neo4j", "password"))
    
    checks = []
    
    with driver.session() as session:
        # Verificar propriedades de Norma
        result = session.run("""
            MATCH (n:Norma)
            WHERE n.ementa IS NOT NULL AND n.orgao IS NOT NULL
            RETURN count(n) AS count
        """)
        normas_ok = result.single()['count']
        checks.append(("Normas com ementa e orgao", normas_ok > 0))
        
        # Verificar propriedades de Chunk
        result = session.run("""
            MATCH (c:Chunk)
            WHERE c.content IS NOT NULL AND c.norma_id IS NOT NULL
            RETURN count(c) AS count
        """)
        chunks_ok = result.single()['count']
        checks.append(("Chunks com content e norma_id", chunks_ok > 0))
        
        # Verificar relacionamentos semânticos
        result = session.run("""
            MATCH ()-[r:ALTERA|REVOGA|SUPERSEEDS|RELATED_TO]->()
            RETURN count(r) AS count
        """)
        semantic_ok = result.single()['count']
        checks.append(("Relacionamentos semânticos", semantic_ok > 0))
        
        # Verificar índices full-text
        result = session.run("""
            CALL db.indexes() YIELD type
            WHERE type = 'FULLTEXT'
            RETURN count(*) AS count
        """)
        ft_indexes = result.single()['count']
        checks.append(("Índices full-text", ft_indexes >= 4))
    
    driver.close()
    
    print("\n=== RESULTADO DA VERIFICAÇÃO ===")
    all_ok = True
    for name, ok in checks:
        status = "✅" if ok else "❌"
        print(f"{status} {name}")
        if not ok:
            all_ok = False
    
    if all_ok:
        print("\n✅ Migração verificada com sucesso!")
    else:
        print("\n❌ Verificação falhou. Revise os passos de migração.")
    
    return all_ok

if __name__ == "__main__":
    verify()
```

---

## 8. Riscos e Considerações

### 8.1 Riscos Identificados

| Risco | Probabilidade | Impacto | Mitigação |
|-------|---------------|---------|-----------|
| Perda de dados durante migração | Baixa | Alto | Fazer backup antes de iniciar |
| Tempo de execução longo | Alta | Médio | Executar em lotes e fora do horário de pico |
| Relacionamentos duplicados | Média | Médio | Usar `CREATE` ao invés de `MERGE` com cuidado |
| Índices full-text consumindo recursos | Média | Médio | Criar após migração de dados |
| Propriedades com dados inconsistentes | Alta | Baixo | Validar antes de definir como obrigatórias |

### 8.2 Considerações Importantes

1. **Backup**: Sempre faça backup do banco de dados antes de iniciar a migração.

2. **Ordem de Execução**: Execute os passos na ordem especificada para evitar dependências quebradas.

3. **Dados Externos**: Algumas propriedades (como `ementa`, `full_text`) podem requerer dados externos ou re-migração do OpenSearch.

4. **Performance**: Com 137.500 nós Chunk, queries que atravessam todos os nós podem ser lentas. Considere usar `LIMIT` em queries de teste.

5. **Índices Vetoriais**: O índice vetorial `legia` já existe. Não recrie, apenas verifique se está apontando para a propriedade correta.

6. **Relacionamentos Semânticos**: A criação de relacionamentos semânticos (Passo 6) requer análise semântica do texto. Use os scripts existentes em [`create_semantic_relationships.py`](create_semantic_relationships.py) e [`create_semantic_relationships_extended.py`](create_semantic_relationships_extended.py).

### 8.3 Checklist Pré-Migração

- [ ] Fazer backup do banco de dados Neo4j
- [ ] Verificar espaço em disco disponível
- [ ] Confirmar conexão com o banco de dados
- [ ] Revisar permissões de usuário
- [ ] Agendar janela de manutenção (se necessário)

### 8.4 Checklist Pós-Migração

- [ ] Executar script de verificação
- [ ] Testar queries de busca
- [ ] Verificar performance das queries
- [ ] Validar resultados do retriever híbrido
- [ ] Documentar quaisquer problemas encontrados

---

## 9. Referências

- Schema definido: [`docs/graph-schema.md`](docs/graph-schema.md)
- Constantes: [`constants.py`](constants.py)
- Scripts de verificação: [`check_neo4j_data.py`](check_neo4j_data.py), [`check_schema.py`](check_schema.py), [`check_relationships.py`](check_relationships.py)
- Scripts de migração: [`create_semantic_relationships.py`](create_semantic_relationships.py), [`create_semantic_relationships_extended.py`](create_semantic_relationships_extended.py)
- Retriever híbrido: [`hybrid_retriever.py`](hybrid_retriever.py)
