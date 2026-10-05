# Dataset de Avaliação: `testes-rag.csv`

**Fonte**: Cópia local de `C:\Users\Frederico\Downloads\testes-rag.csv` (movida para `data/raw/`).
**Total**: 127 perguntas (1 header + 126 linhas válidas, descontando 6 linhas em branco).
**Gerado por**: `python scripts/categorize_dataset.py`
**Saída anotada**: `data/raw/testes-rag-annotated.csv` (com colunas `categoria`, `tipo`, `in_scope`).

## Estrutura do CSV

| Coluna | Tipo | Descrição |
|---|---|---|
| `Pergunta` | str | Pergunta original (formato livre) |
| `Resposta Certa` | str | Resposta esperada (formato livre) |
| `Embasamento` | str | Ground truth de citações (texto livre, ex: "Res 9/2024, art 11 e 12") |
| `c1`–`c4` | str | Marcadores manuais (ok/nok/ok-XXXX), usados na avaliação humana de modelos variantes |
| `Análise` | str | Comentários qualitativos humanos |
| `categoria` | str | Categoria atribuída (legislacao/site/wiki/noticias/outros) |
| `tipo` | str | Tipo da pergunta (norm_ref/artigo/tema/conceito/procedimento/outros) |
| `in_scope` | bool | True se categoria=legislacao (entra nas métricas quantitativas) |

## Estatísticas (anotadas)

| Categoria | n | In scope | Observação |
|---|---|---|---|
| legislacao | 54 | ✅ | Perguntas cobertas pelo grafo UNESP |
| outros | 51 | ❌ | Embasamento vazio ou ambíguo; análise qualitativa |
| wiki | 12 | ❌ | Wikicrh, fora do escopo do grafo |
| site | 10 | ❌ | Portal UNESP, fora do escopo do grafo |
| noticias | 0 | ❌ | Categoria esperada (notícias), mas nenhuma pergunta explícita |
| **TOTAL** | **127** | | |

**Perguntas quantitativas (in-scope)**: 54 (próximo ao target de ~60 do design D7).

## Tipos de Pergunta (sub-classificação)

| Tipo | n | Exemplo |
|---|---|---|
| tema | 30 | "Quais normas regulamentam estágio na UNESP?" |
| outros | 57 | Perguntas sem categoria específica |
| procedimento | 14 | "Como funciona a inscrição para os Centros de Conv." |
| conceito | 12 | "O que é PROFNIT?" / "O que é o EGD?" |
| norm_ref | 9 | "O que trata a portaria 135/2023 da Unesp?" |
| artigo | 5 | "O que diz o artigo 9 do estatuto da unesp?" |

## Limitações

1. **Ground truth informal**: a coluna `Embasamento` é texto livre, não canônica. Pode conter:
   - Variações textuais (`Res 9/2024` vs `Resolução 9/24`).
   - Referências a Estatuto/Regimento (sem número/ano).
   - Falsos negativos: perguntas cuja resposta completa está no grafo mas não foi anotada.
2. **Categorização heurística**: a coluna `categoria` é atribuída por regex simples (50/54 legislacao corretas; 51 "outros" inclui Embasamento vazio e algumas que poderiam ser legislacao).
3. **Tamanho**: 54 perguntas in-scope é estatisticamente modesto; a cobertura por categoria/tipo é limitada.
4. **Marcadores manuais (c1-c4)**: 4 modelos pré-existentes; marcados como ok/nok, mas não usados nas métricas.

## Falsos Negativos do Parser de Citações

Relatório qualitativo sobre 5 amostras aleatórias (do output do categorizer):

- "Res 9/2024, art 11 e 12" → 1 cit (Res 9/2024), 2 artigos implícitos (não contados).
- "Res 132/24, 72/22, 55/21, 69/20" → 4 cits (todas Res, herança de tipo OK).
- "Por 50/2024, art 1, Res 32/24" → 2 cits (Por 50/2024 + Res 32/24).
- "Res 52/23, 32/17 e Res 4/14" → 2 cits (Res 52/23 + Res 4/14; "32/17" sem prefixo não conta).
- "Estatuto da UNESP" → 1 cit (estatuto, marcador especial).

**Limitação documentada**: citações implícitas (ex: "artigo 11") são ignoradas por design; só contagens canônicas com número/ano contam.
