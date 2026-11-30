---
gsd_state_version: '1.0'
status: planning
progress:
  total_phases: 6
  completed_phases: 1
  total_plans: 1
  completed_plans: 0
  percent: 17
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-11-28)

**Core value:** Medições de recuperação reproduzíveis e auditáveis sobre o corpus normativo — nenhuma conclusão é publicada sem evidência reproduzível que a sustente.
**Current focus:** Phases 2 e 2.1 (Modelo 1, Estágios 1 e 2) com a integração offline em `main` desde 2026-11-28; a execução pré-registrada de ambas aguarda pacotes L1 do fluxo D3 e autorização explícita. Phase 1 concluída em `main`

## Current Position

Phase: 2 of 6 (Modelo 1 — Estágio 1 determinístico)
Plan: [02-01](phases/02-modelo-1-estagio-1/02-01-PLAN.md) em modo MVP, planejado e não executado; task 5.2 aguarda L1 D3 válido e autorização expressa.
Status: Integração offline (fixtures) das Phases 2 e 2.1 em `main`; execução pré-registrada pendente — abertas a task 5.2 do Estágio 1 e as tasks 3.1/3.2 do Estágio 2
Last activity: 2026-11-29 — #488 (`606bed2`) integrou o contêiner efêmero, a fachada C2 e o runbook D3 (servidor fictício, sem dados reais); #489 (`d897dc8`) integrou as análises do desvio do Estágio 1 (tasks 8.1–8.5, somente em fixtures). Nenhuma execução pré-registrada foi realizada.

Atividade anterior: 2026-11-28 — PRs #479 (`46205ee`), #481 (`c5f0d6f`), #480 (`683f94f`), #482 (`43fcbec`) e #483 (`7e882af`) mescladas em `main`: revisões da seção 8 do pré-registro e coorte suplementar B-11 (Estágio 2), integração offline do diagnóstico da RQ1 (Estágio 1), integração em fixtures do estudo controlado da RQ2 e perfil exploratório local da RQ1 com o porte do normalizador de direção. Próximo passo: aguardar a cadeia D3 e a autorização explícita para as execuções reais, sem novo prazo.

Atividade anterior: 2026-11-27 — título mantido pelo pesquisador; MOD-02 especificado como Estágio 2 (Fase 2.1, change `stage2-controlled-retrieval-ablation`, pré-registro de 2026-11-27).

Progress: [██░░░░░░░░] 17% (1 de 6 fases concluída; nenhum plano GSD executado). As Phases 2 e 2.1 têm a integração offline em `main`, mas não contam como concluídas enquanto 5.2 e 3.1/3.2 estiverem abertas.

## Performance Metrics

**Velocity:**
- Total plans completed: 0
- Average duration: - min
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| - | - | - | - |

**Recent Trend:**
- Last 5 plans: -
- Trend: -

*Updated after each plan completion*

## Accumulated Context

### Decisions

As decisões ficam na tabela Key Decisions de PROJECT.md. Decisões recentes que afetam o trabalho atual:

