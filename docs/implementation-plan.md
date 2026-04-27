# Plano de Implementação - Correções do GraphRAG Legia

Este documento detalha o plano de implementação para corrigir as lacunas identificadas na análise do sistema GraphRAG Legia.

---

## 1. Correções de Alta Prioridade

### 1.1 Unificar pesos dos relacionamentos em constante compartilhada

**Descrição:** Os pesos dos relacionamentos estão definidos em locais diferentes com valores inconsistentes entre [`hybrid_retriever.py:18-24`](hybrid_retriever.py:18) e [`docs/graph-schema.md:237-259`](docs/graph-schema.md:237).

**Arquivos afetados:**
- `hybrid_retriever.py`
- `docs/graph-schema.md`
- `legia_graphrag.py` (opcional)

**Passos de implementação:**
- [ ] Criar módulo `constants.py` com a constante `RELATION_WEIGHTS` unificada
- [ ] Definir valores conforme schema oficial (graph-schema.md)
- [ ] Atualizar `hybrid_retriever.py` para importar do novo módulo
- [ ] Remover duplicação de `RELATION_WEIGHTS` em `hybrid_retriever.py`

**Tabela de pesos oficial:**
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

**Critérios de aceitação:**
- [ ] Constante `RELATION_WEIGHTS` definida em único local (`constants.py`)
- [ ] Valores correspondentes ao schema oficial
- [ ] `hybrid_retriever.py` importa do módulo compartilhado
- [ ] Sem duplicação de definições

---

### 1.2 Padronizar dimensões do embedding (1024d vs 1536d)

**Descrição:** Existe inconsistência entre [`legia_graphrag.py:35`](legia_graphrag.py:35) (1536d) e [`migrate_opensearch_to_neo4j.py:60`](migrate_opensearch_to_neo4j.py:60) (1024d). O schema oficial define 1024d para BAAI/bge-m3.

**Arquivos afetados:**
- `legia_graphrag.py`
- `migrate_opensearch_to_neo4j.py`
- `sentence_transformers_embedder.py` (se existir)
- `openrouter_embedder.py`

**Passos de implementação:**
- [ ] Verificar qual modelo está sendo usado atualmente (BAAI/bge-m3 = 1024d)
- [ ] Atualizar `EMBEDDING_DIMENSIONS` para 1024 em `legia_graphrag.py`
- [ ] Garantir consistência em todos os arquivos
- [ ] Atualizar variável de ambiente `EMBEDDING_DIMENSION` se necessário

**Critérios de aceitação:**
- [ ] `EMBEDDING_DIMENSIONS = 1024` em `legia_graphrag.py`
- [ ] `EMBEDDING_DIMENSION = 1024` em `migrate_opensearch_to_neo4j.py`
- [ ] Comentário indicando modelo BAAI/bge-m3
- [ ] Índices vetoriais criados com 1024 dimensões

---

### 1.3 Completar propriedades dos nós existentes

**Descrição:** Verificar e completar propriedades dos nós Norma, Artigo, Tema e Orgao conforme schema.

**Arquivos afetados:**
- `migrate_opensearch_to_neo4j.py`
- `enrich_graph.py`

**Passos de implementação:**

#### Norma
- [ ] Verificar `ementa_embedding` (1024d) - não implementado em migrate
- [ ] Verificar `created_at` - não implementado
- [ ] Adicionar se necessário

#### Artigo
- [ ] Verificar `incisos` e `alineas` - não implementado
- [ ] Verificar `titulo` - não implementado
- [ ] Adicionar se necessário

#### Tema
- [ ] Verificar `descricao` - não implementado
- [ ] Verificar `categoria` - não implementado
- [ ] Verificar `embedding` - não implementado

#### Orgao
- [ ] Verificar `tipo` - não implementado
- [ ] Verificar `nivel` - não implementado
- [ ] Verificar `sigla` - não implementado

**Critérios de aceitação:**
- [ ] Nós Norma com todas propriedades do schema
- [ ] Nós Artigo com todas propriedades do schema
- [ ] Nós Tema com todas propriedades do schema
- [ ] Nós Orgao com todas propriedades do schema

---

### 1.4 Adicionar índices full-text

**Descrição:** O schema define índices full-text em [`docs/graph-schema.md:346-361`](docs/graph-schema.md:346) mas não estão implementados.

**Arquivos afetados:**
- `migrate_opensearch_to_neo4j.py`
- `neo4j_utils.py` (se existir)

**Passos de implementação:**
- [ ] Adicionar criação de `norma_ementa_fulltext` (ementa + full_text)
- [ ] Adicionar criação de `tema_nome_fulltext` (nome + descricao)
- [ ] Adicionar criação de `conceito_fulltext` (nome + definicao)
- [ ] Adicionar criação de `orgao_fulltext` (nome + sigla)
- [ ] Integrar na função `create_indexes()` de `migrate_opensearch_to_neo4j.py`

