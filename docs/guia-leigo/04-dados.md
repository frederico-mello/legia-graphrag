# 04 — Dados: as entidades e os fios que ligam umas às outras

## A ideia em uma frase

Cada documento jurídico vira uma **ficha** (nó) dentro do banco, e as relações que
existem no mundo real — "esta lei revogou aquela", "este trecho fala deste tema" —
viram **fios** (relacionamentos) entre as fichas. Consultar o banco é seguir fios.

> **Analogia:** pense numa fichoteca onde cada ficha de lei tem barbantes coloridos
> presos nela. O barbante vermelho liga a lei que **revoga** outra; o azul liga a
> lei ao **tema** que ela regulamenta. Uma pergunta boa não lê as fichas uma a uma:
> ela **segue os barbantes**.

## Diagrama de relacionamentos — as fichas e seus trechos

Leia “uma norma pode ter vários artigos” e “um trecho pertence a uma norma”.
Estas são as ligações estruturais documentadas no [schema](../graph-schema.md).

```mermaid
erDiagram
    NORMA {
        string id_norma
        string ementa
    }
    ARTIGO {
        string numero
        string texto
    }
    CHUNK {
        string id
        string content
    }
    NORMA ||--o{ ARTIGO : HAS_ARTIGO
    CHUNK }o--|| NORMA : BELONGS_TO
    CHUNK o|--o| CHUNK : NEXT_CHUNK
```

## Diagrama de relacionamentos — os assuntos ligados às fichas

Além do texto, normas e trechos se ligam a temas, órgãos e conceitos. Separei
estas ligações para que os fios não cubram as palavras no desenho anterior.

```mermaid
erDiagram
    NORMA {
        string id_norma
    }
    TEMA {
        string nome
    }
    ORGAO {
        string nome
    }
    CONCEITO {
        string nome
    }
    ARTIGO {
        string numero
    }
    CHUNK {
        string id
    }
    NORMA }o--o{ TEMA : REGULAMENTA
    NORMA }o--o{ ORGAO : APLICA_A
    NORMA }o--o{ CONCEITO : MENTIONS
    ARTIGO }o--o{ TEMA : DISCUTE_SOBRE
    CHUNK }o--o{ CONCEITO : MENTIONS
```

`Keyword` é o sétimo tipo de ficha, listado abaixo, sem fio próprio nesse recorte.
Normas também podem ligar-se a outras normas (ALTERA, REVOGA, SUPERSEEDS,
RELATED_TO); trechos podem ligar-se a trechos parecidos (SIMILAR_TO). A tabela
abaixo reúne os fios e seus pesos, sem esconder esses casos fora dos desenhos.

> **Nota de honestidade:** o schema define **direção e peso**, mas explicita a
> **cardinalidade** (quantos itens de cada lado) só para os fios estruturais.
> O “muitos para muitos” do segundo desenho é **(inferência)** para facilitar
> a leitura, não uma regra de quantidade garantida pelo banco.

## As fichas (tipos de nó) e seus tamanhos

| Ficha | Quantidade (aprox.) | O que guarda | Analogia |
|---|---|---|---|
| **Norma** | ~26.500 | tipo (Lei, Decreto, Portaria...), data, ementa (resumo), texto completo, e o embedding da ementa | A ficha-mãe: cada lei é uma |
| **Chunk** | ~256.000 | pedaço de texto (~512 tokens) + embedding de 1024 números | O recorte do texto, unidade de busca |
| **Artigo** | ~345 | número e texto de artigos extraídos por regex | O parágrafo numerado dentro da lei |
| **Tema** | ~28 | pós-graduação, estágio... (dicionário de temas) | As gavetas temáticas |
| **Órgão** | ~14 | FCF, IGCE, pró-reitorias... | O organograma |
| **Conceito** | ~134 | vocabulário jurídico (matrícula, PROFNIT...) | O glossário interno |
| **Keyword** | ~100 | termos com peso TF-IDF | As palavras mais "pesadas" da coleção |

*(Fotografia histórica de [graph-schema.md](../graph-schema.md), não contagem do
banco atual; o README do projeto arredonda para ~280 mil nós e ~700 mil relações.)*

## Os fios (relacionamentos) e seus pesos

Cada fio tem um **peso** — quão "forte" ele conta na hora de pontuar resultados:

| Fio | De → Para | Peso | Criado em |
|---|---|---|---|
| `HAS_ARTIGO` | Norma → Artigo | 1.0 | migração |
| `BELONGS_TO` | Chunk → Norma | 1.0 | migração |
| `NEXT_CHUNK` | Chunk → Chunk (ordem do texto) | 0.3 | migração |
| `ALTERA` | Norma → Norma | 0.8 | `enrich` |
| `REVOGA` | Norma → Norma | 0.9 | `enrich` |
| `SUPERSEEDS` | Norma → Norma (substitui) | 0.7 | `enrich` |
| `RELATED_TO` | Norma → Norma (genérico) | 0.4 | `enrich` |
| `REGULAMENTA` | Norma → Tema | 0.8 | `enrich` |
| `APLICA_A` | Norma → Órgão | 0.6 | `enrich` |
| `DISCUTE_SOBRE` | Artigo → Tema | 0.7 | `semantic` |
| `MENTIONS` | Norma/Chunk → Conceito | 0.5 | `semantic` |
| `SIMILAR_TO` | Chunk → Chunk (cosseno > 0.8) | 0.6 | `semantic` |

`Keyword` não ganha seta nesta tabela porque o schema consultado não define uma
relação dela com os demais tipos.

## Os "índices": atalhos do bibliotecário

O banco guarda quatro tipos de atalho (criados antes de qualquer dado entrar):

- **Índice vetorial (HNSW):** a régua de similaridade. Guarda os 1024 números de
  cada chunk e acha os mais parecidos em milissegundos. São 4 índices: `legia`
  (chunks), `norma_ementa`, `conceito` e `tema`.
- **Índice de texto completo (full-text):** o "procurar por palavra dentro do
  texto", com variação de acento e flexão — usado, por exemplo, quando o agente
  Cypher precisa de correspondência flexível.
- **Índices B-tree (comuns):** atalhos para filtros exatos — achar pela data, pelo
  tipo, pela sigla.
- **Constraint UNIQUE** em `Norma.id_norma`: a trava que garante que cada lei
  apareça **uma única vez** com sua chave natural (`10.261/1968`) — defesa contra a
  corrupção por migração duplicada (ver [03](03-fluxo-principal.md#32-a-montagem-do-banco-o-trabalho-offline)).

## De onde vêm os dados

A fonte original é o **OpenSearch** da UNESP (índice `leg20`) — um banco de busca
de documentos, que continua sendo a "verdade"; o Neo4j é um desenho dele otimizado
para seguir fios. Os embeddings são todos gerados **localmente** pelo Ollama
(`bge-m3`), e as relações semânticas dependem dos embeddings já existirem.

Uma observação que a própria documentação faz: o schema mudou de versão — a v1.0
previa um nó `Document` e um relacionamento `GENERATES` que **nunca existiram de
fato**; a v1.1 (a atual) removeu os dois. Quando a documentação diz "as-built", é
isso: o desenho que existe no banco hoje, não o que foi imaginado no papel.
