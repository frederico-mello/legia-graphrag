## Context

O pipeline `enrich/norms.py` extrai referências a outras normas via regex (`patterns.py`) e tenta criar relacionamentos no Neo4j. Hoje há um desalinhamento entre o que o regex produz e o que o Neo4j aceita como `id_norma`.

**Estado atual:**

- OpenSearch leg20 armazena normas Legislação em chunks. O `metadata.idDocumento` é o `id_norma` (numérico). O `text` do primeiro chunk (split=0) começa com um cabeçalho no formato longo (`"RESOLUÇÃO UNESP Nº 80, DE 23 DE JULHO DE 2003"`). Notícias têm `metadata.noticia="true"` e `idDocumento` prefixado com `not-`.
- Os nós `Norma` no Neo4j têm `tipo`, `numero`, `ano` todos `None` — a migração não populou estes campos.
- O regex em `patterns.py` produz identificadores humanos como `"74/1983"` (descarta o tipo capturado).
- `_is_canonical_id_format` rejeita tudo que não seja numérico puro ou `pag-*`, descartando ~99.5% das relações.

**Restrições:**

- Sem mudanças de schema Neo4j.
- Sem remigração.
- Sem novas dependências externas.
- Reutilizar `parse_citations()` de `metrics.py` (já testado e funcional).

## Goals / Non-Goals

**Goals:**

- Construir um reverse lookup `(tipo, numero, ano) → id_norma` em memória a partir dos cabeçalhos de identidade das normas Legislação.
- Capturar o tipo (já implícito no regex) e usá-lo como chave de resolução.
- Resolver cada citação extraída para o `id_norma` real antes de qualquer `MERGE`.
- Manter o `_is_canonical_id_format` como fallback (não-regredir comportamento existente).
- Reportar três contadores: `resolved_via_lookup`, `fallback_canonical`, `unresolved_skipped`.

**Non-Goals:**

- Não popular `tipo`/`numero`/`ano` nos nós `Norma` (pode ser trabalho futuro, mas não é requisito para esta change).
- Não adicionar constraint de unicidade no Neo4j (diferente change, envolve migração).
- Não reescrever o pipeline de migração.
- Não tocar em `pag-*` ou outras referências canónicas.
- Não criar lookup persistente em disco (fica em memória).

## Decisions

### D1 — Construção do reverse lookup a partir de Neo4j (chunk header)

**Escolha:** Uma query Cypher busca o primeiro chunk (split=0) de cada Norma; para cada um, `parse_citations(text)` extrai a primeira Citation como auto-identidade.

**Porquê:**

- Os nós `Norma` têm `id_norma` correto (numérico para Legislação, `pag-*` para páginas, `not-*` para notícias).
- O cabeçalho do chunk split=0 contém a identidade no formato longo, que `parse_citations` já reconhece (testado contra dados reais, 32% de cobertura no `norma_lookup.json`).
- Construção local: uma query Cypher, O(n) com n=26K, sem dependência de OpenSearch em runtime.

**Alternativa rejeitada:** Construir a partir do `norma_lookup.json`. Rejeitada porque aquele ficheiro agrega **todas** as citações dos chunks (incluindo referências cruzadas), produzindo 759 colisões. Usar a primeira citação do split=0 é semanticamente diferente: extrai a **auto-identidade** da norma, não as suas referências.

**Alternativa rejeitada:** Construir a partir de OpenSearch direto. Rejeitada por adicionar dependência de OpenSearch no runtime do enrich (que hoje só precisa de Neo4j).

### D2 — Filtro por tipo de documento

**Escolha:** Só inclui no lookup o que parece Legislação — cabeçalho parseável E `idDocumento` numérico (sem prefixo `not-`).

**Porquê:** Notícias (`metadata.noticia="true"`, `idDocumento="not-*"`) não são alvo de relações Norma-Norma. Páginas (`pag-*`) também não fazem sentido no lookup reverso — ficam como fallback canónico.

**Como filtrar:** Antes de chamar `parse_citations`, verificar:
- `id_norma` é numérico puro (sem prefixo como `pag-`, `not-`)
- OU o texto começa com um padrão que bate com `NORMA_TYPES` (defesa em profundidade)

A primeira condição é a mais fiável. A segunda serve para apanhar documentos que poderiam ter `id_norma` numérico mas cujo chunk não tem header parseável (skip silencioso, log).

### D3 — Captura do tipo no regex (NORMA_TYPES como grupo capturante)

**Escolha:** Trocar `NORMA_TYPES = r"(?:Lei|...|Instrução Normativa)"` para `r"(Lei|...|Instrução Normativa)"` e ajustar `_extract_matches` para devolver `{(tipo, numero_raw)}` em vez de `{numero_raw}`.

