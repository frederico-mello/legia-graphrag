# Requirements: Legia GraphRAG

**Defined:** 2026-11-27
**Core Value:** Medições de recuperação reproduzíveis e auditáveis sobre o corpus normativo — nenhuma conclusão é publicada sem evidência reproduzível que a sustente.

> **Regra de origem:** cada requisito cita a evidência que o sustenta (PR, change OpenSpec, issue ou `.planning/codebase/CONCERNS.md`). Nenhum prazo, prioridade ou escopo foi inventado. Requisitos marcados **(proposto)** vêm do CONCERNS.md e ainda não têm decisão de prioridade ou marco. Lacunas estão em `PROJECT.md` → *Open Questions*.

## v1 Requirements

### Governança e integração M0 (GOV)

- [x] **GOV-01**: A pilha do piloto estrutural offline (estudo de ruído, importador, entrada materializada, reensaio) está integrada em `main` com a suíte offline passando — *PR #456 (`2e89a13`)*
- [x] **GOV-02**: As 4 changes OpenSpec do piloto estrutural estão validadas com `--strict`, arquivadas e sincronizadas em `openspec/specs/retrieval-evaluation/spec.md` — *PR #456 (`2e89a13`)*
- [x] **GOV-03**: `docs/paper/paper.md`, `docs/presentation/slides.md`, `docs/paper/paper_metrics.md` e `data/eval/retrieval_only_validation.md` exibem o aviso de quarentena pré-auditoria com os defeitos auditados — *PR #457 (`ceaa212`)*
- [x] **GOV-04**: A governança D6 (macro-changes por marco, WIP ≤ 2 / ≤ 3, PR obrigatória com `tests.yml` + `mira-review.yml`, 3 baldes SonarQube) está versionada em `AGENTS.md`; o `mira-review.yml` está suspenso desde 2026-10-25 por falta de cota no OpenCode Go (PR #459), sendo `tests.yml` o único gate obrigatório enquanto durar a suspensão. *PRs #457 (`ceaa212`) e #459 (`503c5b2`)*
- [x] **GOV-05**: `docs/ops/README.md` documenta D3 e a hibernação reversível da Frente B com as referências do arquivo local — *PR #457 (`ceaa212`)*
- [x] **GOV-06**: `openspec/changes/archive/` segue o padrão de nome com data (`2026-06-29-fix-path-injection-ingest-news`) — *PR #457 (`ceaa212`)*

### Modelo 1 — Anatomia da Degradação Estrutural (MOD)

- [ ] **MOD-01**: Com a norma como unidade, a leitura do grafo para o estudo segue exclusivamente D3: dump L0 → contêiner efêmero somente leitura com fachada C2 → pacotes L1 assinados com GPG, sem mutar a instância principal — *PR #457; decisão do pesquisador de 27/11/2026*
- [ ] **MOD-03**: O Estágio 1 analisa a estrutura das normas do `U_corpus` congelado, não perguntas: zero chamada de LLM e duas execuções sobre os mesmos pacotes L1 com hashes de resultados idênticos; ARI/NMI respeitam o estado inconclusivo de D5 — *decisão do pesquisador de 27/11/2026; `regras.md` D5/D11/D13*
- [ ] **MOD-04**: Com a norma como unidade, as medições já apuradas de composição de `:Norma` e esparsidade normativa da Frente B entram como evidência estrutural do Modelo 1, reaproveitadas e não remedidas — *PR #457, `docs/ops/README.md` §2; decisão de 27/11/2026*

> **Estado em 2026-11-28 (MOD-01, MOD-03, MOD-04) — implementado e verificado em fixtures; execução pré-registrada pendente.** As caixas permanecem desmarcadas porque a task 5.2 de `openspec/changes/stage1-normative-degradation/tasks.md` está aberta e a cadeia D3 não está provisionada. Evidência em `main` (PRs #481 `c5f0d6f` e #483 `7e882af`):
> - **MOD-01:** a fronteira L1 autenticada (assinatura GPG, fingerprint confiável do emissor, hashes e proveniência L0/C2, recusa antes da análise e sem fallback à origem) está implementada e testada com fixtures assinadas (tasks 1.1–1.3). Nenhum pacote L1 real do fluxo D3 foi lido.
> - **MOD-03:** zero LLM e ausência de rede no caminho analítico estão provados por sentinelas (task 4.3), e dois reensaios offline em processos e diretórios distintos produzem hashes idênticos **sobre pacotes de teste** (task 5.1). Falta a mesma prova sobre pacotes L1 reais (task 5.2).
> - **MOD-04:** o relatório e a caracterização do Estágio 1 trazem as medições da Frente B como contexto histórico datado, por referência a `docs/ops/README.md` §2 e marcadas como não reexecutadas (task 5.3). Só há saída sobre fixtures; a entrega empírica depende da task 5.2.
> - O ensaio exploratório local de 28/11/2026 (perfil de conveniência, independente de D3, não confirmatório) **não** conta como evidência para estes requisitos nem preenche a task 5.2. Registro: `openspec/changes/stage1-normative-degradation/ensaio-exploratorio-rq1.md`.

- [ ] **MOD-02**: Estágio 2 (RQ2): estudo controlado de recuperação e mitigação do ruído estrutural, por ablação pareada A/B da via indireta `DISCUTE_SOBRE` no ramo `Tema` de `src/retrieval/cypher.py`. O estudo reusa o harness `src/evaluation/structural_study` sem reimplementá-lo e fixa α=0,6/β=0,4, k=5, ordenação comum antes do `LIMIT 50`, o gabarito `data/raw/testes-rag-annotated.csv` (SHA-256 `30fb9357…`), as 54 legislativas `in_scope` e um piloto de até 6 temáticas. A análise é descritiva, pareada por pergunta e segue o pré-registro de 2026-11-27. A execução real fica condicionada a autorização futura explícita, com gate somente leitura via D3; sem ela, o resultado é só mecanismo em fixture — *change `openspec/changes/stage2-controlled-retrieval-ablation/`; protocolo arquivado da #456; decisão do pesquisador de 27/11/2026 (título mantido; OQ 3 respondida para o Estágio 2)*

> **Estado em 2026-11-28 (MOD-02) — implementado e verificado em fixtures; execução pré-registrada pendente.** As PRs #479 (`46205ee`) e #480 (`683f94f`) revisaram a seção 8 do pré-registro e registraram a coorte suplementar B-11 (`data/raw/testes-rag-tema-11.csv`) como desvio pré-dados; a PR #482 (`43fcbec`) entregou as tasks 1.1–1.3 e 2.1–2.4 de `openspec/changes/stage2-controlled-retrieval-ablation/tasks.md`. A caixa permanece desmarcada porque as tasks 3.1 (piloto real) e 3.2 (rodada completa) estão abertas: dependem de autorização explícita e de pacotes L1 do fluxo D3. Sem elas, o resultado é só mecanismo em fixture.

> Estágios além do Estágio 2, seus entregáveis e critérios de "pronto" **não estão especificados** no repositório.

### Frente B — `study-normative-text-communities` (NORM)

*Change OpenSpec em `frederico-mello/study-normative-text-communities` e preservada no branch local `archive/normative-study-paused-2026-11-27`; a tag `archive-normative-study-2026-11-27` citada anteriormente não foi publicada no `origin`; 4 itens em 'A Fazer' no GitHub Project 35; Frente B hibernada desde 2026-11-27 (OQ 1 respondida pelo #457, `ceaa212`). Datas abaixo são as do quadro e, segundo o `proposal.md`, "alvos do plano de estudo, não compromisso de execução".*

- [ ] **NORM-01**: Portão de decisões e credencial de leitura concluído — tasks §0 abertas 0.5 e 0.6 (emissão da v2 congelada das regras); D10 permanece aberto e não é decidido aqui — *issue #452; quadro: 2026-11-11*
- [ ] **NORM-02**: Acesso somente leitura e retrato congelado — tasks §1 abertas 1.2 e 1.3 — *issue #453; quadro: 2026-11-11*
- [ ] **NORM-03**: Auditoria de dados, relações e revisão humana — tasks §2 abertas 2.1, 2.2 e 2.6–2.9, com avaliador único (D9) declarado como limitação — *issue #454; quadro: 2026-11-11*
- [ ] **NORM-04**: Agrupamento textual (TF-IDF + k-means), comunidades (Louvain/NetworkX), comparação (ARI, NMI, tabela de contingência) e validação — tasks abertas 3.1, 4.1 e 4.3–4.7 — *issue #455; quadro: 2026-11-17*

### Riscos do CONCERNS.md (RISK) — propostos

- [ ] **RISK-01** *(proposto)*: O limite de requisições da UI é por usuário e não se perde ao reiniciar o processo (hoje `client_id` é fixo `"gradio-user"` e o estado fica em memória, `src/ui.py`)
- [ ] **RISK-02** *(proposto)*: A UI exige autenticação por padrão e `--share` não expõe a UI sem login (`main.py`)
- [ ] **RISK-03** *(proposto)*: `sanitize_query` testa os padrões no texto **já sem caracteres de controle**, de modo que uma única chamada rejeita entradas como `DE\x00LETE`. Só depois disso a chamada duplicada em `src/ui.py:393-394` pode ser removida, mantendo os testes de `tests/test_ui.py:683-695`; as chamadas do pipeline (`src/retrieval/pipeline.py:95` e `:97`) passam a ter a mesma garantia. Além disso, texto legítimo com palavras bloqueadas (por exemplo "remove", em qualquer caixa) não é rejeitado indevidamente, e a detecção de injeção cobre variantes em português e a caixa dos dois padrões de tag (`<system>` e `[system]`), os únicos que hoje diferenciam maiúsculas (`src/utils/sanitize.py`)
- [ ] **RISK-04** *(proposto)*: Operações destrutivas (`DETACH DELETE` e `DROP DATABASE`) têm confirmação ou guarda **prévia** (não só contagem após o fato) em todos os pontos de entrada, incluindo `scripts/utils/recreate_neo4j_db.py`, que hoje roda `DROP DATABASE neo4j` sem guarda nem confirmação, `scripts/rerun_articles.py`, que roda `MATCH (a:Artigo) DETACH DELETE a` com guarda mas sem confirmação, e `scripts/utils/clear_neo4j.py`, que apaga sem confirmar, e os `except` amplos/silenciosos registram a falha (`src/graph_ops_safety.py`, análise de grafo)
- [ ] **RISK-05** *(proposto)*: Artefatos gerados (`data/eval/results/`, `graphify-out/`, `.task_orchestrator/*.db*`) saem do versionamento e as dependências ficam fixadas com lockfile (`requirements.txt`)
- [ ] **RISK-06** *(proposto)*: Scripts de escrita no grafo e o pipeline de enriquecimento têm testes, e a CI tem um serviço Neo4j para testes de integração

## v2 Requirements

Reconhecidos, mas sem compromisso no roadmap atual.

### Frente B — extensões dependentes de D10

- **NORM-V2-01**: Classificação supervisionada e regras de associação no estudo normativo — fora do marco mínimo até o alinhamento D10 (`proposal.md`)
- **NORM-V2-02**: Análise de pares — depende de decisão explícita (`proposal.md`)

### Dívida técnica pós-M4

- **DEBT-V2-01**: Restante das ~400 issues SonarQube `[SQ:*]` fora dos baldes P0 e *Clean as You Code* — adiado para depois de M4, fora do Project 35 (D6)

## Out of Scope

| Feature | Reason |
|---------|--------|
| Mutação do grafo de origem no estudo | Proibida pelo `proposal.md` da Frente B e por D3 |
| Coleta externa / envio de textos a serviços externos no estudo | Proibido sem nova autorização (`proposal.md`) |
| Citar ou submeter o rascunho atual do artigo e dos slides | Em quarentena pré-auditoria (PR #457) |
| RBAC vivo para leitura do grafo | Substituído por D3 (PR #457) |
| Louvain via GDS no estudo normativo | A projeção GDS escreve no catálogo da instância original (`proposal.md`, divergência declarada) |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| GOV-01 | Phase 1 | Complete |
| GOV-02 | Phase 1 | Complete |
| GOV-03 | Phase 1 | Complete |
| GOV-04 | Phase 1 | Complete |
| GOV-05 | Phase 1 | Complete |
| GOV-06 | Phase 1 | Complete |
| MOD-01 | Phase 2 | Pending (fronteira L1 implementada em fixtures; leitura real via D3 pendente — task 5.2) |
| MOD-02 | Phase 2.1 | Pending (implementado em fixtures — tasks 1.1–1.3 e 2.1–2.4; execução real pendente — tasks 3.1/3.2) |
| MOD-03 | Phase 2 | Pending (implementado em fixtures; reensaio sobre L1 real pendente — task 5.2) |
| MOD-04 | Phase 2 | Pending (contexto histórico integrado em fixtures; entrega empírica pendente — task 5.2) |
| NORM-01 | Phase 3 | Pending |
| NORM-02 | Phase 3 | Pending |
| NORM-03 | Phase 3 | Pending |
| NORM-04 | Phase 3 | Pending |
| RISK-01 | Phase 4 | Pending |
| RISK-02 | Phase 4 | Pending |
| RISK-03 | Phase 4 | Pending |
| RISK-04 | Phase 5 | Pending |
| RISK-05 | Phase 5 | Pending |
| RISK-06 | Phase 5 | Pending |

**Notas de rastreabilidade:**
- Phase 3 (NORM-01..04) está **bloqueada/aguardando decisão** (Open Question 1, D10); o mapeamento reflete os itens do Project 35, não uma decisão de retomada.
- Phases 4 e 5 (RISK-01..06) são fases **propostas**: o agrupamento é temático e não implica prioridade nem marco (Open Questions 4 e 6).
- Phase 2 cobre o Estágio 1 (RQ1); Phase 2.1 cobre o Estágio 2 (RQ2, MOD-02). Nenhum estágio além desses está especificado.
- MOD-01..MOD-04 seguem "Pending" em 2026-11-28: a integração offline entrou em `main` (#481, #482, #483), mas a execução pré-registrada depende de pacotes L1 do fluxo D3, ainda não provisionado, e de autorização explícita.

**Coverage:**
- Requisitos ativos: 20
- Mapped to phases: 20 (Phase 1: 6, Phase 2: 3, Phase 2.1: 1, Phase 3: 4, Phase 4: 3, Phase 5: 3)
- Unmapped ativos: 0 ✓

---
*Requirements defined: 2026-11-27*
*Last updated: 2026-11-28 — estado de MOD-01..MOD-04 após os merges #479–#483; nenhuma caixa marcada (2026-11-27: MOD-02 especificado, Estágio 2, change `stage2-controlled-retrieval-ablation`)*