- [Roadmap]: Os 4 itens do Project 35 (NORM-01..04) estão agrupados numa única Phase 3, pois correspondem a uma única change OpenSpec e a granularidade é `standard`. Reversível via `/gsd-phase`.
- [Roadmap]: As Phases 4 e 5 (RISK-01..06) são **propostas**, sem decisão de prioridade; a numeração não implica ordem entre elas nem em relação aos marcos M1–M4.
- [Roadmap]: O Estágio 1 tem a Phase 2 e o Estágio 2 (MOD-02) tem a Phase 2.1, cujo decimal evita renumerar as Fases 3–5. Nenhum estágio além desses está especificado.
- [Pesquisador, 27/11/2026]: Unidade norma no `U_corpus` congelado, D11/D13; MOD-02 fora da Fase 2. D3 exclusivo, zero chamadas de LLM, duas execuções dos mesmos L1 com hashes idênticos; ARI/NMI respeitam D5 e medições de composição/esparsidade da Frente B são reaproveitadas.
- [OQ 7 respondida]: #456 NÃO é o Estágio 1; mede ablação pareada de retrieval por tema.
- [Pesquisador, 27/11/2026 — OQ 3 respondida para o Estágio 2]: o pesquisador mantém o título da proposta ao professor. RQ1 = Estágio 1; RQ2 = Estágio 2 = MOD-02 (estudo controlado de recuperação; protocolo da #456 arquivada; pré-registro de 2026-11-27). A execução real só ocorre com autorização futura explícita via D3. OQ 2, 4, 6, 8, 9 e 10 permanecem abertas.
- [Publicação]: #466 em `bcff67c7`, `tests.yml` verde em 4m6s (run `46049808525`). Arquivamento pós-merge das changes de consolidação e harness; não conclui sorteio, 2.7/2.8/2.9, julgamentos humanos ou D10. Não retoma Frente B.
- [`main`, 28/11/2026 — Estágio 1 / RQ1]: #481 (`c5f0d6f`) integrou o diagnóstico offline da change `stage1-normative-degradation`: fronteira L1 autenticada (GPG, fingerprint confiável, proveniência L0/C2), composição dos módulos existentes, nulo por permutação, bundle determinístico e reensaio byte a byte, tudo verificado com fixtures assinadas. Tasks 1.1–5.1 e 5.3 marcadas; **5.2 aberta**.
- [`main`, 28/11/2026 — Estágio 2 / RQ2]: #479 (`46205ee`) e #480 (`683f94f`) revisaram a seção 8 do pré-registro e registraram a coorte suplementar B-11 como desvio pré-dados; #482 (`43fcbec`) integrou o manifesto com o hash do pré-registro, o controle procedimental e o relatório, com as tasks 1.1–1.3 e 2.1–2.4 verificadas em fixtures. **3.1 e 3.2 abertas**; sem autorização, o escopo emitido é só `synthetic_offline_mechanism_only`.
- [Pesquisador, 28/11/2026 — ensaio exploratório da RQ1]: autorizado um ensaio local de conveniência, não confirmatório e independente de D3, sobre um backup fornecido pelo pesquisador; o desvio foi registrado antes dos resultados. #483 (`7e882af`) trouxe o perfil exploratório, a materialização local e o porte do normalizador de direção das relações para o fluxo compartilhado (tasks 6.1–6.3 e 7.1–7.3). O porte é um **desvio pós-exploratório**, aprovado depois de observado o resultado do ensaio, e afeta também o perfil D3. O ensaio não preenche a task 5.2 nem serve de evidência confirmatória. Registro: `openspec/changes/stage1-normative-degradation/ensaio-exploratorio-rq1.md` e `design.md` → "Desvio pós-exploratório aprovado em 28/11/2026".

### Pending Todos

None yet.

### Blockers/Concerns

- **Phase 3 hibernada:** Open Question 1 respondida pelo #457 (`ceaa212`): hibernação reversível desde 2026-11-27; #452–#455 conferidos em "A Fazer" no Project 35. D10 continua **EM ABERTO** (Open Question 2). As datas do quadro (2026-11-11 e 2026-11-17) são "alvos, não compromisso" e não foram alteradas. Trabalho preservado no branch local `archive/normative-study-paused-2026-11-27`; a tag citada anteriormente não está publicada no `origin`.
- **Phase 1 concluída:** #456, #457 e #459 em `main`; Open Question 5 resolvida pelos merges. Conforme `AGENTS.md` (D6, suspensão do Mira) e `docs/ops/README.md` §3, somente `tests.yml` é gate obrigatório durante a suspensão do Mira por falta de cota no OpenCode Go, vigente desde 2026-10-25.
- **Phase 2:** integração offline em `main` (#481, #483, #489). O pré-requisito 8.1–8.4 do desvio de 29/11 foi integrado em fixtures, junto com 8.5, sem ler o retrato D3 nem os bundles exploratórios. A task 5.2 (diagnóstico empírico e seu reensaio) segue **aberta**: depende de L1 D3 válido e de autorização expressa. OQ 7 respondida: #456 não é o Estágio 1.
- **Cadeia D3 não provisionada:** não há pacotes L1 assinados disponíveis; é a dependência comum da task 5.2 (Estágio 1) e das tasks 3.1/3.2 (Estágio 2). O #488 concluiu 3.1–3.6 com servidor fictício e documentou 4.1 com pendências; 3.7 não foi pedida. Na change `d3-provenance-chain-provisioning`, seguem abertas 0.2 (complementos de P2/P4/P10 e lacuna do recibo L0 em P3), 4.2 e as seções 5–6. O caminho de restauração do backup online não foi implementado.
- **Phase 2.1 (MOD-02):** integrada em fixtures (#482); as tasks 3.1 (piloto real) e 3.2 (rodada completa) seguem **abertas** e dependem de autorização futura explícita e dos pacotes L1 D3. P9 prevê insumos L1 adicionais a partir do mesmo L0 e `snapshot_id`; o formato desses insumos e o leitor real não foram entregues pela change D3. O nulo por permutação de H1.2 (1.000 permutações, seed 42) foi incorporado a `stage1-normative-degradation` por refinamento aprovado pelo pesquisador em 2026-11-27, antes de qualquer dado.
- **Phases 4 e 5:** quais riscos entram no balde "P0 Segurança" da D6, e em qual marco, não está decidido (Open Question 6). Conteúdo e datas de M1–M4 não estão definidos (Open Question 4).
- As lacunas levantadas pelo roadmap são as Open Questions 8–10 de PROJECT.md, também descritas em ROADMAP.md → Open Questions (credencial de leitura × D3; texto das tasks da change fora deste checkout; como MOD-04 traz as medições do archive).

## Deferred Items

Items acknowledged and deferred at milestone close, most recent first:

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-11-29
Stopped at: `main` em `d897dc8` após #488 e #489; próximo passo operacional: resolver as pendências do D3 e disponibilizar L1 válido. As execuções pré-registradas (task 5.2 e tasks 3.1/3.2) exigem autorização explícita; o Estágio 2 também exige os insumos adicionais e o leitor real, sem novo prazo ou prioridade
Resume file: None
