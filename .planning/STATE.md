---
gsd_state_version: '1.0'
status: planning
progress:
  total_phases: 6
  completed_phases: 1
  total_plans: 0
  completed_plans: 0
  percent: 17
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-11-27)

**Core value:** Medições de recuperação reproduzíveis e auditáveis sobre o corpus normativo — nenhuma conclusão é publicada sem evidência reproduzível que a sustente.
**Current focus:** Planejar a Phase 2 — Modelo 1: Estágio 1 determinístico; Phase 1 concluída em `main`

## Current Position

Phase: 2 of 6 (Modelo 1 — Estágio 1 determinístico)
Plan: Not started
Status: Ready to plan
Last activity: 2026-11-27 — título mantido pela pesquisadora; MOD-02 especificado como Estágio 2 (Fase 2.1, change `stage2-controlled-retrieval-ablation`, pré-registro de 2026-11-27). Próximo passo: planejar Fase 2, sem novo prazo.

Progress: [██░░░░░░░░] 17% (1 de 6 fases; nenhum plano GSD executado)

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
- [Pesquisadora, 27/11/2026]: Unidade norma no `U_corpus` congelado, D11/D13; MOD-02 fora da Fase 2. D3 exclusivo, zero chamadas de LLM, duas execuções dos mesmos L1 com hashes idênticos; ARI/NMI respeitam D5 e medições de composição/esparsidade da Frente B são reaproveitadas.
- [OQ 7 respondida]: #456 NÃO é o Estágio 1; mede ablação pareada de retrieval por tema.
- [Pesquisadora, 27/11/2026 — OQ 3 respondida para o Estágio 2]: a pesquisadora mantém o título da proposta ao professor. RQ1 = Estágio 1; RQ2 = Estágio 2 = MOD-02 (estudo controlado de recuperação; protocolo da #456 arquivada; pré-registro de 2026-11-27). A execução real só ocorre com autorização futura explícita via D3. OQ 2, 4, 6, 8, 9 e 10 permanecem abertas.
- [Publicação]: #466 em `bcff67c7`, `tests.yml` verde em 4m6s (run `46049808525`). Arquivamento pós-merge das changes de consolidação e harness; não conclui sorteio, 2.7/2.8/2.9, julgamentos humanos ou D10. Não retoma Frente B.

### Pending Todos

None yet.

### Blockers/Concerns

- **Phase 3 hibernada:** Open Question 1 respondida pelo #457 (`ceaa212`): hibernação reversível desde 2026-11-27; #452–#455 conferidos em "A Fazer" no Project 35. D10 continua **EM ABERTO** (Open Question 2). As datas do quadro (2026-11-11 e 2026-11-17) são "alvos, não compromisso" e não foram alteradas. Trabalho preservado no branch local `archive/normative-study-paused-2026-11-27`; a tag citada anteriormente não está publicada no `origin`.
- **Phase 1 concluída:** #456, #457 e #459 em `main`; Open Question 5 resolvida pelos merges. Conforme `AGENTS.md` (D6, suspensão do Mira) e `docs/ops/README.md` §3, somente `tests.yml` é gate obrigatório durante a suspensão do Mira por falta de cota no OpenCode Go, vigente desde 2026-10-25.
- **Phase 2:** pronta para planejar sobre estrutura das normas. OQ 7 respondida: #456 não é o Estágio 1.
- **Phase 2.1 (MOD-02):** especificada; a execução real depende de autorização futura explícita e dos pacotes L1 D3. O nulo por permutação de H1.2 (1.000 permutações, seed 42) foi incorporado a `stage1-normative-degradation` por refinamento aprovado pela pesquisadora em 2026-11-27, antes de qualquer dado.
- **Phases 4 e 5:** quais riscos entram no balde "P0 Segurança" da D6, e em qual marco, não está decidido (Open Question 6). Conteúdo e datas de M1–M4 não estão definidos (Open Question 4).
- As lacunas levantadas pelo roadmap são as Open Questions 8–10 de PROJECT.md, também descritas em ROADMAP.md → Open Questions (credencial de leitura × D3; texto das tasks da change fora deste checkout; como MOD-04 traz as medições do archive).

## Deferred Items

Items acknowledged and deferred at milestone close, most recent first:

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-11-27
Stopped at: decisão de 27/11/2026 capturada; próximo passo: planejar a Phase 2 sobre estrutura das normas, sem novo prazo ou prioridade
Resume file: None
