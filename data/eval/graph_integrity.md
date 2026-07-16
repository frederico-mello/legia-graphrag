# Relatório de Integridade Referencial do Grafo

Análise gerada por `scripts/analyze_integrity.py`

## 1. Phantom Norma Nodes (criados por MERGE cego no enriquecimento)

| Métrica | Valor |
|---|---|
| Total de nós Norma | 26596 |
| Normas reais (com tipo/orgao/ementa) | 26485 (99.6%) |
| Normas fantasma (sem tipo/orgao/ementa) | 111 (0.4%) |

**Causa raiz**: `src/enrich/norms.py:62` executa `MERGE (n2:Norma {id_norma: pair.ref_id})` onde `ref_id` vem de regex (`"74/1983"`), mas o `id_norma` canônico das Normas reais vem do `_id` do OpenSearch (formato numérico: `106298`, `pag-NNNN`). 99,5% das referências não resolvem e criam nós duplicados.

**Amostra de IDs fantasma** (formato `X/AAAA`):

- `349/1984`
- `21/77`
- `76/1979`
- `84/80`
- `42/79`
- `304/85`
- `81/80`
- `02/2004`
- `31/1998`
- `46/99`

**Amostra de IDs reais** (formato numérico/pag-prefix):

- `104282`
- `106341`
- `106411`
- `106366`
- `106267`
- `106298`
- `106328`
- `pag-3037`
- `114525`
- `114159`

## 2. Arestas Norma-Norma Inválidas (apontam para fantasmas)

| Tipo de relação | Total | Para fantasma | Para real | % inválido |
|---|---|---|---|---|
| REVOGA | 173 | 173 | 0 | 100.0% |
| ALTERA | 10 | 9 | 1 | 90.0% |
| SUPERSEEDS | 2 | 2 | 0 | 100.0% |
| **TOTAL** | **185** | **184** | **1** | **99.5%** |

## 3. HAS_ARTIGO Cartesian Bug

| Métrica | Valor |
|---|---|
| Total de nós Artigo | 345 |
| Total de arestas HAS_ARTIGO | 67957 |
| Fan-out médio (edges por Artigo) | 197.0 |
| Fan-out máximo | 8000 |
| Artigos com fan-out = 1 (não-compartilhados) | 22 |
| Artigos com fan-out > 1 (compartilhados entre normas) | 323 |
| Artigos com fan-out > 100 (alta ambiguidade) | 51 |

**Causa raiz**: `src/enrich/articles.py:110` cria `MERGE (a:Artigo {numero: pair.art_num})`. O nó `Artigo` é keyed só por `numero` (ex: "artigo 1" é um nó global), então toda norma que menciona "artigo 1" ganha uma aresta para o mesmo nó. Traversal `Artigo ← HAS_ARTIGO → Chunk` retorna ~196 chunks aleatórios.

## 4. Key Format Mismatch

| Formato | Real | Fantasma |
|---|---|---|
| Numérico puro (ex: `106298`) | 8764 | 5 |
| `pag-NNNN` | 940 | 0 |
| Outro com hífen | 16781 | 0 |
| `X/AAAA` (regex output) | 0 | 103 |

**Conclusão**: zero Normas reais usam o formato `X/AAAA` que o regex produz. O desalinhamento é total — nenhum phantom `X/AAAA` pode ser resolvido via matching direto no `id_norma`.

## 5. Impact Assessment

1. **Retrieval via Artigo** (ex: `artigo_by_numero` query) retorna ~197 normas por chamada, sendo que apenas 1 é a norma correta. Adiciona ruído massivo ao contexto do LLM.

2. **Traversal Norma-Norma** (REVOGA/ALTERA) é praticamente inútil: 99,5% das arestas apontam para fantasmas que não conectam a nada.

3. **O modo `graph` da avaliação tem F1 = 0.000** (15 runs, categoria `outros`): consistente com grafo estruturalmente corrompido.

4. **A curva F1-vs-α** (retrieval-only, 81 perguntas in-scope) cai de 0.197 (α=1.0) para 0.055 (α≤0.4): consistente com degradação induzida por travessias inválidas.

