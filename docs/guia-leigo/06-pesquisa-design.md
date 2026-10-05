# 06 — Pesquisa: o que a web confirmou (ou mudou) nas decisões de design

Este capítulo preserva a pesquisa do **pacote original**, feita em 02/10/2026
com o Parallel CLI (v0.9.3: três buscas e leitura das páginas-fonte). **Não é
uma nova consulta feita na data de integração deste guia.** Os links permitem
revisar as fontes caso versões ou políticas tenham mudado.

## Achado 1 — O nome "GraphRAG" tem um pai, e o Legia é um primo

**Fonte:** [Project GraphRAG — Microsoft Research](https://www.microsoft.com/en-us/research/project/graphrag/)
(página lida em 02/10/2026).

A Microsoft define GraphRAG como "extração de texto + análise de rede + prompts e
resumos com LLM num sistema ponta a ponta", e o grafo deles é explicitamente
**"LLM-Derived"** (derivado de LLM): o modelo de linguagem lê os documentos e
*inventa* as entidades e ligações. Eles também têm os modos de busca *local* e
*global* e, depois, DRIFT e LazyGraphRAG.

**O que isso mudou na explicação:** confirmou que Legia pertence a essa família —
e revelou a diferença central. No Legia, o grafo **não é inteiramente criado por LLM**: as
ligações vêm de regras (regex que acha "altera/revoga" no texto, listas de temas e
órgãos, dicionário de conceitos, similaridade numérica). A LLM do Legia trabalha
só na ponta (palavras-chave, agente Cypher, redação da resposta). Isso está
escrito no código (`src/enrich/`, `src/semantic/`), não é achado externo.

> **(inferência)** A escolha por regras em vez de LLM para construir o grafo parece
> voltada a **determinismo e custo** (regra reproduz exatamente; LLM varia e cobra
> por token) — é a minha leitura do benefício, não uma declaração de intenção nos
> documentos do projeto.

## Achado 2 — O modelo de embeddings e a receita de pipeline que ele recomenda

**Fonte:** [BAAI/bge-m3 — Hugging Face](https://huggingface.co/BAAI/bge-m3)
(página lida em 02/10/2026).

O cartão do modelo diz: **multi-funcionalidade** (busca densa + esparsa + multi-vetor
num modelo só), **multi-linguagem** (mais de 100 idiomas) e **multi-granularidade**
(textos de frases curtas até 8192 tokens). E, num trecho que vale ouro para este
projeto, os autores do modelo recomendam: *"hybrid retrieval + re-ranking"* —
busca híbrida seguida de reordenação.

**O que isso mudou na explicação:** confirmou por dentro a decisão ADR-002 (bge-m3
por ser multilíngue — PT-BR com citações latinas — e aguentar chunks longos, sem
custo de API porque roda no Ollama local) **e** deu o carimbo da literatura para a
forma do pipeline do Legia: buscar por dois caminhos e depois reordenar é
compatível com a receita que os autores do modelo sugerem. O Legia mistura pesos
localmente e oferece reordenação externa por ZeroEntropy; Cohere pode atuar como
segunda opção **somente se habilitada** — ver [guia do revisor](../reranker.md).

## Achado 3 — A segunda opção de backend vem do pacote oficial do Neo4j

**Fonte:** exemplo
[HybridCypherRetriever — neo4j-graphrag-python (GitHub)](https://github.com/neo4j/neo4j-graphrag-python/blob/main/examples/retrieve/hybrid_cypher_retriever.py)
e [documentação de API do pacote](https://neo4j.com/docs/neo4j-graphrag-python/current/api.html)
(páginas lidas em 02/10/2026).

O pacote oficial `neo4j-graphrag` oferece um `HybridCypherRetriever` que faz, numa
única chamada: busca vetorial + busca por texto completo + uma travessia do grafo
por um Cypher de "retrieval" personalizado — o análogo ao que o Legia faz à mão com
dois caminhos separados.

**O que isso mudou na explicação:** deu sentido à variável
`HYBRID_RETRIEVER_BACKEND` do README: a opção `graphrag` é o buscador
oficial rodando por fora. O [design arquivado do teste D5](../../openspec/changes/archive/2026-09-24-graphrag-performance-overhaul/design.md)
registra a comparação: naquele teste,
o backend oficial teve **+1,9 pp de F1**, mas **p50 ~1,7 s** (contra ~0,11 s
do caminho `custom`). O default permaneceu `custom` e pode ser trocado por
variável de ambiente. O JSON bruto citado no design não está versionado neste
checkout; não reproduzimos a medição. Não generalize os números.

## O que a pesquisa NÃO mudou

- A leitura da arquitetura (pipeline de 7 passos, busca dupla α/β, fases offline)
  não mudou: ela veio do código e de `docs/`.
- Essas fontes externas explicam conceitos; **não** provam que toda a documentação
  interna continue atual. Por exemplo, `docs/architecture.md` cita um padrão de
  modelo diferente do configurado em `src/config.py`.

## Honestidade sobre a pesquisa

- No pacote original, três buscas foram executadas com `parallel-cli search` (modo `fast`); os excertos
  vieram enxutos, então o corpo do texto veio de `web_extract` nas páginas-fonte
  acima.
- A página de desenvolvedor do Neo4j
  (`neo4j.com/developer/genai-ecosystem/graphrag-python`) **não pôde ser extraída**
  (bloqueada pelo extrator como "endereço de rede privada"); substituí pelo exemplo
  no GitHub e pela documentação de API, que cumprem o mesmo papel.
- As datas de acesso são 02/10/2026; o conteúdo das páginas pode ter mudado.
