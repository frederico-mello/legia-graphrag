# 03: Fluxo principal, da pergunta à resposta (e a montagem do banco)

Esta é a parte mais importante do pacote: o que acontece **clico a clico** quando
alguém usa o sistema.

## 3.1 A consulta: uma pergunta, do início ao fim

Em uma frase: a pergunta é validada e transformada em pistas (entidades), que
alimentam dois caminhos de busca: um por "parecendo" e outro pelo "mapa". Os
resultados são misturados na proporção α/β e entregues a um modelo de linguagem
para redigir uma resposta baseada nas normas encontradas. O desenho mostra o
modo **híbrido**; no modo “só grafo”, a busca vetorial é pulada.

```mermaid
sequenceDiagram
    autonumber
    participant U as Pessoa
    participant A as Chat ou terminal
    participant P as Esteira
    participant M as Modelo local
    participant B as Mapa das normas
    participant R as Revisor
    participant L as Redator IA
    U->>A: digita a pergunta
    A->>P: envia a consulta
    P->>P: valida e extrai pistas
    P->>L: pede termos de busca
    L-->>P: termos sugeridos
    P->>M: pede numeros da pergunta
    M-->>P: numeros prontos
    P->>B: busca por sentido e ligacoes
    B-->>P: trechos encontrados
    P->>P: combina pesos e remove repeticoes
    opt servico de revisao configurado
        P->>R: pede nova ordem dos trechos
        R-->>P: trechos reordenados
    end
    P->>L: pede resposta baseada nos trechos
    L-->>P: devolve resposta
    P-->>A: resposta e contexto usado
    A-->>U: mostra resposta e fontes
```

Cada número da coluna esquerda é um passo; veja o que cada um faz:

