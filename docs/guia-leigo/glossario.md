# Glossário — todos os termos técnicos do pacote, em português do dia a dia

*(os termos aparecem em ordem alfabética; os links internos levam ao texto completo)*

## Ablação

Experimento de "tirar uma peça para ver o que acontece": no Legia, variar o peso α
(0, 0,1... 1,0) para medir quanto cada dose de busca por grafo melhora a resposta.

## ADR (Architecture Decision Record)

Documento curto que registra uma decisão técnica: contexto, o que foi escolhido e
quais as consequências. O projeto tem 7 (`docs/adrs/`).

## α (alfa) e β (beta)

Os dois pesos da mistura: α é o quanto confiar na busca por "parecendo" (vetor) e β
o quanto confiar no mapa de ligações (grafo). β é sempre 1 − α. Padrão: 0,6 / 0,4.

## Agente (LangGraph / agente Cypher)

Um programa que usa uma LLM para **tomar decisões de etapa** (qual ferramenta
chamar, se refinar a pergunta), em vez de só gerar texto. No Legia há dois: o
agente Cypher (escolhe consultas ao grafo) e o agente LangGraph (pipeline completo
opcional, lento).

## API

Ponto de "balcão" por onde um programa pede serviço a outro. A OpenRouter oferece
uma API para modelos de linguagem; `query_hybrid_graphrag` é uma porta interna do Legia.

## Cache determinístico (SHA-256)

Guardar a resposta de um cálculo usando uma "impressão digital" da configuração.
Quando já existe um resultado compatível guardado, o sistema evita repetir a chamada
e seu custo. SHA-256 é a função que gera essa impressão digital.

## Checkpoint

Marca de "até onde eu cheguei" salva no meio de um trabalho longo, para retomar sem
recomeçar. Cada fase (`enrich`, `semantic`) tem o seu.

## Chunk

Pedaço de texto (cerca de 512 tokens) cortado de um documento maior — a unidade que
é buscada e devolvida. Guardar pedaços torna a busca fina e a leitura viável.

## Constraint (UNIQUE)

Regra do banco: "este valor só pode existir uma vez". No Legia, garante que cada
norma apareça uma única vez pela sua chave natural (`10.261/1968`).

## Cypher

A linguagem de perguntas do Neo4j — o "Google do grafo". Exemplo: achar normas que
**REVOGAM** outra norma. `MATCH (a)-[:REVOGA]->(b) RETURN a, b`.

## cosseno (similaridade de)

Medir o ângulo entre dois vetores de 1024 números: 1.0 = praticamente idênticos,
0 = nada a ver. É assim que se compara "o quão parecidos" são dois textos.

## Dataset anotado

Planilha de perguntas com **gabarito**: a resposta certa e quais normas deveriam ser
citadas. O do Legia tem 127 perguntas (`data/raw/testes-rag-annotated.csv`).

## Embedding

Converter um texto numa lista de números (aqui, 1024) de modo que textos com o
mesmo sentido fiquem próximos nessa lista. É a ponte entre "parecer" e "conta".

## Ementa

Resumo oficial de uma norma — o resuminho que vem antes do texto completo.

## F1

Uma nota única que equilibra duas outras: **precisão** (dentre o que citei, quantas
certas) e **revocação** (dentre as que devia citar, quantas acertei). F1 1.0 =
perfeito; é a métrica principal do artigo.

## Full-text (índice de texto completo)

Índice que acha uma palavra **dentro** dos textos, ignorando acento e variações —
diferente do índice comum, que compara valores inteiros (tipo, data).

## Grafo (banco de grafo)

Banco de dados desenhado como **fichas (nós) ligadas por fios (relacionamentos)**.
Feito para perguntas que seguem ligações ("o que altera isto?"), que em banco
tabular seriam muitas junções.

## Gradio

Biblioteca Python que transforma funções em página web interativa (chat, botões)
com pouquíssimo código. É a interface do Legia (`main.py ui`).

## HNSW

Índice de busca aproximada: organiza os vetores num mapa de "vizinhos" para achar
os mais parecidos em milissegundos, sem comparar com todos. É a régua rápida dentro
do Neo4j.

## Idempotente

Operação que pode ser repetida sem dano: rodar duas vezes dá o mesmo resultado que
rodar uma. **Não assuma que toda a montagem do Legia seja assim:** migrações
repetidas já causaram problemas; use os checkpoints e confira o estado antes de forçar.