**Cypher necessário:**
```cypher
CREATE FULLTEXT INDEX norma_ementa_fulltext 
FOR (n:Norma) ON [n.ementa, n.full_text]

CREATE FULLTEXT INDEX tema_nome_fulltext 
FOR (n:Tema) ON [n.nome, n.descricao]

CREATE FULLTEXT INDEX conceito_fulltext 
FOR (n:Conceito) ON [n.nome, n.definicao]

CREATE FULLTEXT INDEX orgao_fulltext 
FOR (n:Orgao) ON [n.nome, n.sigla]
```

**Critérios de aceitação:**
- [ ] 4 índices full-text criados
- [ ] Integração na função `create_indexes()`
- [ ] Queries de teste funcionais

---

## 2. Correções de Média Prioridade

### 2.1 Criar relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS)

**Descrição:** Relacionamentos entre normas para tracking de alterações legislativas.

**Arquivos afetados:**
- `enrich_graph.py`
- `migrate_opensearch_to_neo4j.py`

**Passos de implementação:**
- [ ] Implementar extração de referências "altera a Lei X.Y/Z" do texto
- [ ] Implementar extração de referências "revoga a Lei X.Y/Z" do texto
- [ ] Implementar extração de referências "superseeds" (substituição tácita)
- [ ] Criar relacionamentos `(:Norma)-[:ALTERA]->(:Norma)`
- [ ] Criar relacionamentos `(:Norma)-[:REVOGA]->(:Norma)`
- [ ] Criar relacionamentos `(:Norma)-[:SUPERSEEDS]->(:Norma)`

**Critérios de aceitação:**
- [ ] Relacionamentos `ALTERA` criados entre normas
- [ ] Relacionamentos `REVOGA` criados entre normas
- [ ] Relacionamentos `SUPERSEEDS` criados entre normas
- [ ] Pesos configurados (0.8, 0.9, 0.7)

---

### 2.2 Implementar NEXT_CHUNK

**Descrição:** Relacionamento para encadear chunks sequencialmente no documento.

**Arquivos afetados:**
- `migrate_opensearch_to_neo4j.py`

**Passos de implementação:**
- [ ] Na criação de chunks, ordenar por `split`
- [ ] Criar `(:Chunk)-[:NEXT_CHUNK]->(:Chunk)` entre chunks da mesma norma
- [ ] Configurar peso 0.3 no `RELATION_WEIGHTS`

**Critérios de aceitação:**
- [ ] Chunks ordenados por `split` no momento da criação
- [ ] Relacionamentos `NEXT_CHUNK` criados
- [ ] Peso configurado em `RELATION_WEIGHTS`

---

### 2.3 Adicionar índices range

**Descrição:** Índices de range para datas conforme schema.

**Arquivos afetados:**
- `migrate_opensearch_to_neo4j.py`

**Passos de implementação:**
- [ ] Adicionar `norma_data_range` para `n.data`
- [ ] Adicionar `chunk_created_at` para `n.created_at`
- [ ] Integrar na função `create_indexes()`

**Critérios de aceitação:**
- [ ] Índice range para `Norma.data`
- [ ] Índice range para `Chunk.created_at`
- [ ] Queries de range por data funcionando

---

### 2.4 Completar propriedades de Tema e Orgao

**Descrição:** Adicionar propriedades faltantes para nós Tema e Orgao.

**Arquivos afetados:**
- `enrich_graph.py`
- `migrate_opensearch_to_neo4j.py`

**Passos de implementação:**

#### Tema
- [ ] Adicionar `descricao` (String)
- [ ] Adicionar `categoria` (String: ensino, pesquisa, extensão)
- [ ] Adicionar `embedding` (1024d) para busca vetorial

#### Orgao
- [ ] Adicionar `sigla` (String)
- [ ] Adicionar `tipo` (String: Pró-reitoria, Faculdade, Instituto)
- [ ] Adicionar `nivel` (Integer)

**Critérios de aceitação:**
- [ ] Nós Tema com `descricao`, `categoria`, `embedding`
- [ ] Nós Orgao com `sigla`, `tipo`, `nivel`
- [ ] Índices B-tree atualizados

---

## 3. Correções de Baixa Prioridade

### 3.1 Implementar nó Conceito com embedding

**Descrição:** Criar nó Conceito para conceitos jurídicos/administrativos extraídos.

**Arquivos afetados:**
- `enrich_graph.py`
- `create_semantic_relationships.py` (se existir)

**Passos de implementação:**
- [ ] Definir label `Conceito` com propriedades:
  - `nome` (String)
  - `definicao` (String)
  - `embedding` (1024d)
  - `categoria` (String)
- [ ] Implementar extração de conceitos via LLM
- [ ] Criar índice vetorial para `Conceito.embedding`
- [ ] Criar índice B-tree para `Conceito.nome`
- [ ] Criar índice full-text para `Conceito.nome` + `Conceito.definicao`

