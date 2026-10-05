# 05 — Componentes: os módulos do código e o papel de cada um

Se a arquitetura é o mapa da casa, esta é a planta dos cômodos: cada "peça" do
código com sua função. Os caminhos de arquivo foram conferidos no commit
`009e227`. As caixas dos desenhos são **responsabilidades**, não classes Python
com esses nomes. Assim, o mapa fica legível antes de entrar nos detalhes.

## 5.1 Peças da consulta (online)

Uma pergunta entra pelo chat ou terminal, passa pela porta de consulta e segue
a esteira de busca. O revisor externo só atua se estiver disponível.

```mermaid
classDiagram
    direction LR
    class Chat
    class Terminal
    class Consulta
    class Esteira
    class Busca
    class Revisor
    class Vetores
    Chat --> Consulta : chama
    Terminal --> Consulta : chama
    Consulta --> Esteira : monta
    Esteira --> Busca : procura
    Busca --> Revisor : ordena
    Busca --> Vetores : traduz
```

| Peça do desenho | Arquivo | O que é, na analogia |
|---|---|---|
| **Terminal** | `main.py` | O quadro de comandos: `query`, `ui`, `migrate`, `enrich` etc. |
| **Chat** | `src/ui.py` | O balcão visual, feito com Gradio (ferramenta que transforma funções Python em página web). |
| **Consulta** | `src/legia_graphrag.py` | A porta comum: `query_hybrid_graphrag` e `query_graph_graphrag` montam as conexões necessárias. |
| **Esteira** | `src/retrieval/pipeline.py` | Liga validar → palavras-chave → entidades → buscar → formatar → redigir → montar resposta. Também tem variantes para só-grafo e para validação. |
| **Busca** | `src/retrieval/hybrid.py`, `src/retrieval/cypher.py`, `src/retrieval/cypher_agent/` | Os estoquistas: busca por números e por ligações; perguntas simples podem usar consultas prontas, outras usam agente com IA. |
| **Revisor** | `src/retrieval/ranking.py`, `src/retrieval/reranker.py` | Mistura os pesos e, quando configurado, pede a um serviço externo que reordene os trechos; há [regras de fallback](../reranker.md). |
| **Vetores** | `src/embedder.py`, `src/embeddings_factory.py` | O tradutor de texto em números, com resultados frequentes guardados em memória (cache) e envio em lotes ao Ollama. |

## 5.2 Peças da produção e da auditoria (offline)

Enquanto a produção prepara o mapa, a avaliação mede respostas e guarda relatórios.
São caminhos diferentes; a avaliação lê o sistema pronto, não cria as leis.

```mermaid
classDiagram
    direction LR
    class Importador
    class Enriquecimento
    class Semantica
    class Avaliacao
    class Relatorios
    Importador --> Enriquecimento : prepara
    Enriquecimento --> Semantica : amplia
    Avaliacao --> Relatorios : registra
```

| Peça do desenho | Arquivo | Papel |
|---|---|---|
| **Importador** | `src/migrate_opensearch/`, `scripts/migrate_opensearch_to_neo4j.py` | A mudança: varre o OpenSearch, transforma os registros e carrega lotes no Neo4j. |
| **Enriquecimento** | `src/enrich/` | Acrescenta artigos, temas, órgãos, palavras-chave, ligações entre normas e índices. |
| **Semântica** | `src/semantic/` | Acrescenta ligações entre artigos, temas, conceitos e trechos parecidos; roda separada do enriquecimento. |
| **Avaliação** | `src/evaluation/`, `scripts/run_evaluation.py` | O laboratório: monta experiências, executa perguntas, compara referências, usa cache e monta tabelas. Chama a mesma porta de consulta da seção 5.1. |
| **Relatórios** | `data/eval/` | A pasta das evidências e gráficos; o conteúdo muda a cada experimento. |

## 5.3 O que existe fora dos dois diagramas

- **`src/utils/sanitize.py`** — a catraca anti *prompt injection* (chamada pelo
  passo 1 do pipeline).
- **`src/prompts/cypher_agent.py`** — os textos (prompts) que guiam a LLM do agente
  Cypher.
- **`src/ui.py` + `src/rate_limiter.py`** — interface e limitador de consultas
  (`RATE_LIMIT_MAX`, proteção contra excesso de chamadas).
- **`src/retrieval/agent.py`** — agente opcional de vários passos: classifica,
  decompõe e pode refinar a busca; não é o caminho padrão do chat.
- **`src/graph_analysis/` + `scripts/analyze_graph.py`** — mede centralidade e
  comunidades do mapa para a pesquisa; ver [ADR-007](../adrs/ADR-007-cypher-vs-graph-algorithms.md).
- **`scripts/`** — utilitários de manutenção: sondas (`probe_*`),
  verificações (`check_*`), reconstrução (`recreate_neo4j_db.py`) e os CLI de
  avaliação/análise.
- **Ferramentas de apoio ao desenvolvimento** — o repositório carrega três geradas
  por ferramentas: `graphify-out/` (um grafo do próprio código, para perguntas tipo
  "como A se relaciona com B"), `openwiki/` (índice de evidências gerado) e
  `openspec/` (registro de mudanças planejadas). Não fazem parte do fluxo de
  pergunta do usuário.
- **Testes e revisão automática** — `tests/` verifica comportamentos do código;
  `.github/workflows/tests.yml` roda pytest, e `mira-review.yml`/
  `mira-push-review.yml` tratam da revisão por IA.
