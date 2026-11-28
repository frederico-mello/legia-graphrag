# Legia GraphRAG

## What This Is

Sistema GraphRAG de perguntas e respostas sobre a legislação da UNESP e, ao mesmo tempo, plataforma de estudo empírico sobre o impacto da estrutura de grafo na recuperação de documentos jurídicos (`README.md`). Indexa ~26k nós `:Norma` em Neo4j e responde em português combinando busca vetorial (BAAI/bge-m3), padrões Cypher estruturais e combinação híbrida α/β, via CLI (`main.py`) e UI Gradio (`src/ui.py`). O público é o pesquisador (estudo de Mineração de Dados / artigo acadêmico) e usuários de consulta normativa.

## Core Value

Medições de recuperação reproduzíveis e auditáveis sobre o corpus normativo — nenhuma conclusão (artigo, slides, estudo) é publicada sem evidência reproduzível que a sustente.

*Fonte: quarentena acadêmica do PR #457 (rascunhos pré-auditoria não devem ser citados) e `proposal.md` do change `study-normative-text-communities` ("documentar versões, parâmetros e evidências sem inventar resultados").*

## Requirements

### Validated

<!-- Inferido do código existente (.planning/codebase/ARCHITECTURE.md, STACK.md) e das specs em openspec/specs/. -->

- ✓ Ingestão/migração OpenSearch → Neo4j com checkpoint retomável (`src/migrate_opensearch/`, `src/checkpoint.py`) — existing
- ✓ Enriquecimento do grafo: relações normativas e semânticas, embeddings bge-m3 (`src/enrich/`, `src/semantic/`, `src/embedder.py`; specs `norma-relationships`, `semantic-relationships`) — existing
- ✓ Recuperação vetorial, estrutural e híbrida α/β com dois backends (`custom`, `graphrag`) (`src/retrieval/`; spec `hybrid-retrieval`) — existing
- ✓ Pipeline linear e agente LangGraph para Q&A (`src/retrieval/pipeline.py`, `src/retrieval/agent.py`) — existing
- ✓ Reranker com fallback (spec `reranker-fallback`) e recuperação por tema (spec `theme-retrieval`) — existing
- ✓ Configuração de provedores LLM/embeddings por fábricas e env vars (spec `llm-provider-config`) — existing
- ✓ UI Gradio de consulta com evidência por turno (specs `ui-query`, `turn-evidence`) — existing
- ✓ Guarda de operações destrutivas no grafo por contagem antes/depois (`src/graph_ops_safety.py`; spec `graph-ops-safety`) — existing
- ✓ Resolução segura de caminhos (spec `safe-path-resolution`) — existing
- ✓ Avaliação de recuperação e harness rápido (specs `retrieval-evaluation`, `fast-retrieval-eval`), estatísticas de corpus e análise de grafo (specs `corpus-statistics`, `graph-analysis`) — existing

