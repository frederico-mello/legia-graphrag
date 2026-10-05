# Guia de Implementação - Sistema GraphRAG Legia

## Índice

1. [Introdução e Visão Geral](#1-introdução-e-visão-geral)
2. [Análise de Requisitos](#2-análise-de-requisitos)
3. [Configuração do Ambiente](#3-configuração-do-ambiente)
4. [Modelagem do Grafo Neo4j](#4-modelagem-do-grafo-neo4j)
5. [Migração de Dados OpenSearch → Neo4j](#5-migração-de-dados-opensearch-→-neo4j)
6. [Enriquecimento do Grafo](#6-enriquecimento-do-grafo)
7. [Criação de Relacionamentos Semânticos](#7-criação-de-relacionamentos-semânticos)
8. [Sistema de Recuperação Híbrida](#8-sistema-de-recuperação-híbrida)
9. [Testes e Validação](#9-testes-e-validação)
10. [Deployment e Manutenção](#10-deployment-e-manutenção)

---

## 1. Introdução e Visão Geral

### 1.1 O que é o Legia GraphRAG?

O **Legia GraphRAG** é um sistema de Recuperação-Augmented Generation (RAG) baseado em grafos de conhecimento, projetado para索引 e consultar legislação universitaria da UNESP. O sistema combina:

- **Busca vetorial semântica** (embeddings de 1024 dimensões com modelo BAAI/bge-m3)
- **Busca por grafo** (padrões Cypher para traversals)
- **Recuperação híbrida** (combinação ponderada de ambos os métodos)

### 1.2 Arquitetura do Sistema

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           LEGIA GRAPHRAG                                 │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────┐     ┌──────────────────┐     ┌─────────────────────┐  │
│  │   OpenSearch│     │   NEO4J          │     │   OLLAMA            │  │
│  │   (leg20)   │────▶│   GraphDB        │     │   (bge-m3:latest)   │  │
│  │   Source    │     │   Destination   │     │   Embeddings        │  │
│  └─────────────┘     └──────────────────┘     └─────────────────────┘  │
│                              ▲                           ▲              │
│                              │                           │              │
│                              │      ┌─────────────┐      │              │
│                              └──────│ Enrichment  │───────┘              │
│                                     │ Pipeline    │                      │
│                                     └─────────────┘                      │
│                                             │                            │
│                                             ▼                            │
│                                     ┌─────────────┐                       │
│                                     │ Semantic   │                       │
│                                     │ Relations  │                       │
│                                     └─────────────┘                       │
│                                             │                            │
│                                             ▼                            │
│  ┌─────────────┐                    ┌─────────────┐                    │
│  │   Gradio    │◀──────────────────│   Hybrid    │                    │
│  │   UI        │                    │   Retriever │                    │
│  └─────────────┘                    └─────────────┘                    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### 1.3 Stack Tecnológico

| Componente | Tecnologia | Versão |
|------------|------------|--------|
| Banco de dados graf | Neo4j | 5.x |
| Busca vetorial | Neo4j Vector Index | - |
| Busca textual | OpenSearch | 2.x |
| Framework UI | Gradio | 6.7+ |
| Embeddings | Ollama (bge-m3:latest) | - |
| ORM Python | neo4j-driver | 5.0+ |
| Gerenciamento | python-dotenv | 1.2.2+ |

---

## 2. Análise de Requisitos

### 2.1 Requisitos Funcionais

| ID | Requisito | Descrição |
|----|-----------|-----------|
| RF-01 | Migração de dados | Migrar documentos do índice OpenSearch `leg20` para Neo4j |
| RF-02 | Criação de nós | Criar nós do tipo Norma, Artigo, Chunk, Tema, Orgao, Conceito |
| RF-03 | Criação de índices | Criar índices B-tree, full-text e vetoriais no Neo4j |
| RF-04 | Geração de embeddings | Gerar embeddings de 1024 dimensões para chunks e temas |
| RF-05 | Extração de artigos | Extrair artigos do texto das normas |
| RF-06 | Extração de temas | Identificar e relacionar temas às normas |
| RF-07 | Relacionamentos semânticos | Criar DISCUTE_SOBRE, MENTIONS e SIMILAR_TO |
| RF-08 | Busca híbrida | Combinar busca vetorial com busca por grafo |
| RF-09 | Interface Gradio | Interface web para consultas |

### 2.2 Requisitos Não-Funcionais

| ID | Requisito | Meta |
|----|-----------|------|
| RNF-01 | Latência | Busca híbrida < 2s |
| RNF-02 | Throughput | Processar 1000 docs/lote |
| RNF-03 | Dimensão embeddings | 1024 dimensões (bge-m3) |
| RNF-04 | Compatibilidade | Python 3.10+, Neo4j 5.x |

### 2.3 Estrutura de Diretórios do Projeto

```
legia-graphrag/
├── docs/                          # Documentação
│   ├── architecture.md            # Arquitetura do sistema
│   ├── graph-schema.md            # Schema do grafo
│   └── ...                        # Guias, ADRs, paper, slides
├── src/                           # Código-fonte (pacote principal)
│   ├── enrich/                    # Pipeline de enriquecimento
│   ├── evaluation/                # Harness de avaliação
│   ├── graph_analysis/            # Análise topológica do grafo
│   ├── migrate_opensearch/        # Migração do OpenSearch
│   ├── prompts/                   # Prompts (agente Cypher)
│   ├── retrieval/                 # Sistema de recuperação
│   ├── semantic/                  # Relacionamentos semânticos
│   ├── utils/                     # Utilitários internos
│   ├── config.py                  # Configuração (LLM, Neo4j, etc.)
│   ├── embedder.py                # Embedder canônico (Ollama)
│   ├── legia_graphrag.py          # Núcleo Gradio (usado por main.py ui)
│   ├── llm_factory.py             # Fábrica de LLMs por provedor
│   ├── ui.py                      # Interface Gradio
│   └── ...                        # checkpoint, constants, rate_limiter etc.
├── scripts/                       # Utilitários avulsos (migração, avaliação, probes)
│   └── utils/                     # Scripts de verificação (check_*)
├── tests/                         # Testes unitários (pytest)
├── data/                          # Dados de entrada e de avaliação
├── openspec/                      # Especificações OpenSpec
├── .env.example                   # Template de configuração
├── .gitignore
├── main.py                        # CLI: migrate, repopulate, enrich, semantic, embeddings, query, ui, status, clear
└── requirements.txt               # Dependências Python
```

---

## 3. Configuração do Ambiente

### 3.1 Pré-requisitos

| Software | Versão Mínima | Instalação |
|----------|---------------|------------|
| Python | 3.10+ | `python --version` |
| Neo4j | 5.0+ | `neo4j --version` |
| Ollama | latest | `ollama --version` |
| pip | 21.0+ | `pip --version` |

### 3.2 Instalação das Dependências

```bash
# 1. Clonar o repositório
git clone https://github.com/frederico-mello/legia-graphrag.git  # privado, requer acesso
cd legia-graphrag

# 2. Criar ambiente virtual (recomendado)
python3 -m venv venv
source venv/bin/activate  # Linux/macOS
# ou
.\venv\Scripts\activate   # Windows

# 3. Instalar dependências
pip install -r requirements.txt
```

### 3.3 Configuração do Arquivo `.env`

Copie o template e configure suas credenciais:

```bash
cp .env.example .env
```

Edite o arquivo `.env` com suas configurações:

```env
# ============================================
# Neo4j Configuration
# ============================================
NEO4J_URI=neo4j+s://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=sua-senha-neo4j-aqui
NEO4J_DATABASE=neo4j

# ============================================
# OpenSearch Configuration
# ============================================
OPENSEARCH_URI=https://ia-opensearch.tools.unesp.br
OPENSEARCH_USER=admin
OPENSEARCH_PASSWORD=sua-senha-opensearch-aqui
OPENSEARCH_INDEX=leg20

# ============================================
# Ollama Embedding Configuration
# ============================================
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_EMBED_MODEL=bge-m3:latest

# ============================================
# Embedding Configuration
# ============================================
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DIMENSION=1024
```

### 3.4 Verificação do Ollama

```bash
# Verificar se o Ollama está em execução
curl http://localhost:11434/api/tags

# Listar modelos disponíveis
ollama list

# Se necessário, baixar o modelo bge-m3
ollama pull bge-m3:latest
```

### 3.5 Verificação do Neo4j

```bash
# Verificar conexão com Neo4j
cypher-shell -u neo4j -p sua-senha "RETURN 1"

# Ou via browser
# https://localhost:7471/browser/
```

---

## 4. Modelagem do Grafo Neo4j

### 4.1 Schema de Nós

Consulte o documento completo em [`docs/graph-schema.md`](graph-schema.md:1) para a definição detalhada.

#### 4.1.1 Nó Norma (Principal)

```cypher
(:Norma {
    id_norma: String,        -- Identificador único (ex: "10.261/1968")
    tipo: String,            -- Tipo (Lei, Decreto, Resolução, etc.)
    data: DateTime,          -- Data de publicação
    ementa: String,          -- Resumo da norma
    full_text: String,        -- Texto completo
    orgao: String,            -- Órgão emissor
    numero: String,           -- Número da norma
    ano: Integer,            -- Ano de publicação
    ementa_embedding: List<Float>,  -- Embedding da ementa (1024d)
    embedding_model: String,  -- Modelo usado
    created_at: DateTime      -- Data de criação no grafo
})
```

#### 4.1.2 Nó Chunk

```cypher
(:Chunk {
    id: String,              -- ID único (ex: "norma-10.261-1968-chunk-001")
    content: String,         -- Texto do chunk
    embedding: List<Float>,  -- Vetor de embedding (1024d)
    embedding_model: String,  -- Modelo usado
    split: Integer,          -- Ordem do chunk no documento
    norma_id: String,         -- FK para norma de origem
    chunk_type: String,       -- Tipo (paragraph, sentence, heading)
    created_at: DateTime
})
```

#### 4.1.3 Nós Secundários

| Nó | Propriedades Principais |
|----|-------------------------|
| Artigo | numero, texto, titulo, incisos, alineas, norma_id |
| Tema | nome, descricao, categoria, embedding |
| Orgao | nome, sigla, tipo, nivel |
| Conceito | nome, definicao, embedding, categoria |
| Keyword | termo, freq_normalizada |

### 4.2 Tipos de Relacionamentos

```
Norma ──HAS_ARTIGO──▶ Artigo
Norma ──REGULAMENTA──▶ Tema
Norma ──ALTERA───────▶ Norma
Norma ──REVOGA───────▶ Norma
Norma ──SUPERSEEDS───▶ Norma
Norma ──APLICA_A─────▶ Orgao
Norma ──RELATED_TO───▶ Norma
Norma ──MENTIONS─────▶ Conceito

Artigo ──DISCUTE_SOBRE──▶ Tema

Chunk ──BELONGS_TO──▶ Norma
Chunk ──NEXT_CHUNK──▶ Chunk
Chunk ──HAS_ARTIGO──▶ Artigo
Chunk ──SIMILAR_TO──▶ Chunk

Conceito ──RELATED_TO──▶ Conceito
```

### 4.3 Pesos dos Relacionamentos

Os pesos são usados na recuperação híbrida para ranquear resultados:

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

Consulte [`src/constants.py`](../src/constants.py:11) para a implementação.

### 4.4 Índices Necessários

#### 4.4.1 Índices Vetoriais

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

// Índice vetorial para Temas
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
```

#### 4.4.2 Índices B-tree

```cypher
// Norma
CREATE INDEX norma_id_norma FOR (n:Norma) ON (n.id_norma)
CREATE INDEX norma_tipo FOR (n:Norma) ON (n.tipo)
CREATE INDEX norma_data FOR (n:Norma) ON (n.data)

// Artigo
CREATE INDEX artigo_numero FOR (n:Artigo) ON (n.numero)
CREATE INDEX artigo_norma_id FOR (n:Artigo) ON (n.norma_id)

// Chunk
CREATE INDEX chunk_id FOR (n:Chunk) ON (n.id)
CREATE INDEX chunk_norma_id FOR (n:Chunk) ON (n.norma_id)

// Tema
CREATE INDEX tema_nome FOR (n:Tema) ON (n.nome)
CREATE INDEX tema_categoria FOR (n:Tema) ON (n.categoria)
```

#### 4.4.3 Índices Full-text

```cypher
CREATE FULLTEXT INDEX norma_ementa_fulltext 
FOR (n:Norma) ON [n.ementa, n.full_text]

CREATE FULLTEXT INDEX tema_nome_fulltext 
FOR (n:Tema) ON [n.nome, n.descricao]

CREATE FULLTEXT INDEX conceito_fulltext 
FOR (n:Conceito) ON [n.nome, n.definicao]
```

#### 4.4.4 Constraints de Unicidade

```cypher
CREATE CONSTRAINT IF NOT EXISTS FOR n:Norma ASSERT n.id_norma IS UNIQUE
CREATE CONSTRAINT IF NOT EXISTS FOR n:Artigo ASSERT n.numero IS UNIQUE
CREATE CONSTRAINT IF NOT EXISTS FOR n:Tema ASSERT n.nome IS UNIQUE
CREATE CONSTRAINT IF NOT EXISTS FOR n:Orgao ASSERT n.nome IS UNIQUE
```

---

## 5. Migração de Dados OpenSearch → Neo4j

### 5.1 Visão Geral do Pipeline de Migração

```
OpenSearch (leg20) → Extractor → Transformer → Neo4j Loader
                        │              │
                        ▼              ▼
                   Textos        Embeddings (1024d)
```

### 5.2 Script de Migração

O script principal de migração é [`scripts/migrate_opensearch_to_neo4j.py`](../scripts/migrate_opensearch_to_neo4j.py:1).

#### 5.2.1 Uso Básico

```bash
# Migração completa com criação de índices
python scripts/migrate_opensearch_to_neo4j.py

# Apenas criar índices (sem migração)
python scripts/migrate_opensearch_to_neo4j.py --create-indexes-only

# Migração com embeddings (requer Ollama)
python scripts/migrate_opensearch_to_neo4j.py --with-embeddings

# Personalizar tamanho do lote
python scripts/migrate_opensearch_to_neo4j.py --batch-size 100
```

#### 5.2.2 Opções da Linha de Comando

| Opção | Descrição | Padrão |
|-------|-----------|--------|
| `--create-indexes-only` | Apenas cria índices, não migra dados | False |
| `--batch-size` | Tamanho do lote de migração | 50 (config.env) |
| `--with-embeddings` | Inclui embeddings na migração | False |

### 5.3 Classes Principais de Migração

#### 5.3.1 OpenSearchClient

Responsável por extrair dados do OpenSearch:

```python
from src.migrate_opensearch.opensearch_client import OpenSearchClient

client = OpenSearchClient(
    uri="https://localhost:9200",
    user="admin",
    password="senha",
    index="leg20"
)

# Iterar sobre todos os documentos
for doc in client.scroll_all(batch_size=100):
    print(doc['_id'], doc['_source'])
```

Localização: [`scripts/migrate_opensearch_to_neo4j.py:86`](../scripts/migrate_opensearch_to_neo4j.py:86)

#### 5.3.2 Neo4jWriter

Responsável por escrever dados no Neo4j:

```python
from scripts.migrate_opensearch_to_neo4j import Neo4jWriter

writer = Neo4jWriter(
    uri="neo4j+s://localhost:7687",
    user="neo4j",
    password="senha"
)

# Criar índices
writer.create_indexes(vector_dimension=1024)

# Escrever uma norma
norma_data = {
    'id_norma': '10.261/1968',
    'tipo': 'Lei',
    'data': '1968-07-04',
    'ementa': 'Dispõe sobre...',
    'text': 'Art. 1º...'
}
writer.write_norma(norma_data, stats)
```

Localização: [`scripts/migrate_opensearch_to_neo4j.py:220`](../scripts/migrate_opensearch_to_neo4j.py:220)

#### 5.3.3 MigrationPipeline

Orquestra todo o processo:

```python
from scripts.migrate_opensearch_to_neo4j import MigrationPipeline

pipeline = MigrationPipeline(
    os_uri="https://localhost:9200",
    os_user="admin",
    os_password="senha",
    os_index="leg20",
    neo4j_uri="neo4j+s://localhost:7687",
    neo4j_user="neo4j",
    neo4j_password="senha",
    batch_size=50
)

# Executar migração
stats = pipeline.run(
    create_indexes=True,
    use_embeddings=False
)

print(f"Normas: {stats.normas_created}")
print(f"Chunks: {stats.chunks_created}")
print(f"Artigos: {stats.artigos_created}")
```

Localização: [`scripts/migrate_opensearch_to_neo4j.py:788`](../scripts/migrate_opensearch_to_neo4j.py:788)

### 5.4 Processamento de Texto

#### 5.4.1 Extração de Artigos

O método [`Neo4jWriter._extract_artigos()`](../scripts/migrate_opensearch_to_neo4j.py:564) extrai artigos do texto da norma:

```python
artigos = Neo4jWriter._extract_artigos(texto)
# Retorna: {'1': {'texto': '...', 'titulo': '...', 'incisos': [...], 'alineas': [...]}}
```

Padrões reconhecidos:
- `Art. 1º.` ou `Artigo 1.`
- `§ 1º.` (parágrafos)
- Incisos: `I -`, `II -`, `1 -`, etc.
- Alíneas: `a)`, `b)`, etc.

#### 5.4.2 Divisão em Chunks

O método [`Neo4jWriter._split_into_chunks()`](../scripts/migrate_opensearch_to_neo4j.py:645) divide o texto em chunks:

```python
chunks = Neo4jWriter._split_into_chunks(texto, chunk_size=500)
# Retorna: ['chunk1', 'chunk2', 'chunk3']
```

Estratégia:
1. Divide por parágrafos (`\n\n+`)
2. Se parágrafo > chunk_size, divide por sentenças
3. Mantém contexto com overlap mínimo

#### 5.4.3 Extração de Temas

O método [`Neo4jWriter._extract_temas()`](../scripts/migrate_opensearch_to_neo4j.py:692) identifica temas:

```python
temas = Neo4jWriter._extract_temas(texto)
# Retorna: ['pós-graduação', 'pesquisa', 'ensino']
```

Mapeamento de temas disponíveis:
- pós-graduação, graduação, extensão, pesquisa
- estágio, docência, administração, orçamento
- biblioteca, transparência, sustentabilidade
- saúde, tecnologia, inovação, concurso, bolsa

### 5.5 Estatísticas de Migração

A classe `MigrationStats` ([`scripts/migrate_opensearch_to_neo4j.py:69`](../scripts/migrate_opensearch_to_neo4j.py:69)) tracking:

```python
@dataclass
class MigrationStats:
    normas_created: int = 0
    chunks_created: int = 0
    artigos_created: int = 0
    temas_created: int = 0
    orgaos_created: int = 0
    relationships_created: int = 0
    errors: int = 0
    batches_processed: int = 0
```

### 5.6 Logging e Monitoramento

O script usa logging configurável:

```bash
# Ver logs detalhados
python scripts/migrate_opensearch_to_neo4j.py 2>&1 | tee migration.log

# Apenas erros
python scripts/migrate_opensearch_to_neo4j.py --log-level ERROR
```

---

## 6. Enriquecimento do Grafo

### 6.1 Visão Geral do Pipeline

O enriquecimento é executado via CLI em [`src/enrich/cli.py`](../src/enrich/cli.py:1):

```bash
python main.py enrich
```

O pipeline executa em ordem:

1. **Criar constraints** (unicidade)
2. **Criar índices** (B-tree, full-text, vetoriais)
3. **Enriquecer normas**
4. **Extrair artigos** dos chunks
5. **Criar temas**
6. **Criar órgãos**
7. **Extrair keywords** (TF-IDF)
8. **Criar relacionamentos Norma-Norma**
9. **Gerar embeddings** (Chunks)
10. **Gerar embeddings** (Temas)

### 6.2 Opções do CLI de Enriquecimento

```bash
# Executar enriquecimento completo
python main.py enrich

# Pular geração de embeddings
python main.py enrich --skip-embeddings

# Pular extração de artigos
python main.py enrich --skip-articles

# Pular keywords
python main.py enrich --skip-keywords

# Pular relacionamentos Norma-Norma
python main.py enrich --skip-norma-relationships
```

### 6.3 Constraints e Índices

Criados via [`src/enrich/constraints.py`](../src/enrich/constraints.py:1):

```python
from src.enrich.constraints import create_constraints, create_keyword_indexes, create_vector_indexes

# Constraints de unicidade
create_constraints(driver)

# Índices para Keywords
create_keyword_indexes(driver)

# Índices vetoriais
create_vector_indexes(driver)
```

### 6.4 Extração de Artigos

Via [`src/enrich/articles.py`](../src/enrich/articles.py:1):

```python
from src.enrich.articles import extract_articles_batch

# Extrai artigos de todos os chunks
count = extract_articles_batch(driver)
print(f"{count} artigos criados")
```

Processo:
1. Itera sobre todos os chunks com conteúdo
2. Usa patterns de [`src/enrich/patterns.py`](../src/enrich/patterns.py:1) para extrair artigos
3. Cria nós Artigo via MERGE (evita duplicatas)
4. Cria relacionamentos HAS_ARTIGO

### 6.5 Geração de Embeddings

Via [`src/enrich/embeddings.py`](../src/enrich/embeddings.py:1):

```python
from src.enrich.embeddings import generate_chunk_embeddings, generate_tema_embeddings
from embedder import OllamaEmbedder

embedder = OllamaEmbedder()

# Embeddings para Chunks
generate_chunk_embeddings(driver, embedder)

# Embeddings para Temas
generate_tema_embeddings(driver, embedder)
```

**Configurações:**
- Batch size: 25 chunks por vez
- Modelo: `bge-m3:latest` (1024 dimensões)
- Timeout: 120s por chamada API

### 6.6 Temas e Órgãos

Criados via [`src/enrich/themes.py`](../src/enrich/themes.py:1):

```python
from src.enrich.themes import enrich_themes, enrich_orgaos

# Criar temas predefinidos
enrich_themes(driver)

# Criar órgãos predefinidos
enrich_orgaos(driver)
```

**Temas disponíveis:**
```python
themes = [
    "pos-graduacao", "extensao", "pesquisa", "iniciacao_didactica",
    "estudos_de_posgraduacao", "regimento_da_unesp", "regulamento_do_grace",
    "regulamento_da_pgs", "programa_de_posgraduacao", "capacicao",
    # ... mais 20 temas
]
```

---

## 7. Criação de Relacionamentos Semânticos

### 7.1 CLI de Relacionamentos Semânticos

Via [`src/semantic/cli.py`](../src/semantic/cli.py:1):

```bash
# Criar todos os tipos de relacionamentos
python main.py semantic

# Com threshold customizado
python main.py semantic --similarity-threshold 0.85

# Pular tipos específicos
python main.py semantic --skip-discute-sobre --skip-mentions
```

### 7.2 DISCUTE_SOBRE (Artigo → Tema)

Via [`src/semantic/discute.py`](../src/semantic/discute.py:1):

```python
from src.semantic.discute import create_discute_sobre_relationships

count = create_discute_sobre_relationships(driver)
print(f"{count} relacionamentos DISCUTE_SOBRE criados")
```

**Lógica:**
1. Para cada artigo, busca todos os chunks relacionados
2. Combina os textos
3. Verifica se o nome do tema aparece no texto
4. Se aparecer, cria relacionamento com peso 0.7

### 7.3 MENTIONS (Norma → Conceito)

Via [`src/semantic/mentions.py`](../src/semantic/mentions.py:1):

```python
from src.semantic.mentions import create_mentions_relationships

count = create_mentions_relationships(driver)
print(f"{count} relacionamentos MENTIONS criados")
```

**Lógica:**
1. Para cada norma, busca chunks relacionados
2. Combina título + textos
3. Verifica se nome do conceito aparece
4. Se aparecer, cria relacionamento com peso 0.5

### 7.4 SIMILAR_TO (Chunk → Chunk)

Via [`src/semantic/similarity.py`](../src/semantic/similarity.py:1):

```python
from src.semantic.similarity import create_similar_to_relationships

count = create_similar_to_relationships(
    driver,
    embedder=embedder,
    threshold=0.8,
    max_pairs=10000,
    batch_size=100
)
print(f"{count} relacionamentos SIMILAR_TO criados")
```

**Parâmetros:**

| Parâmetro | Padrão | Descrição |
|-----------|--------|-----------|
| `threshold` | 0.8 | Limiar mínimo de similaridade (cosine) |
| `max_pairs` | 10000 | Número máximo de pares a criar |
| `batch_size` | 100 | Tamanho do batch para embeddings |

**Lógica:**
1. Gera embeddings para todos os chunks
2. Compara pares usando similaridade de cosseno
3. Se similarity >= threshold, cria relacionamento
4. Armazena score de similaridade na propriedade `r.similarity`

---

## 8. Sistema de Recuperação Híbrida

### 8.1 Arquitetura do Sistema Híbrido

```
Query → Embedding → Busca Vetorial (top-k)
         │
         └──────────────→ Extração de Entidades → Busca por Grafo
                              │
                              ▼
                     Combinação Ponderada (alpha × vector + beta × graph)
                              │
                              ▼
                          Reranking → Resultados Finais
```

### 8.2 Uso do Hybrid Retriever

Via [`src/retrieval/hybrid.py`](../src/retrieval/hybrid.py:1):

```python
from src.retrieval.hybrid import hybrid_retrieve
from embedder import OllamaEmbedder

embedder = OllamaEmbedder()

results, metadata = hybrid_retrieve(
    driver=driver,
    vector_index_name="chunk_embedding_index",
    embedder=embedder,
    query_text="Quais são as normas sobre pós-graduação?",
    top_k=10,
    alpha=0.6,   # Peso vetorial
    beta=0.4     # Peso grafo
)

for r in results:
    print(f"ID: {r['id']}, Score: {r.get('final_score', 0):.3f}")
```

### 8.3 Extração de Entidades

Via [`src/retrieval/entities.py`](../src/retrieval/entities.py:1):

```python
from src.retrieval.entities import extract_entities, identify_entity_type

# Extrair entidades da query
entities = extract_entities("Artigo 10 da lei 5.728/2024")
# Retorna: ['artigo:10', 'norma:5.728/2024']

# Identificar tipo no grafo
entity_type = identify_entity_type(driver, "artigo:10")
# Retorna: 'Artigo'
```

**Padrões de extração:**
- Artigos: `artigo X`, `art. X`, `§ X`
- Normas: `Lei X.Y/Z`, `Decreto n. X.Y/Z`, `Resolução XYZ/2024`
- Temas: mapeamento de termos comuns

### 8.4 Queries Cypher

Via [`src/retrieval/cypher.py`](../src/retrieval/cypher.py:1):

```python
from src.retrieval.cypher import execute_cypher_queries

results = execute_cypher_queries(driver, query_text, entities)
# Retorna estrutura com article_connections, theme_norms, etc.
```

**Queries executadas por tipo de entidade:**

| Entidade | Query |
|----------|-------|
| Artigo | `MATCH (a:Artigo {numero: $artigo})-[:HAS_ARTIGO]-(n:Norma)` |
| Norma | `MATCH (n:Norma {id_norma: $norma_id})-[:ALTERA\|REVOGA]-(other)` |
| Tema | `MATCH (t:Tema)-[:REGULAMENTA]-(n:Norma) WHERE t.nome =~ $pattern` |
| Órgão | `MATCH (o:Orgao {nome: $orgao})-[:APLICA_A]-(n:Norma)-[*1..2]-(other)` |

### 8.5 Parâmetros de Ponderação

Via [`src/retrieval/constants.py`](../src/retrieval/constants.py:1):

```python
DEFAULT_ALPHA = 0.6  # Peso vetorial
DEFAULT_BETA = 0.4   # Peso grafo
```

**Ajustável por tipo de consulta:**

| Tipo | alpha | beta |
|------|-------|------|
| semantic | 0.8 | 0.2 |
| structural | 0.3 | 0.7 |
| hybrid | 0.6 | 0.4 |

### 8.6 Reranking

Via [`src/retrieval/ranking.py`](../src/retrieval/ranking.py:1):

```python
from src.retrieval.ranking import rerank_hybrid

reranked = rerank_hybrid(
    vector_chunks,  # Resultados da busca vetorial
    graph_chunks,   # Resultados da busca por grafo
    alpha=0.6,
    beta=0.4,
    top_k=10
)
```

**Processo:**
1. Normalização Min-Max dos scores
2. Combinação ponderada: `final_score = alpha × vector + beta × graph`
3. Deduplicação por ID
4. Ordenação por score final

---

## 9. Testes e Validação

### 9.1 Testes Unitários

Executar testes do módulo retrieval:

```bash
# Todos os testes
python -m pytest tests/ -v

# Testes específicos
python -m pytest tests/test_hybrid_retriever.py -v

# Com cobertura
python -m pytest tests/ --cov=src --cov-report=html
```

**Testes disponíveis:**

| Arquivo | Cobertura |
|---------|-----------|
| [`tests/test_hybrid_retriever.py`](../tests/test_hybrid_retriever.py:1) | Extração de entidades, normalização, reranking |
| [`tests/test_vector_retriever.py`](../tests/test_vector_retriever.py:1) | VectorRetriever do neo4j-graphrag |

### 9.2 Teste de Integração

```python
# teste_vector_retriever.py
from src.legia_graphrag import setup_neo4j_connection
from neo4j_graphrag.retrievers import VectorRetriever
from neo4j_graphrag.embeddings import OpenAIEmbeddings

embedder = OpenAIEmbeddings(
    model='openai/text-embedding-3-small',
    api_key=OPENROUTER_API_KEY,
    base_url=OPENROUTER_API_URL
)

driver = setup_neo4j_connection()
retriever = VectorRetriever(driver, 'legia', embedder)

result = retriever.search(query_text='O que é legia', top_k=5)
```

### 9.3 Verificação do Schema

Use os scripts de verificação em `scripts/utils/`:

```bash
# Verificar status do grafo
python scripts/utils/check_graph_status.py

# Verificar schema
python scripts/utils/check_schema.py

# Verificar relacionamentos
python scripts/utils/check_relationships.py

# Verificar propriedades de normas
python scripts/utils/check_norma_properties.py
```

### 9.4 Teste de Carga

```bash
# Simular múltiplas queries
for i in {1..100}; do
    python -c "from src.retrieval.hybrid import hybrid_retrieve; \
        hybrid_retrieve(driver, 'legia', embedder, 'test query $i')"
done
```

### 9.5 Validação de Embeddings

```python
# Verificar se embeddings foram gerados
from neo4j import GraphDatabase

driver = GraphDatabase.driver("neo4j+s://localhost:7687", auth=("neo4j", "senha"))
with driver.session() as session:
    result = session.run("""
        MATCH (c:Chunk) 
        WHERE c.embedding IS NOT NULL 
        RETURN count(c) AS count
    """)
    print(f"Chunks com embedding: {result.single()['count']}")
```

---

## 10. Deployment e Manutenção

### 10.1 Configuração de Produção

#### 10.1.1 Neo4j em Produção

```yaml
# neo4j.conf

# Memória para índices vetoriais (4GB para ~1M embeddings)
server.memory.off_heap.max_size=4G

# Índices full-text com analyzer português
dbms.index.fulltext.default_analyzer=Portuguese
dbms.index.fulltext.eventually_consistent_index_stale_percentage_threshold=15

# Transaction settings
db.transaction.timeout=30s
db.transaction.concurrent.locking.enabled=true
```

#### 10.1.2 Variáveis de Ambiente

```env
# Production .env
NEO4J_URI=neo4j+s://production.server:7687
NEO4J_PASSWORD=secure-password-here
OLLAMA_BASE_URL=https://ollama.internal.unesp.br
OLLAMA_VERIFY_SSL=true
OPENSEARCH_URI=https://opensearch.internal.unesp.br
RATE_LIMIT_MAX=10
RATE_LIMIT_WINDOW=60
```

### 10.2 Monitoramento

#### 10.2.1 Verificação de Saúde dos Índices

```cypher
// Verificar status dos índices
SHOW INDEXES YIELD name, type, state, populationPercent

// Verificar uso de memória vetorial
CALL db.index.vector.queryNodes('chunk_embedding_index', 10, $dummy_embedding)
RETURN "Índice vetorial OK"

// Estatísticas do grafo
CALL dbms.components() YIELD name, version
RETURN name, version
```

#### 10.2.2 Queries de Diagnóstico

```cypher
// Contagem de nós por label
MATCH (n) RETURN labels(n)[0] AS label, count(*) AS count ORDER BY count DESC

// Relacionamentos mais comuns
MATCH ()-[r]->() RETURN type(r) AS rel_type, count(*) AS count ORDER BY count DESC

// Nós sem embedding
MATCH (c:Chunk) WHERE c.embedding IS NULL RETURN count(c) AS missing

// Embeddings pendentes
MATCH (t:Tema) WHERE t.embedding IS NULL RETURN count(t) AS missing
```

### 10.3 Backup e Restore

```bash
# Backup do Neo4j
neo4j-admin database backup neo4j --backup-path=/backups/legia-$(date +%Y%m%d)

# Restore
neo4j-admin database restore --backup-path=/backups/legia-20240101 --database=neo4j
```

### 10.4 Troubleshooting Comum

| Problema | Solução |
|----------|--------|
| `OLLAMA_BASE_URL não configurada` | Verificar variável no `.env` |
|Embedding timeout | Aumentar timeout em [`src/embedder.py:168`](../src/embedder.py:168) |
|Índice vetorial não encontrado | Executar `CREATE INDEX` novamente |
|Chunks sem embedding | Executar `python main.py enrich` |
|Query Cypher lenta | Verificar se índices B-tree existem |

### 10.5脚本 de Limpeza

Para recomeçar a migração:

```bash
# Limpar todos os dados do Neo4j
python clear_neo4j.py

# Limpar apenas relacionamentos
# (manter nós e índices)
```

Consulte [`scripts/utils/clear_neo4j.py`](../scripts/utils/clear_neo4j.py:1) para implementação.

### 10.6 Atualização de Embeddings

Para regenerar embeddings de todos os chunks:

```bash
# 1. Limpar embeddings existentes
python -c "
from neo4j import GraphDatabase
driver = GraphDatabase.driver('neo4j+s://localhost:7687', auth=('neo4j', 'senha'))
with driver.session() as session:
    session.run('MATCH (c:Chunk) SET c.embedding = NULL')
    session.run('MATCH (t:Tema) SET t.embedding = NULL')
driver.close()
"

# 2. Regenerar
python main.py enrich --skip-articles --skip-keywords
```

---

## Apêndice A: Comandos Rápidos de Referência

### Migração

```bash
# Criar apenas índices
python scripts/migrate_opensearch_to_neo4j.py --create-indexes-only

# Migração completa
python scripts/migrate_opensearch_to_neo4j.py --batch-size 100 --with-embeddings
```

### Enriquecimento

```bash
# Completo
python main.py enrich

# Sem embeddings (mais rápido)
python main.py enrich --skip-embeddings
```

### Relacionamentos Semânticos

```bash
# Completo
python main.py semantic

# Com threshold customizado
python main.py semantic --similarity-threshold 0.85
```

### Interface Gradio

```bash
# Iniciar interface
python main.py ui

# Acessar: http://localhost:7860
```

---

## Apêndice B: Estrutura de Arquivos de Configuração

### `.env` (Produção)

```env
# ============================================
# Neo4j
# ============================================
NEO4J_URI=neo4j+s://prod.unesp.br:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=${NEO4J_PASSWORD}

# ============================================
# OpenSearch
# ============================================
OPENSEARCH_URI=https://opensearch.unesp.br
OPENSEARCH_USER=admin
OPENSEARCH_PASSWORD=${OPENSEARCH_PASSWORD}
OPENSEARCH_INDEX=leg20

# ============================================
# Ollama
# ============================================
OLLAMA_BASE_URL=https://ollama.internal.unesp.br
OLLAMA_EMBED_MODEL=bge-m3:latest

# ============================================
# Busca Híbrida
# ============================================
HYBRID_ALPHA=0.6
HYBRID_BETA=0.4

# ============================================
# Rate Limiting
# ============================================
RATE_LIMIT_MAX=10
RATE_LIMIT_WINDOW=60
```

---

## Apêndice C: Glossário

| Termo | Definição |
|-------|-----------|
| Chunk | Fragmento de texto de uma norma com embedding vetorial |
| Embedding | Representação vetorial de texto (1024 dimensões) |
| GraphRAG | Retrieval-Augmented Generation baseado em grafos |
| Hybrid Retrieval | Combinação de busca vetorial + busca por grafo |
| Similarity Threshold | Limiar mínimo de similaridade para criar relacionamentos SIMILAR_TO |
| PIT (Point-In-Time) | API do OpenSearch para iteração eficiente de documentos |

---

*Versão do schema: 1.0*
*Modelo de embedding: BAAI/bge-m3 (1024 dimensões)*