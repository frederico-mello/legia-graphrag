## Why

O pipeline `enrich/norms.py` cria relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS) a partir de citações extraídas por regex do texto. Hoje o regex extrai identificadores humanos como `"Resolução 74/1983"` enquanto o Neo4j armazena IDs numéricos do OpenSearch como `"106298"`. O filtro `_is_canonical_id_format` rejeita todos os identificadores humanos para evitar criar nós fantasma, descartando ~99.5% das relações extraídas. Resultado: o pipeline corre mas não cria praticamente nenhuma relação.

## What Changes

- **Novo reverse lookup** `(tipo, numero, ano) → id_norma` construído uma vez no startup a partir do primeiro chunk de cada Norma Legislação (cabeçalho de identidade como `"RESOLUÇÃO UNESP Nº 80, DE 23 DE JULHO DE 2003"`). Notícias (`metadata.idDocumento` com prefixo `not-`) são excluídas porque não são alvo de relações Norma-Norma.

- **Regex captura o tipo**: `NORMA_TYPES` em `patterns.py` passa de grupo não-capturante `(?:...)` para capturante `(...)`. `_extract_matches` devolve tuplas `(tipo, numero_raw)` em vez de só `numero_raw`.

- **Resolução de citações antes do MERGE**: `_batch_create_relationships` em `norms.py` resolve cada `(tipo, numero_raw)` via reverse lookup, normalizando tipo (NFKD + lower) e parseando `numero_raw` para `(numero, ano)`. Se o reverse lookup falha, cai no `_is_canonical_id_format` existente como fallback (para `pag-*` e edge cases).

- **Estatísticas**: logs distintos para "resolved via lookup", "fallback canonical", "unresolved (skip)".

- **Sem mudanças de schema Neo4j**. Sem remigração. Sem novas dependências.

## Capabilities

### New Capabilities

- `norma-relationships`: capacidade de criar relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS) com base em citações extraídas do texto, resolvendo identificadores humanos para IDs reais via lookup reverso.

### Modified Capabilities

- (nenhuma)

## Impact

- `src/enrich/patterns.py`: `NORMA_TYPES` muda de não-capturante para capturante; `_extract_matches` muda assinatura.
- `src/enrich/norms.py`: novo passo de construção do reverse lookup; `_batch_create_relationships` ganha resolução pré-MERGE.
- `src/evaluation/metrics.py`: reutilização de `parse_citations` (já existe, sem alterações).
- Nenhuma mudança em schema Neo4j, dados migrados, ou dependências externas.
