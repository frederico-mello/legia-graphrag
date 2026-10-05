# 01 — Visão geral: o que é o Legia GraphRAG

## O problema: acha-se "por palavra", mas precisa-se "por relação"

Imagina que alguém pergunta: *"Quais portarias regulamentam estágio na UNESP?"*.

Uma busca comum (a que o Google faz) procura os documentos em que a palavra
**estágio** aparece. Isso funciona razoavelmente bem — até a pergunta envolver
relações entre leis. Por exemplo: *"O que a Lei 10.261/1968 alterou?"* exige saber
que **uma lei pode modificar, revogar ou substituir outra lei**, e a resposta não
está escrita num único documento: está no fio que liga uma norma à outra.

A legislação é naturalmente relacional — leis alteram leis, portarias regulamentam
temas, órgãos aplicam normas. **Legia GraphRAG** nasceu para aproveitar esses fios.

> **Analogia da fichoteca:** uma busca por palavras é como folhear fichas atrás de
> ficha procurando um termo. O Legia é um bibliotecário que além de procurar o termo
> conhece o **mapa do acervo**: se uma resolução hipotética alterou uma lei,
> ele pode seguir essa ligação e te entregar as fichas relacionadas.

## O que é, na prática

O projeto descreve cerca de **26 mil normas da UNESP** organizadas num banco de
dados em forma de **grafo** — o Neo4j — com aproximadamente **280 mil nós**
(fichas) e **700 mil relacionamentos** (fios). São contagens históricas da
documentação, não uma medição do banco hoje. O sistema responde perguntas em
português combinando três habilidades:

1. **Buscar por similaridade** ("o que soa parecido com a pergunta") — usando
   *embeddings*, que são representações numéricas do texto (explicado em
   [glossario](glossario.md#embedding)); modelo `BAAI/bge-m3`, rodando localmente.
2. **Buscar por estrutura** ("o que está ligado no mapa") — consultas em *Cypher*,
   a linguagem de perguntas do Neo4j (o "Google do grafo").
3. **Escrever a resposta** — uma LLM (um modelo de linguagem grande, tipo um
   assistente de IA) recebe os trechos encontrados e tenta redigir a resposta
   **com referências às normas**. As referências precisam ser conferidas.

As duas primeiras habilidades são balanceadas por dois pesos, **α** (alfa, peso da
busca por similaridade) e **β** (beta, peso da busca estrutural, sempre
β = 1 − α). Daí os três modos canônicos do sistema:

| Modo | α | β | O que faz |
|---|---|---|---|
| `vector-only` | 1.0 | 0.0 | Só similaridade de texto (o "Google do trecho") |
| `hybrid` (padrão) | 0.6 | 0.4 | Mistura os dois caminhos |
| `graph-only` | 0.0 | 1.0 | Só o mapa de ligações |

Esses três modos organizam a **avaliação experimental**. Na interface atual, os
controles exibem “Hybrid” e “Graph”; `vector-only` é um caso de peso usado na
avaliação, não um terceiro botão independente no chat (`src/ui.py`).

O repositório existe para responder uma pergunta de pesquisa (estudo empírico do
PPGCC/UNIFESP, 2026): **quanto a estrutura de grafo melhora, numericamente e em
quais tipos de pergunta, o retrieval (a etapa de "buscar os trechos certos") de
documentos jurídicos?** O artigo está em desenvolvimento em `docs/paper/`.

## O que existe dentro do repositório

- **A consulta (online):** interface de chat (Gradio) e linha de comando (`main.py`)
  que respondem perguntas. O chat também oferece uma fonte “Notícias”, escolhida
  separadamente da fonte “Legislação” (`src/ui.py`); este guia foca nas normas.
- **A montagem do banco (offline):** rotinas que copiam os dados do OpenSearch
  (um banco de busca da UNESP, fonte original dos documentos) para o Neo4j, geram
  os *embeddings* e enriquecem o grafo com ligações.
- **A avaliação experimental:** um "laboratório" que roda as mesmas 127 perguntas
  anotadas nos 3 modos, mede a qualidade das citações e gera gráficos e tabelas
  para o artigo. Um *cache* (resultado guardado por "impressão digital" da
  configuração) evita repetir chamadas quando encontra um resultado já salvo.
- **A análise do grafo:** rotinas que medem o formato do mapa (centralidade,
  comunidades) para o artigo.
- **Decisões registradas:** 7 ADRs em `docs/adrs/` — documentos curtos que registram
  "por que escolhemos X em vez de Y" (Neo4j, bge-m3, pesos α/β etc.).

## Um resumo da jornada

Alguém digita uma pergunta → o sistema valida a entrada e bloqueia certos padrões
de *prompt injection* (um ataque em que o texto tenta "dar ordens" ao modelo) → extrai entidades
da pergunta (Lei, Resolução, Artigo, Tema) → busca por dois caminhos, parecendo e
por ligação no mapa → mistura os resultados na proporção α/β → refina a ordem →
pede à LLM que escreva a resposta com referências. Os dois caminhos de busca não
precisam executar literalmente ao mesmo tempo. O passo a passo detalhado está em
[`03-fluxo-principal.md`](03-fluxo-principal.md).

## Para quem é

- **Leitor do artigo:** quer entender o método e os resultados.
- **Quem mantém o sistema:** precisa saber onde mexer (configuração em `.env`,
  comandos no `main.py`).
- **Curioso do código:** quer o mapa das peças antes de abrir os arquivos.

> **(inferência)** O repositório foi estruturado como projeto de pesquisa (paper,
> ADRs, licença "uso acadêmico") mais do que como produto de produção — leitura do
> README e da pasta `docs/paper/`, não uma declaração de intenção no código.
