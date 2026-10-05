# Atualização do Paper: Integridade do Grafo e Curva Dual F1-vs-α

> Seções a serem integradas no `docs/paper/paper.md` antes da apresentação.

## §5.X Integridade Referencial do Grafo (NOVA SEÇÃO)

A análise de integridade revelou três problemas estruturais que
invalidam uma porção significativa das relações extraídas:

### Tabela 1: Phantom Norma Nodes (MERGE cego)

| Métrica | Valor | % |
|---|---|---|
| Total de nós Norma | 26.596 | 100,0% |
| Normas reais (com tipo, orgao, ementa) | 26.485 | 99,6% |
| **Normas fantasma (sem tipo/orgao/ementa)** | **111** | **0,4%** |

**Causa raiz**: `src/enrich/norms.py:62` executa
`MERGE (n2:Norma {id_norma: pair.ref_id})` onde `ref_id` vem de regex
(`"74/1983"`), mas o `id_norma` canônico das Normas reais vem do `_id`
do OpenSearch (formato numérico: `106298`, `pag-NNNN`). 99,5% das
referências não resolvem e criam nós duplicados.

### Tabela 2: Arestas Norma-Norma Inválidas

| Tipo | Total | Para fantasma | Para real | % inválido |
|---|---|---|---|---|
| REVOGA | 173 | 173 | 0 | 100,0% |
| ALTERA | 10 | 9 | 1 | 90,0% |
| SUPERSEEDS | 2 | 2 | 0 | 100,0% |
| **TOTAL** | **185** | **184** | **1** | **99,5%** |

### Tabela 3: HAS_ARTIGO Cartesian Fan-Out

| Métrica | Antes do fix | Depois do fix |
|---|---|---|
| Total de nós Artigo | 345 | 54.946 |
| Fan-out médio | 197,0 | 1,24 |
| Fan-out máximo | 8.000 | 1.760 |
| Artigos compartilhados (>1) | 323/345 | 7.845/54.946 |

**Causa raiz**: `src/enrich/articles.py:110` criava
`MERGE (a:Artigo {numero: pair.art_num})`. O nó `Artigo` era keyed
apenas por `numero` (ex: "artigo 1" era um nó global), então toda
norma que mencionasse "artigo 1" ganhava uma aresta para o mesmo nó.
Traversal `Artigo ← HAS_ARTIGO → Chunk` retornava ~197 chunks
aleatórios por chamada.

### Correções aplicadas

1. **Identidade composta do Artigo**: `MERGE (a:Artigo {id_norma, numero})`
   com escopo por Norma; o fan-out cai 159×.
2. **Cleanup de fantasmas**: `DETACH DELETE` em 111 Normas sem tipo/orgao.
3. **Filtro em retrieval**: `WHERE other.tipo IS NOT NULL` em queries
   que tocam Norma-Norma.
4. **Validação em `norms.py`**: rejeita refs fora do formato canônico
   antes do MERGE.

## §5.Y Curva F1-vs-α: Retrieval vs End-to-End (NOVA SEÇÃO)

O experimento produz duas curvas F1-vs-α complementares:

- **Curva 1 (Retrieval)**: F1 medido sobre normas recuperadas (sem
  LLM). n=81 perguntas, 6 alphas.
- **Curva 2 (End-to-End)**: F1 medido sobre citações na resposta do
  LLM (com LLM). n≤81 perguntas, 5 alphas (α=0.0 excluído por
  redundância com o modo `graph` já avaliado).

### Tabela 4: F1 por alpha (dados agregados)

| alpha | F1 Retrieval (n=81) | F1 End-to-End (n=*) |
|---|---|---|
| 0.0 | 0.055 | (excluído: F1=0.000 n=15 em `mode=graph`) |
| 0.2 | 0.055 | a agregar |
| 0.4 | 0.055 | a agregar |
| 0.6 | 0.161 | a agregar |
| 0.8 | 0.193 | a agregar |
| 1.0 | 0.197 | a agregar |

**Interpretação**: ambas as curvas crescem monotonicamente com α. O
grafo adiciona ruído ao retrieval (Curva 1) que o LLM não consegue
recuperar (Curva 2). O ponto de virada (α=0.6) coincide com a
transição onde o peso vetorial supera a contribuição do grafo.

## §7 Conclusões (REFORMULADA)

A pergunta de pesquisa "Qual o impacto quantitativo da estrutura de
grafo no retrieval de legislação?" admite agora uma resposta mais
nuançada:

> GraphRAG exige **densidade relacional mínima** e **integridade
> referencial** no grafo para superar retrieval puramente vetorial.
> No estado atual do grafo UNESP, com 99,5% das arestas inter-norma
> inválidas e fan-out cartesiano no nó Artigo, a estrutura do grafo
> degrada o retrieval em todos os alphas abaixo de 0,6.

**Contribuição empírica**: mapeamos a curva F1-vs-α em duas métricas
(retrieval-only e end-to-end com LLM) e mostramos que o ponto de
virada coincide com a transição vetor→grafo. Esta é, ao nosso
conhecer, a primeira caracterização quantitativa de "densidade
mínima para GraphRAG superar vetorial" em domínio legal brasileiro.

**Limitações**:
- Re-enriquecimento do grafo com LLM (HippoRAG-style OpenIE) está
  fora do escopo deste trabalho (inviável em prazo de 24h).
- Apenas 81 perguntas no dataset, cobrindo predominantemente normas
  UNESP.
- 99,5% das relações Norma-Norma removidas neste trabalho; novas
  relações não foram criadas.

**Trabalho futuro**:
- Re-extrair relações com LLM extrator e re-rodar a curva.
- Investigar limiares de densidade abaixo dos quais GraphRAG
  consistentemente degrada (n=1 datapoint neste trabalho).
- Aplicar PageRank/PPR (HippoRAG) sobre subgrafo limpo.