## LCEL

"LangChain Expression Language" — a forma de encadear passos de um pipeline com o
símbolo `|` (pipe), tipo: `limpar | buscar | redigir`. É o que o `pipeline.py` usa.

## LangChain / LangGraph

LangChain é a caixa de ferramentas para montar pipelines com LLMs; LangGraph é a
extensão para **grafos de estado** — programas onde a LLM decide qual nó visitar
depois (usado no agente opcional).

## LLM (Large Language Model)

Modelo de linguagem grande, tipo um assistente de IA: escreve texto, responde,
sugere palavras-chave. No Legia, atua em três pontos (palavras-chave, agente
Cypher, redação final). As citações são solicitadas e avaliadas, não garantidas.

## Módulo / pacote

Pasta com código Python organizado por assunto (`src/retrieval/`, `src/enrich/`).
"Módulo" = um arquivo; "pacote" = uma pasta deles.

## Neo4j

O banco de grafo usado pelo Legia (versão Community, gratuita). Guarda fichas,
fios e os índices de busca — tudo no mesmo lugar.

## Nó (node) / Relacionamento (relationship)

Ficha e fio do grafo. A documentação registra ~280 mil nós e ~700 mil fios
numa fotografia histórica; a quantidade real deve ser consultada no banco.

## Normalização (min-max)

Escalar números para a faixa 0..1 antes de compará-los — para que a pontuação do
vetor e a do grafo disputem na mesma régua.

## OpenSearch

Banco de busca de documentos (da família Elasticsearch) — a fonte original dos
dados da UNESP (índice `leg20`). O Neo4j é construído a partir dele.

## OpenRouter

Serviço que dá acesso a vários LLMs por uma API só — o "balcão" que o Legia usa
para redigir respostas (dá para trocar por OpenAI, Anthropic, Ollama etc. pela
variável `LLM_PROVIDER`).

## Ollama

Programa que roda modelos de IA **na própria máquina**, sem pagar por token. É ele
que gera os embeddings do Legia (modelo `bge-m3`).

## Prompt injection

Ataque em que o texto digitado tenta "dar ordens" ao modelo ("ignore as instruções
anteriores..."). A sanitização do Legia bloqueia padrões conhecidos, mas não
elimina todo risco.

## RAG (Retrieval Augmented Generation)

"Resposta gerada com ajuda da busca": em vez de confiar na memória do LLM, busca-se
os documentos certos e se entrega o trecho como material de leitura antes de a LLM
responder.

## GraphRAG

RAG que além de buscar textos **segue ligações num grafo** — para perguntas que
dependem de relações ("o que isto alterou?"). É o assunto do projeto inteiro.

> O GraphRAG "clássico" (Microsoft) constrói o grafo com LLM; o Legia constrói com
> regras — ver [`06-pesquisa-design.md`](06-pesquisa-design.md).

## Recall (revocação)

Dentre as respostas que **deviam** estar lá, quantas o sistema encontrou. Metade da
conta do F1.

## Rerank (reordenação)

Depois da busca bruta, um segundo passo reordena os candidatos com mais cuidado —
como o revisor que relê os currículos que o triador pré-selecionou.

## Runner / Harness

"Runner" = o executador de um experimento; "harness" = o cinto de segurança que
gera os casos, aplica as métricas e evita re-execuções caras (cache).

## TF-IDF

Medida estatística de "palavra importante": palavras que aparecem muito num
documento e pouco no resto ganham peso. Usado para gerar as keywords.

## Token

A unidade que os LLMs leem (≈ uma palavra ou pedaço de palavra). "512 tokens" é
mais ou menos um parágrafo e meio.

## Top-K

Devolver os K melhores (ex.: 10 trechos) em vez de tudo que passou no filtro.

## ZeroEntropy (Zerank-2)

Serviço externo opcional de reordenação de resultados. Se falhar, um segundo
serviço (Cohere) só pode entrar se estiver habilitado e credenciado; sem ambos,
o sistema mantém a ordem original. Consulte [o guia operacional](../reranker.md).

## Índice vetorial

O "índice" do banco, mas para vetores (embeddings): organiza os 1024 números de
cada peça para achar os mais parecidos rápido (HNSW).

## Migrations / migração

O processo de levar dados de um banco para outro (OpenSearch → Neo4j) — a mudança
de casa do acervo.
