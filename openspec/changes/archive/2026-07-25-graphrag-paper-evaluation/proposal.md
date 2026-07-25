## Why

> **Status (2026-07-25):** Superseded by `archive/2026-07-01-fix-graph-and-rerun-eval`. The end-to-end ablation (Curva 2 F1-vs-α with LLM), graph integrity report, and runner instrumentation deliverables were re-scoped and shipped under that change. This change is archived for traceability of the original 2026-06-30 proposal; remaining tasks (84 → 73) reflect the substantive work that was completed before scope was split.

O sistema Legia GraphRAG está funcional (~284 mil nós, ~686 mil relacionamentos, três modos de retrieval operacionais via parâmetros α/β) mas **não foi avaliado empiricamente**. Sem avaliação comparativa entre os modos (vetorial puro, híbrido, grafo puro), o trabalho é uma *demo* — não uma *pesquisa*.

A apresentação será para a disciplina de Inteligência Artificial do PPGCC/UNIFESP com o Prof. Didier A. Vega-Oliveros (pesquisador de Network Science / Complex Networks), que já demonstrou interesse específico pela topologia do grafo. O enunciado da disciplina exige **Artigo Original de 8 páginas + apresentação**, com peso 50% cada, e explicitamente **rejeita LLM como fonte principal de conteúdo** — exige "aplicação rigorosa de métodos (...) desenvolvimento próprio e reflexão científica". O prazo é de **7 dias** (apresentação em 1º de julho de 2026).

Esta change transforma o sistema existente em um estudo científico publicável, alinhado ao tema sugerido pelo próprio professor ("Prompt engineering, RAG, GraphRAG e variantes").

## What Changes

### Avaliação experimental (núcleo científico)
- **NEW** Harness de avaliação que executa os três modos de retrieval (vector-only com α=1.0, β=0.0; hybrid com α=0.6, β=0.4; graph-only com α=0.0, β=1.0) sobre o dataset de ~60 perguntas anotadas em `C:\Users\Frederico\Downloads\testes-rag.csv` (colunas `Pergunta`, `Resposta Certa`, `Embasamento` como ground truth de citações).
- **NEW** Métricas automatizadas: recall e precision de citações (normas do `Embasamento` recuperadas/citadas), F1, latência p95, taxa de resposta fora-do-escopo.
- **NEW** Varredura (ablação) de α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} para gerar curva F1-vs-α.
- **NEW** Relatório tabular por pergunta e agregado por categoria (referência a norma, tema, conceito, artigo).

### Análise topológica do grafo (essencial para o perfil do professor)
- **NEW** Estatísticas estruturais: distribuição de grau (por label), número de componentes conectados, densidade, assortatividade.
- **NEW** Centralidade: PageRank e Betweenness nas Normas (via GDS se disponível, ou networkx via exportação).
- **NEW** Detecção de comunidades (Louvain ou Leiden via GDS, ou networkx fallback) sobre Normas, mapeando clusters a áreas temáticas.
- **NEW** Identificação de "normas-ponte" (alto betweenness) e "normas-autoridade" (alto PageRank) para análise qualitativa.

### Entregáveis acadêmicos
- **NEW** Artigo de 8 páginas em formato SBC/SBPO com: introdução, lacunas, relacionados, estado da arte, metodologia, dataset, resultados experimentais, conclusões.
- **NEW** Apresentação (PDF) derivada do artigo, com ênfase em resultados visuais (curva α/F1, análise topológica, casos qualitativos).
- **NEW** Repositório apresentável: README narrativo, ADRs documentados, notebook de reprodutibilidade dos experimentos.

### Limpeza *somente onde afeta a apresentação*
- **MODIFY** `docs/graph-schema.md`: remover nó `Document` e relacionamento `GENERATES` (admitidos como não-implementados em `implementation-log.md §11`), alinhar contagens e relacionamentos ao estado real do grafo.
- **NEW** `README.md` na raiz com narrativa de "o que é / por quê / como rodar".

### Non-goals explícitos (postergados para depois da banca)
- Refactor da migração (`scripts/migrate_*` ↔ `src/migrate_opensearch/`) — não aparece na apresentação.
- Unificação das APIs `legia_graphrag.py` ↔ `retrieval/` — somente registrar qual é a "oficial" para o paper.
- Enxugamento de `main.py` para table-driven.
- Limpeza de `scripts/utils/check_*.py`.

## Capabilities

### New Capabilities
- `retrieval-evaluation`: harness experimental para medir e comparar a qualidade (recall/precision/F1 de citações) e eficiência (latência) dos modos de retrieval do GraphRAG, com suporte a ablação de parâmetros α/β sobre um dataset anotado.
- `graph-analysis`: cálculo e relatório de métricas topológicas do grafo Neo4j (distribuição de grau, componentes, centralidade, comunidades) para análise estrutural e identificação de nós relevantes.

### Modified Capabilities
Nenhuma. Não há specs anteriores em `openspec/specs/`; este é o primeiro change do projeto.

## Impact

**Código novo (escrito do zero)**:
- `src/evaluation/` (novo pacote): `harness.py`, `metrics.py`, `runner.py`, `report.py`, `__init__.py`.
- `src/graph_analysis/` (novo pacote): `topology.py`, `centrality.py`, `communities.py`, `__init__.py`.
- `scripts/run_evaluation.py`: CLI para orquestrar um experimento completo.
- `scripts/analyze_graph.py`: CLI para gerar relatório topológico.
- `scripts/utils/probe_gds.py`: já criado (verifica GDS instalado).

**Dados novos**:
- `data/raw/testes-rag.csv`: cópia do dataset de perguntas (substitui o caminho em Downloads).
- `data/eval/results/`: saídas JSON por run + CSV consolidado.
- `data/eval/figures/`: gráficos gerados (curva α/F1, distribuição de grau, etc.).

**Documentação nova**:
- `docs/paper/`: artigo (LaTeX ou Markdown), bibliografia `.bib`, figuras.
- `docs/presentation/`: slides.
- `docs/adrs/`: 5-7 Architectural Decision Records.
- `README.md`: narrativa de apresentação do projeto.
- `docs/graph-schema.md` (corrigido).

**Dependências Python novas**:
- `matplotlib` (gráficos) — verificar se já está via `scikit-learn`.
- `networkx` (fallback se GDS indisponível).
- `pyarrow` ou `pandas` (já transitive?) para ler/escrever CSV grande.
- `pyzotero` ou gerenciador BibTeX (opcional).

**Riscos**:
- **GDS pode não estar instalado** no Neo4j → plano de fallback via networkx (1 dia extra).
- **LLM OpenRouter tem custo e latência variável** → usar cache agressivo por (pergunta, modo) para não re-rodar.
- **60 perguntas × 5-7 configs × latência-LLM** pode levar horas → paralelização controlada com rate limiter existente (`src/rate_limiter.py`).
- **Ground truth informal** (coluna `Embasamento` é texto livre) → parser flexível de citações (`Res X/YY`, `Por Y/YY`, `Art N`).