1. **Validar** (`src/utils/sanitize.py`): bloqueia alguns padrões de *prompt injection*
   (texto malicioso que tenta dar ordens ao modelo, por exemplo, "ignore as instruções
   anteriores"). É uma catraca de segurança na entrada, não proteção infalível.
2. **Palavras-chave** (LLM): o modelo sugere termos úteis para a busca. É aqui que
   a LLM aparece pela primeira vez para ajudar a procurar, ainda não para responder.
3. **Extrair entidades** (`src/retrieval/entities.py`, regex): reconhece padrões do
   direito: `Lei 10.261`, `Res 9/2024`, `Art. 12`, temas e siglas de órgãos.
4. **Vetor da pergunta** (Ollama local): no modo híbrido, a pergunta vira 1024
   números com o mesmo modelo que indexou tudo. Isso permite a comparação.
5. **Busca vetorial** no Neo4j: "me dê os 10 trechos mais parecidos" (índice HNSW,
   busca aproximada e rápida).
6. **Busca estrutural**: consultas Cypher fixas seguem os fios do grafo. Se as
   entidades são só Lei/Artigo, o caminho direto (sem LLM) resolve; se envolvem
   Tema ou Órgão, que exigem correspondência flexível (texto completo, "contém"),
   entra o **agente Cypher** (`src/retrieval/cypher_agent/`), em que uma LLM escolhe
   quais ferramentas de consulta executar. Se o caminho direto vier vazio, ele
   também tenta o agente como segunda via.
7. **Combinar** (`rerank_hybrid` em `src/retrieval/ranking.py`): pontua
   `α × score_do_vetor + β × score_do_grafo`, remove trechos duplicados e corta
   no `top_k`. É a "mistura na proporção"; veja [ADR-004](../adrs/ADR-004-hybrid-alpha-beta.md).
8. **Revisão externa opcional** (`src/retrieval/reranker.py`): tenta o ZeroEntropy
   configurado; se indisponível, a Cohere só entra com `RERANK_FALLBACK_ENABLED=true`
   e sua própria credencial, após o [gate operacional](../reranker.md#gate-operacional-antes-da-produção).
   Sem nenhum serviço ativo, mantém a ordem anterior e continua a consulta.
9. **Redigir** (LLM): o modelo recebe os trechos montados em contexto e escreve a
   resposta orientada a **citar as normas** (a avaliação verifica essas citações).
10. **Montar** (`create_context_assembly_step`): devolve a resposta junto com o
    contexto usado e os *metadados* (entidades detectadas, ferramentas usadas,
    densidade do subgrafo tocado). Esses dados alimentam a avaliação.

> **Dois formatos de resposta:** `query_hybrid_graphrag` (mistura α/β) e
> `query_graph_graphrag` (só o grafo) compartilham validação, extração de pistas,
> formatação e redação. A opção só-grafo não gera vetor nem faz busca vetorial.

## 3.2 A montagem do banco: o trabalho offline

Antes de qualquer pergunta, alguém precisa montar a fichoteca. Os comandos do
`main.py` seguem uma ordem; o estado de cada fase é salvo em *checkpoints*
(marcas de até onde foi executado). **Não** conclua disso que se pode forçar uma
segunda migração sem análise: o histórico registra corrupção por migrações repetidas.

```mermaid
flowchart LR
    O["Acervo original"] --> I["Importar normas"] --> R["Completar textos"] --> V["Gerar numeros"] --> E["Extrair ligacoes"] --> S["Criar ligacoes por sentido"] --> B[("Mapa pronto")]
    M["Modelo local"] --> V
```

| Comando | O que faz (analogia) |
|---|---|
| `python main.py migrate` | **A mudança:** leva tudo do arquivo original (OpenSearch) para a fichoteca nova (Neo4j), em lotes. |
| `python main.py repopulate` | **O reforço:** popula as normas que faltam. |
| `python main.py embeddings --type all` | **A tradução:** todo texto vira 1024 números, pelo Ollama local. |
| `python main.py enrich` | **O enriquecimento:** extrai artigos por regex, cria temas e órgãos, liga norma↔norma (ALTERA, REVOGA, SUPERSEEDS) e gera keywords por TF-IDF (uma medida de "palavra importante"; veja o [glossário](glossario.md#tf-idf)). |
| `python main.py semantic` | **A camada mais cara:** cria ligações semânticas (DISCUTE_SOBRE, MENTIONS e SIMILAR_TO entre trechos com similaridade de cosseno acima de 0.8). Roda separada do `enrich` porque depende dos embeddings já estarem estáveis (ADR-005), e cada fase tem seu próprio *checkpoint* (marca de "até onde cheguei"). |

> **Cuidado registrado no [schema](../graph-schema.md):** migrações repetidas já
> criaram normas com UUID no lugar da chave natural `id_norma` (ex.: `10.261/1968`).
> Hoje `main.py` impede, por padrão, repetir uma migração concluída via checkpoint;
> **não use `--force` sem verificar o estado e o plano de recuperação do banco**.
> A regra de unicidade (`UNIQUE`) é outra defesa, não substitui backup e inspeção.

## 3.3 A avaliação: o laboratório do artigo

Este desenho resume as etapas do experimento; ele mede resultados de consultas,
não alimenta nem modifica o acervo de leis.

```mermaid
flowchart LR
    DS["Dataset anotado: 127 perguntas"] --> RUN["Runner: 3 modos + ablacao de alphas"]
    RUN --> CACHE["Cache SHA-256 por configuracao"]
    CACHE --> MET["Metricas: F1 de citacoes + latencia"]
    MET --> REL["Relatorios: CSV, tabelas, graficos"]
```

- **Dataset** (`data/raw/testes-rag-annotated.csv`): 127 perguntas com resposta
  certa, embasamento (quais normas deveriam ser citadas) e categoria.
- **Runner** (`scripts/run_evaluation.py`): roda cada pergunta nos modos canônicos
  (`--smoke` para testar, `--full` para o completo, incluindo ablação de 6 valores
  de α). Cada execução é um "run" com réplicas (3× com sementes distintas, para
  diluir a variância do LLM).
- **Cache** (`src/evaluation/cache.py`): cada execução é indexada pelo SHA-256
  (impressão digital) da configuração; quando existe resultado compatível salvo,
  evita repetir chamadas à API. Gerar só o relatório não precisa de nova consulta.
- **Métricas** (`src/evaluation/metrics.py`): um leitor de regex extrai as citações
  da resposta do sistema e compara com o gabarito; daí nasce o **F1** (equilíbrio
  entre citar tudo que devia e não citar o que não devia; veja o
  [glossario](glossario.md#f1)).
- **Relatórios** (`src/evaluation/report.py`): tabela principal, curva F1 × α,
  scatter precisão × revocação, heatmap por categoria e estudos de caso.
  Resultados já gerados estão em `data/eval/`; a quantidade de arquivos muda.
