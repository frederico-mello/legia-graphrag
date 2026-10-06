# Estatísticas do corpus

Leitura das contagens atuais do corpus legislativo, servida por uma função
Python chamada na montagem da UI (spec `corpus-statistics`). Não há servidor
HTTP novo nem dependência nova: `python main.py ui` segue montando a UI da
mesma forma.

## Como consumir

```python
from src.graph_analysis import get_corpus_stats

snapshot = get_corpus_stats()                     # leitura padrão (cache + TTL)
com_tema = get_corpus_stats(include_themes=True)  # agrega também por tema
```

`get_corpus_stats` nunca lança exceção. Sempre devolve um dicionário com:

| Chave | Tipo | Significado |
|---|---|---|
| `available` | `bool` | `False` = estado indisponível (sem contagem, sem timestamp) |
| `generated_at` | `str \| None` | instante de geração das contagens, ISO-8601 UTC com microssegundos; `None` quando indisponível (nunca é fabricado timestamp falso) |
| `last_attempt_at` | `str \| None` | instante da última tentativa de leitura; **campo obrigatório** no estado indisponível |
| `retry_at` | `str \| None` | instante da próxima tentativa; **campo obrigatório** no estado indisponível, `None` quando disponível |
| `ttl_seconds` | `float` | TTL do estado retornado: `DEFAULT_TTL_SECONDS` (300s) quando disponível, `DEFAULT_UNAVAILABLE_TTL_SECONDS` (10s) quando indisponível |
| `excluded_prefixes` | `list[str]` | prefixos de `id_norma` excluídos |
| `by_type` | `dict[str, int] \| None` | contagem de normas por tipo (`n.tipo`) |
| `by_agency` | `dict[str, int] \| None` | contagem de normas por órgão (`n.orgao`) |
| `by_source` | `dict[str, int] \| None` | contagem de normas por fonte/origem |
| `by_theme` | `dict[str, int] \| None` | contagem por tema (só com `include_themes=True`) |

Parâmetros: `include_themes=False`, `ttl` (padrão `DEFAULT_TTL_SECONDS`),
`timeout` (padrão `DEFAULT_UI_TIMEOUT_SECONDS`; `0` = leitura adiada em thread
de fundo) e `refresh` (ignora o cache válido).

## Contagens disponíveis

- **`by_type`** — normas agrupadas por `n.tipo` (Lei, Decreto, Resolução...);
  normas sem tipo entram como `sem_tipo`.
- **`by_agency`** — normas agrupadas por `n.orgao`; sem órgão entram como
  `sem_orgao`.
- **`by_source`** — normas agrupadas por fonte do registro: usa `n.fonte`
  quando a propriedade estiver preenchida; caso contrário deriva do
  `id_norma` (`grad-` → `graduacao`, numérico → `legislacao`, demais
  formatos → `outros`).
- **`by_theme`** — opcional, derivada dos relacionamentos `REGULAMENTA`
  (Norma → Tema). Só é consultada quando `include_themes=True`; sem ela o
  caminho básico roda as três primeiras agregações.

Todas as contagens vêm do Neo4j. Nada de JSON de avaliação nem de total fixo:
a leitura não toca `data/eval/` e não soma um número de corpus pré-definido.

## Filtros de exclusão

Cada agregação exclui normas cujo `id_norma` começa por `pag-` ou `not-` —
a mesma convenção de `scripts/coverage_legislative.py`:

```cypher
WHERE n.id_norma IS NOT NULL
  AND NOT n.id_norma STARTS WITH 'pag-'
  AND NOT n.id_norma STARTS WITH 'not-'
```

O filtro vale para tipo, órgão, fonte e também para o agregado por tema.

## TTL e timestamp de geração

- O cache é em memória, por processo, com TTL padrão de `300s`
  (`DEFAULT_TTL_SECONDS`).
- Dentro do TTL, as chamadas reutilizam o cache e o mesmo `generated_at`.
- Após a expiração, o Neo4j é relido e o payload expõe o novo
  `generated_at` (ISO-8601 com microssegundos).
- `clear_corpus_stats_cache()` esvazia o cache (testes e recargas).

## Indisponibilidade

- A leitura espera no máximo `timeout` segundos (padrão `2.0`,
  `DEFAULT_UI_TIMEOUT_SECONDS`). `timeout=0` devolve imediatamente o cache ou
  o estado indisponível, com o refresh acontecendo em thread de fundo.
- Se o Neo4j falhar, não responder nesse tempo ou a leitura expirar no
  `timeout`, o retorno é `available=False`, contagens `None` e
  `generated_at=None`; a falha — inclusive o timeout — vai apenas para o log
  (`src.graph_analysis.corpus_stats`), registrada uma única vez junto com o
  registro do estado indisponível, e a montagem da UI não é derrubada.
- **O estado indisponível é transitório, não dado.** Ele expõe
  `last_attempt_at` e `retry_at` (campos obrigatórios) e é guardado com o
  TTL curto e distinto `DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0` — nunca entra
  no cache normal de contagens (`DEFAULT_TTL_SECONDS = 300.0`) sem TTL.
- **Retry declarado:** a tentativa é refeita na próxima leitura depois de
  `DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0`, intervalo distinto do TTL normal
  de contagens, até a primeira leitura bem-sucedida substituir o estado por
  contagens reais.
- **`retry_at` sempre concreto:** a tentativa é registrada antes de iniciar
  a leitura, então `last_attempt_at` e `retry_at` existem mesmo quando a
  leitura expira sem terminar, e `retry_at` é o mesmo instante em que o
  cache negativo gravado no timeout expira.
- **Retry com leitura presa:** se a tentativa vencer com a leitura anterior
  ainda em andamento, uma nova tentativa é iniciada assim mesmo; o resultado
  da tentativa vencida é descartado, nunca publicado no cache.
- **Sem query a cada pintura:** enquanto o intervalo durar, as leituras
  seguintes reutilizam o estado indisponível sem nova consulta ao Neo4j; o
  resultado negativo nunca fica no cache normal sem expiração.

## Verificação

- `tests/test_corpus_stats.py` — exclusão `pag-`/`not-` por agregação, tema
  opcional, cache/TTL/timestamp, estado indisponível transitório
  (`last_attempt_at` + `retry_at`, TTL curto de 10s, retry após o intervalo,
  sem query a cada pintura), integração em `main.py::cmd_ui`, documentação x
  assinatura e independência do fluxo offline de topologia.
- Especificação: `openspec/changes/turn-evidence-and-corpus-stats/specs/corpus-statistics/spec.md`.