**Critérios de aceitação:**
- [ ] Nós Conceito criados com embedding
- [ ] Índice vetorial `conceito_embedding_index` criado
- [ ] Relacionamento `MENTIONS` implementado

---

### 3.2 Implementar nó Keyword

**Descrição:** Criar nó Keyword para busca por palavras-chave.

**Arquivos afetados:**
- `enrich_graph.py`

**Passos de implementação:**
- [ ] Definir label `Keyword` com propriedades:
  - `termo` (String)
  - `freq_normalizada` (Float)
- [ ] Implementar extração de keywords via TF-IDF ou LLM
- [ ] Criar índice B-tree para `Keyword.termo`
- [ ] Criar índice full-text para `Keyword.termo`

**Critérios de aceitação:**
- [ ] Nós Keyword criados
- [ ] Índice B-tree para `Keyword.termo`
- [ ] Índice full-text para `Keyword.termo`

---

### 3.3 Implementar nó Document

**Descrição:** Criar nó Document conforme schema.

**Arquivos afetados:**
- `migrate_opensearch_to_neo4j.py`

**Passos de implementação:**
- [ ] Verificar se Document já existe (pode já estar em `enrich_graph.py`)
- [ ] Definir label `Document` com propriedades:
  - `idDocumento` (String)
  - `titulo` (String)
  - `texto` (String)
- [ ] Relacionamento `GENERATES` para Chunk

**Critérios de aceitação:**
- [ ] Nós Document com propriedades corretas
- [ ] Relacionamento `GENERATES` implementado

---

### 3.4 Implementar relacionamentos DISCUTE_SOBRE, MENTIONS, SIMILAR_TO

**Descrição:** Criar relacionamentos semânticos para busca.

**Arquivos afetados:**
- `enrich_graph.py`
- `create_semantic_relationships.py`

**Passos de implementação:**

#### DISCUTE_SOBRE (Artigo → Tema)
- [ ] Extrair temas mencionados em artigos
- [ ] Criar `(:Artigo)-[:DISCUTE_SOBRE]->(:Tema)`
- [ ] Configurar peso 0.7

#### MENTIONS (Norma → Conceito)
- [ ] Extrair conceitos mencionados em normas
- [ ] Criar `(:Norma)-[:MENTIONS]->(:Conceito)`
- [ ] Configurar peso 0.5

#### SIMILAR_TO (Chunk → Chunk)
- [ ] Calcular similaridade entre chunks via embedding
- [ ] Criar `(:Chunk)-[:SIMILAR_TO]->(:Chunk)` para chunks similares
- [ ] Configurar peso 0.6
- [ ] Considerar threshold mínimo de similaridade (e.g., 0.8)

**Critérios de aceitação:**
- [ ] Relacionamento `DISCUTE_SOBRE` implementado
- [ ] Relacionamento `MENTIONS` implementado
- [ ] Relacionamento `SIMILAR_TO` implementado
- [ ] Pesos configurados em `RELATION_WEIGHTS`

---

## 4. Resumo de Arquivos a Modificar

| Arquivo | Prioridade | Alterações |
|---------|-----------|------------|
| `constants.py` | Alta | Criar com `RELATION_WEIGHTS` unificado |
| `hybrid_retriever.py` | Alta | Importar de `constants.py` |
| `legia_graphrag.py` | Alta | Corrigir `EMBEDDING_DIMENSIONS` para 1024 |
| `migrate_opensearch_to_neo4j.py` | Alta/Média | Índices full-text, range, NEXT_CHUNK |
| `enrich_graph.py` | Alta/Média/Baixa | Propriedades, relacionamentos, nós |
| `docs/graph-schema.md` | Alta | Atualizar se necessário |

---

## 5. Ordem de Implementação Recomendada

1. **Alta Prioridade** (impacto imediato na qualidade)
   - 1.1 Unificar pesos → reduz inconsistências
   - 1.2 Padronizar dimensões → evita erros de indexação
   - 1.3 Completar propriedades → melhora busca
   - 1.4 Adicionar índices full-text → habilita busca textual

2. **Média Prioridade** (funcionalidades estruturais)
   - 2.1 Relacionamentos Norma-Norma → histórico legislativo
   - 2.2 NEXT_CHUNK → contexto sequencial
   - 2.3 Índices range → filtros por data
   - 2.4 Completar Tema/Orgao → melhor organização

3. **Baixa Prioridade** (enriquecimento semântico)
   - 3.1-3.4 Nós e relacionamentos semânticos

---

## 6. Verificação de Implementação

Após cada tarefa, executar:
```bash
# Verificar schema
python check_schema.py

# Verificar relacionamentos
python check_relationships.py

# Verificar propriedades dos nós
python check_norma_properties.py
python check_entity_properties.py

# Verificar status do grafo
python check_graph_status.py
```

---

*Documento gerado em: 2026-04-27*
*Versão do schema: docs/graph-schema.md*