**Marco M0 (governança e integração), concluído em 2026-11-27:**
- [x] Integrar em `main` a pilha do piloto estrutural offline e arquivar as 4 changes OpenSpec concluídas (PR #456, `2e89a13`)
- [x] Quarentena acadêmica de `docs/paper/`, `docs/presentation/` e `data/eval/retrieval_only_validation.md`; governança D6 em `AGENTS.md`; `docs/ops/` com D3 e hibernação da Frente B; normalização de `openspec/changes/archive/` (PR #457, `ceaa212`; suspensão do Mira registrada pela PR #459, `503c5b2`)

### Active

<!-- Compromissos atuais com evidência. Nada aqui foi inventado; riscos do CONCERNS.md entram como PROPOSTOS. -->

**Programa principal — Modelo 1 (*Anatomia da Degradação Estrutural*):**
- [ ] Estágio 1 definido pelo pesquisador em 27/11/2026: degradação estrutural significa **estrutura das normas**, não as 54 perguntas. Unidade norma no `U_corpus` congelado (base de 8.764 IDs numéricos, exclusões D11/D13); D3 exclusivo, zero chamadas de LLM, duas execuções dos mesmos L1 com hashes idênticos, ARI/NMI inconclusivos conforme D5 e reaproveitamento das medições da Frente B. Integração offline em `main` desde 28/11/2026 (#481, #483), verificada em fixtures; execução pré-registrada não concluída: a task 5.2 aguarda a cadeia D3 e autorização explícita.
- [ ] Estágio 2 (RQ2, MOD-02): estudo controlado de recuperação e mitigação do ruído estrutural, com ablação pareada A/B da via indireta `DISCUTE_SOBRE` no ramo `Tema`. Reusa o harness `src/evaluation/structural_study` e o protocolo da #456 arquivada, com pré-registro de 2026-11-27. A execução real só ocorre com autorização futura explícita via D3; sem ela, o resultado é mecanismo em fixture. Especificado em `openspec/changes/stage2-controlled-retrieval-ablation/`; não executado.
- [ ] Fluxo único de leitura do grafo D3: `Dump L0 → Contêiner Efêmero RO + Fachada C2 → Pacotes L1 Assinados GPG` (PR #457, `docs/ops/README.md`)

**Frente B — change `study-normative-text-communities` (itens #452–#455 em 'A Fazer' no GitHub Project 35; hibernação reversível desde 2026-11-27, PR #457 `ceaa212`):**
- [ ] Portão de decisões e credencial de leitura (issue #452; data no quadro: 2026-11-11; tasks §0 — 0.5 e 0.6 abertas)
- [ ] Acesso somente leitura e retrato congelado (issue #453; data no quadro: 2026-11-11; tasks §1 — 1.2 e 1.3 abertas)
- [ ] Auditoria de dados, relações e revisão humana (issue #454; data no quadro: 2026-11-11; tasks §2 — 2.1, 2.2, 2.6–2.9 abertas)
- [ ] Agrupamento textual, comunidades, comparação e validação (issue #455; data no quadro: 2026-11-17; tasks §3–§4 — 3.1, 4.1, 4.3–4.7 abertas)

**Riscos do CONCERNS.md — PROPOSTOS (sem decisão de prioridade):**
- [ ] (proposto) Limite de requisições por usuário e persistente, em vez de global/in-memory (`src/ui.py`)
- [ ] (proposto) Autenticação da UI por padrão e uso seguro de `--share` (`main.py`)
- [ ] (proposto) Sanitização que testa os padrões no texto já sem caracteres de controle, para que uma só chamada seja segura, sem rejeitar texto legítimo com palavras bloqueadas (`src/utils/sanitize.py`, `src/ui.py`)
- [ ] (proposto) Reduzir `except` amplos/silenciosos e dar guarda prévia a operações destrutivas (`DETACH DELETE` e `DROP DATABASE`, incluindo `scripts/utils/recreate_neo4j_db.py`)
- [ ] (proposto) Retirar artefatos gerados do versionamento e fixar dependências com lockfile
- [ ] (proposto) Cobrir com testes os scripts de escrita no grafo e o pipeline de enriquecimento; Neo4j na CI

### Out of Scope

- Mutações no grafo de origem, coleta externa e envio de textos a serviços externos no estudo normativo — proibidos pelo `proposal.md` de `study-normative-text-communities`
- Classificação supervisionada e regras de associação no marco mínimo da Frente B — fora do mínimo, dependente de D10 (alinhamento com a professora)
- Citar, distribuir ou submeter o rascunho atual do artigo/slides — em quarentena pré-auditoria (PR #457)
- Dívida SonarQube fora dos baldes P0 Segurança e *Clean as You Code* — adiada para depois de M4 e mantida fora do Project 35 (D6, PR #457)
- RBAC vivo para leitura do grafo (worktrees 17/117/119) — substituído por D3 (PR #457)

## Context

- **Estado do código:** mapeado em `.planning/codebase/`, carimbo `d547842`, 2026-11-27. Python 3.12, LangChain/LangGraph, Neo4j 2026.04 enterprise, Gradio; suíte pytest offline.
- **Auditoria acadêmica (PR #457):** os resultados salvos somam `n=81` (27 fora de escopo), 1 réplica na ablação, só 3 perguntas `norm_ref` in-scope; tabelas do artigo vazias contradizem conclusões H1–H3; topologia alegada não bate com `data/eval/graph_stats.json`. Grafo pós-restore: 338.350 nós / 531.659 relações; 66,9% dos `:Norma` são `not-`/`pag-`/`grad-`.
- **Frente B:** retrato `captura-2026-11-26f`, universo comparável `U_cmp = 74` (0,87%); trabalho preservado no branch local `archive/normative-study-paused-2026-11-27` (`HIBERNATION_INDEX.md`). A tag `archive-normative-study-2026-11-27` citada anteriormente não foi publicada no `origin` e não é referência remota de preservação. Medições de composição de `:Norma` e esparsidade são reaproveitadas no Modelo 1.
- **Governança D6 (PRs #457 e #459):** macro-changes por marco (M0, M1, …), WIP ≤ 2 macro-changes / ≤ 3 worktrees, PR obrigatória em `main` e portões Avell em `docs/ops/`. O `mira-review.yml` está **SUSPENSO** desde 2026-10-25 por falta de cota no OpenCode Go; enquanto durar a suspensão, `tests.yml` é o único gate obrigatório. A exigência do Mira volta quando os workflows forem reativados.
- **Dívida técnica:** ver `.planning/codebase/CONCERNS.md`.

## Constraints

- **Processo**: toda mudança entra por PR em `main`, conforme a governança D6; o `mira-review.yml` está suspenso desde 2026-10-25 por falta de cota no OpenCode Go (PR #459), sendo `tests.yml` o único gate obrigatório enquanto durar a suspensão. A exigência do Mira volta quando os workflows forem reativados.
- **WIP**: ≤ 2 macro-changes ativas e ≤ 3 worktrees de engenharia — governança D6
- **Dados**: leitura do grafo somente via fluxo D3 (retrato congelado, contêiner RO); sem mutação da instância principal — D3 e `proposal.md` da Frente B
- **Custo**: Estágio 1 do Modelo 1 a `$0` LLM — enquadramento aprovado
- **Especificação**: mudanças descritas como changes OpenSpec validadas com `--strict` e arquivadas após merge — D6 e prática dos PRs #456/#457
- **Cronograma**: datas da Frente B (11/11 e 17/11/2026) são alvos do plano, não compromisso de execução (`proposal.md`)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| D3: fluxo único de leitura Dump L0 → contêiner RO + fachada C2 → pacotes L1 GPG | Auditável e reproduzível; substitui RBAC vivo | — Pending (PR #457) |
| D6: governança por marcos, WIP e PR obrigatória | Eliminar dispersão de micro-changes | — Pending (PR #457) |
| Modelo 1: Estágio 1 sobre estrutura das normas (27/11/2026) | Unidade norma, não as 54 perguntas | Decidido pelo pesquisador; integração offline em `main` desde 28/11/2026, task 5.2 pendente (cadeia D3 e autorização) |
| Manter o título da proposta ao professor, "Diagnóstico e Mitigação de Ruído Estrutural em GraphRAG Jurídico: Um Estudo Controlado de Recuperação de Legislação" (27/11/2026) | O artigo tem RQ1 (Estágio 1) e RQ2 (Estágio 2 = MOD-02, estudo controlado de recuperação) | Decidido pelo pesquisador; MOD-02 especificado (Fase 2.1), execução real condicionada a autorização |
| Hibernação reversível da Frente B (2026-11-27) | Eliminar dispersão paralela | — Pending (PR #457) |
| D9: avaliador único na Frente B | Não há dois avaliadores; limitação declarada | ⚠️ Revisit |
| D11: universo de 8.764 normas numéricas; D13: excluir texto igual à ementa | Confirmados pelo pesquisador em 08/11/2026 | ✓ Good |

## Open Questions

<!-- Sem evidência suficiente no repositório; registrado sem decidir. -->

1. **RESPONDIDA — Frente B hibernada:** PR #457 (`ceaa212`), em `main`, declara a hibernação reversível desde 2026-11-27. Os itens #452–#455 do Project 35 estão em 'A Fazer'. As datas 2026-11-11 e 2026-11-17 permanecem como "alvo, não compromisso", sem reprogramação; não foram alteradas no quadro.
2. **D10 — alinhamento com a professora** sobre o recorte mínimo da Frente B segue em aberto; é condição para retomar a Frente B.
3. **RESPONDIDA para o Estágio 2 — escopo do Modelo 1 (27/11/2026):** o pesquisador manteve o título da proposta ao professor. O Estágio 1 (RQ1) trata da estrutura das normas (Fase 2); o Estágio 2 (RQ2) é o MOD-02, estudo controlado de recuperação e mitigação (Fase 2.1, change `stage2-controlled-retrieval-ablation`). Nenhum estágio além do Estágio 2 foi definido; não inventar estágios nem critérios posteriores.
4. **Marcos M1–M4:** a governança D6 cita M0…M4, mas o repositório não define o conteúdo nem as datas de M1–M4.
5. **RESOLVIDA — Ordem de merge de #456 e #457:** merges de 2026-11-27, #456 (`2e89a13`) antes de #457 (`ceaa212`); a hibernação da Frente B já está em `main`.
6. **Riscos do CONCERNS.md:** quais entram no balde "P0 Segurança" da D6 e em qual marco?
7. **RESPONDIDA (27/11/2026):** o estudo de ruído estrutural (#456) **NÃO é o Estágio 1**, pois mede ablação pareada de retrieval por tema, não a estrutura das normas.
8. **Credencial de leitura da Frente B × D3:** NORM-01 cita a credencial de leitura (D6 da Frente B), mas o RBAC vivo foi substituído por D3. A credencial permanece ou é absorvida pelo fluxo D3 (MOD-01)? *(levantada no roadmap, N1)*
9. **Refinamento dos critérios da Fase 3 — aberta:** as tasks §0–§4 agora estão em `main` pela PR #466 (`bcff67c`), eliminando a ausência documental anterior; o refinamento no plan-phase continua pendente, sem declarar tarefas empíricas concluídas. *(N2)*
10. **Como MOD-04 reaproveita as medições da Frente B:** referência, cópia ou reexecução a partir do branch local `archive/normative-study-paused-2026-11-27`? Continua em aberto. A tag `archive-normative-study-2026-11-27` não foi publicada no `origin` e não é referência remota de preservação. *(N3)*

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-11-28 — ajuste mínimo: integração offline das Phases 2 e 2.1 em `main`; execução pré-registrada pendente (5.2 e 3.1/3.2). Anterior: 2026-11-27 — título mantido; OQ 3 respondida para o Estágio 2 (MOD-02)*
