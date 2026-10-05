# 02: Arquitetura, as peças e suas conexões

A arquitetura do Legia tem **três blocos** que trabalham em horários diferentes:

1. **Produção do banco (offline, por etapas controladas):** copia documentos do
   OpenSearch da UNESP para o Neo4j e os transforma em fichas ligadas.
2. **Consulta (online, toda vez que alguém pergunta):** o pipeline que vai da
   pergunta até a resposta citando normas.
3. **Avaliação (offline, para o artigo):** o laboratório que mede a qualidade.

## Diagrama de arquitetura: montagem do acervo

Primeiro, o acervo original é importado e enriquecido com ligações. O modelo local
ajuda a transformar textos em números para compará-los; o mapa fica no Neo4j.

```mermaid
flowchart LR
    O["Acervo original"] --> I["Importar normas"] --> E["Ligar as fichas"] --> B[("Mapa das normas")]
    V["Modelo local"] --> E
```

## Diagrama de arquitetura: consulta

Depois, uma pergunta atravessa a esteira de busca e redação. As caixas representam
responsabilidades; o [passo a passo](03-fluxo-principal.md) mostra o caminho real.

```mermaid
flowchart LR
    P["Pessoa"] --> U["Chat ou terminal"] --> C["Esteira de consulta"] --> D["Duas buscas"]
    D --> B[("Mapa das normas")]
    D --> R["Ordenar trechos"] --> L["Redigir resposta"] --> S["Resposta com fontes"]
    V["Modelo local"] --> D
```

O “laboratório” de avaliação chama a mesma porta de consulta (`src/legia_graphrag.py`)
e mede as respostas, **não** passa pela tela de chat. A redação usa um modelo de IA
configurável; a reordenação externa é opcional. O segundo desenho simplifica as
idas e voltas ao banco e ao modelo para ficar legível.

## As peças, em linguagem do dia a dia

| Peça | Na analogia | O que faz |
|---|---|---|
| **Neo4j** | A fichoteca com fios | O banco de dados em forma de grafo guarda as leis (nós), os trechos (chunks) e os fios entre eles. Guarda também o índice de similaridade (HNSW). |
| **OpenSearch da UNESP** | O arquivo original | Base de onde os documentos vêm (índice `leg20`). É a fonte de verdade inicial; o Neo4j é construído a partir dela. |
| **Ollama local** | O tradutor de textos em números | Roda o modelo `bge-m3` na própria máquina e converte textos em *embeddings* (1024 números), sem custo de API. |
| **LLM via OpenRouter** | O redator | Sugere palavras-chave e redige uma resposta orientada a citar as normas. O modelo e o serviço podem mudar por configuração (`LLM_PROVIDER`, `LLM_MODEL`). |
| **Pipeline de consulta** | O balcão de atendimento | A esteira fixa de passos: limpar a pergunta → palavras-chave → entidades → buscar → formatar → redigir → montar. |
| **Busca híbrida** | Os dois estoquistas | Um procura por parecendo (vetor) e outro pelo mapa (Cypher); depois misturam na proporção α/β. |
| **Reordenação externa** | O revisor (opcional) | Tenta ZeroEntropy quando configurado; se falhar, pode tentar Cohere, **somente** se o fallback estiver habilitado e autorizado. Sem serviço disponível, conserva a ordem dos trechos. Consulte [as condições de uso](../reranker.md). |
| **UI Gradio / CLI** | A recepção | Interface de chat (`main.py ui`) ou terminal (`main.py query`). |
| **Ingestão e enriquecimento** | A produção | Rotinas `migrate`, `repopulate`, `embeddings`, `enrich`, `semantic`; veja o [fluxo de montagem](03-fluxo-principal.md). |
| **Avaliação experimental** | O auditor | Roda as perguntas anotadas, mede F1 de citações e latência, gera relatórios. |

## Duas portas de entrada, um só núcleo

Tanto o chat (Gradio) quanto a linha de comando chamam as mesmas funções em
`src/legia_graphrag.py` (`query_hybrid_graphrag`, `query_graph_graphrag`). Existe
ainda um caminho opcional mais elaborado: `query_with_agent`, um agente em
LangGraph que decompõe a pergunta e refina a busca. Ele é mantido como camada opcional
fora da avaliação quantitativa porque é lento (~30 s) e variável (decisão
registrada no ADR-006).

> **Nota sobre "backends" da busca híbrida:** a variável `HYBRID_RETRIEVER_BACKEND`
> escolhe entre `custom` (implementação própria) e `graphrag` (buscador do pacote
> `neo4j-graphrag`). O padrão é `custom`. Em um experimento documentado no
> [design arquivado](../../openspec/changes/archive/2026-09-24-graphrag-performance-overhaul/design.md),
> o segundo ganhou 1,9 ponto percentual de F1,
> mas teve p50 de ~1,7 s, contra ~0,11 s do primeiro. São medições daquele teste,
> não promessa de rapidez em outros ambientes. O JSON bruto citado no design
> não está versionado neste checkout. Detalhes da pesquisa em
> [`06-pesquisa-design.md`](06-pesquisa-design.md).

## Stack resumido

| Camada | Tecnologia |
|---|---|
| Banco de grafo | Neo4j 5.x (Community) |
| Índice de similaridade | nativo do Neo4j (HNSW + cosseno, 1024 dimensões) |
| Embeddings | `BAAI/bge-m3` via Ollama local |
| LLM | OpenRouter (padrão `qwen/qwen3.6-plus` no `.env.example`; a doc de arquitetura cita outro modelo antigo) |
| Encadeamento do pipeline | LangChain/LCEL (uma forma de "ligar passos em esteira") |
| Agente opcional | LangGraph |
| Fonte dos dados | OpenSearch (`leg20`) |
| Interface | Gradio |
| Avaliação/gráficos | pandas, matplotlib, networkx |

> **Documentação em tempos diferentes:** `.env.example` e `src/config.py` definem
> `qwen/qwen3.6-plus` para a consulta. O antigo [documento técnico](../architecture.md)
> ainda cita `inception/mercury-2:nitro` como padrão, e `src/evaluation/harness.py`
> mantém esse valor como fallback de avaliação. Não confunda os dois contextos.