**Porquê:** O match completo já contém o tipo (regex match retorna todo o texto). Atualmente `_extract_matches` ignora-o (`match.group(1)` é só o número). Adicionar captura é uma mudança de 3-4 linhas.

**Alternativa rejeitada:** Capturar tipo fora do regex (segundo pass de matching). Rejeitada por ser mais complexa sem benefício.

### D4 — Resolução via lookup, fallback canónico em segunda opção

**Escolha:** Em `_batch_create_relationships`, para cada `(norma_id, (tipo, numero_raw))`:

1. Normalizar `tipo` (NFKD + lower, mesma lógica que `_norm_text` em `metrics.py`).
2. Parsear `numero_raw` → `(numero, ano)`. Se `ano is None`, skip.
3. Tentar `reverse_lookup.get((tipo, numero, ano))`. Se encontrar, usar como `ref_id`.
4. Senão, aplicar `_is_canonical_id_format(ref_id)` (fallback existente para IDs diretos e `pag-*`).
5. Se ambos falharem, conta como `unresolved_skipped`.

**Porquê:** Esta hierarquia (lookup → fallback canónico → skip) preserva compatibilidade e cobre o caso em que uma citação referencia um ID numérico direto (raro mas possível).

### D5 — Tipos canónicos como chave do lookup

**Escolha:** O lookup usa as chaves canónicas do `parse_citations` (`"resolucao"`, `"portaria"`, `"lei"`, etc.), não os strings crus do OpenSearch.

**Porquê:** O regex captura coisas como `"Resolução"` (capitalizado, com acento). O lookup, para casar, precisa de ter a forma normalizada. `_norm_text` em `metrics.py:106` já faz NFKD + remove combining chars + lower. Reutilizar essa função.

**Detalhe subtil:** O `parse_citations` produz sempre tipos canónicos em minúsculas sem acento. O regex cru (NORMA_TYPES) produz tipos com acento e capitalização. Por isso normalizamos o tipo capturado pelo regex antes de consultar o lookup (mas não normalizamos o tipo produzido por `parse_citations`, que já vem canónico).

### D6 — Construção do lookup uma vez no startup

**Escolha:** O lookup é construído uma vez em `create_norma_norma_relationships(driver)` antes do loop de processamento, em memória como `dict`.

**Porquê:** Construção é O(n) sobre 26K registos, ~1-2 segundos. Reconstruir a cada batch seria desnecessário.

**Trade-off:** Memória ~1-2 MB (dict de tuplas → strings). Aceitável.

## Risks / Trade-offs

- **R1 — Coverage gap**: algumas normas podem ter cabeçalhos não-parseáveis ou chunks sem identidade clara. → Mitigação: log estruturado mostra quantas normas ficaram fora do lookup; coverage report pode ser adicionado se necessário.

- **R2 — Duplicatas no source data**: se duas Normas tiverem o mesmo `(tipo, numero, ano)`, o lookup guarda apenas a última entrada (sobrescreve). → Mitigação: detectar colisão durante a construção e logar warning. Decisão: `pick last` (em vez de `pick first`) por ser o comportamento default de dict.

- **R3 — Headers em formatos não reconhecidos**: alguns cabeçalhos podem usar variantes ortográficas (`"Resolucao"` sem acento, ou `"Res."` abreviado). → Mitigação: `parse_citations` tem padrão curto (`"Res 9/2024"`) e longo (`"RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982"`). Cobre os formatos documentados. Formatos exóticos ficam como `unresolved_skipped`.

- **R4 — Mudança de assinatura em `_extract_matches`**: quem chama `extract_norma_references` precisa adaptar-se ao novo formato (lista de `(tipo, numero_raw)` em vez de lista de strings). → Mitigação: `_extract_refs_from_batch` em `norms.py` é o único chamador. Adaptar junto.

- **R5 — Performance**: O regex com tipo capturante não muda de performance significativamente (mesmo número de grupos, apenas estrutura interna). Construção do lookup é O(n) sobre 26K. Resolução é O(1) por citação. Sem regressão esperada.

## Migration Plan

Não há migração. Deploy = merge + restart do pipeline. Não há dados a migrar (lookup é construído em runtime).

**Rollback:** Reverter o commit. O estado anterior tinha zero relações criadas; o pior caso é voltar a esse estado.

## Open Questions

- **Q1**: Devemos também popular `tipo`/`numero`/`ano` nos nós `Norma` como efeito colateral desta change? Decisão atual: NÃO, fica fora do scope. Pode ser change separada.
- **Q2**: Devemos adicionar uma constraint Neo4j `UNIQUE (n.tipo, n.numero, n.ano)` se/quando essas propriedades forem populadas? Decisão atual: NÃO nesta change.
- **Q3**: Devemos persistir o lookup em JSON para reutilização entre runs? Decisão atual: NÃO — construção em runtime é rápida e mantém a fonte única de verdade no Neo4j.
