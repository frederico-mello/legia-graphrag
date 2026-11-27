# Roadmap: Legia GraphRAG

## Overview

Roadmap de um projeto brownfield que reflete **apenas compromissos já existentes**: a integração dos PRs abertos #456 e #457 (marco M0), o programa principal Modelo 1 (*Anatomia da Degradação Estrutural*, enquadramento aprovado), a change OpenSpec `study-normative-text-communities` (Frente B, cujo status oficial está em aberto) e, por último, os riscos do `.planning/codebase/CONCERNS.md` como fases **propostas**, sem decisão de prioridade.

Nenhum prazo, prioridade ou escopo foi inventado. Onde o repositório é silencioso, a lacuna está registrada em **Open Questions** (abaixo), com referência cruzada a `PROJECT.md` → Open Questions.

**Valor central:** medições de recuperação reproduzíveis e auditáveis sobre o corpus normativo — nenhuma conclusão é publicada sem evidência reproduzível que a sustente.

**Restrições herdadas (D6, PR #457):** macro-changes por marco; WIP ≤ 2 macro-changes e ≤ 3 worktrees; toda mudança entra por PR em `main` com `tests.yml` + `mira-review.yml`; changes OpenSpec validadas com `--strict` e arquivadas após o merge. Leitura do grafo somente pelo fluxo D3.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): trabalho planejado
- Decimal phases (2.1, 2.2): inserções urgentes (marcadas com INSERTED)

**Leitura da numeração:** as Fases 1 e 2 são os compromissos ativos; a Fase 3 está bloqueada aguardando decisão; as Fases 4 e 5 são **propostas**. A numeração é só posição de listagem: não afirma ordem de execução nem prioridade entre as Fases 4 e 5, nem entre elas e os marcos M1–M4 (Open Questions 4 e 6).

- [ ] **Phase 1: Governança e integração M0** - Integrar em `main` os PRs #456 e #457 (piloto estrutural offline, quarentena acadêmica, governança D6, D3 e hibernação da Frente B)
- [ ] **Phase 2: Modelo 1 — Estágio 1 determinístico** - Estágio 1 a `$0` LLM sobre a amostra limpa `n=54 in_scope`, lendo o grafo só pelo fluxo D3
- [ ] **Phase 3: Frente B — comunidades de texto normativo (bloqueada/aguardando decisão)** - Tasks abertas da change `study-normative-text-communities` (itens #452–#455 do Project 35); retomada depende da Open Question 1 e de D10
- [ ] **Phase 4: Endurecimento da UI de consulta (proposta)** - Limite de requisições por usuário, autenticação por padrão e sanitização de consulta (RISK-01..03)
- [ ] **Phase 5: Confiabilidade e reprodutibilidade da base de código (proposta)** - Guarda prévia de operações destrutivas (`DETACH DELETE`, `DROP DATABASE`), falhas visíveis, artefatos fora do versionamento, lockfile e testes/CI com Neo4j (RISK-04..06)

## Phase Details

### Phase 1: Governança e integração M0
**Goal**: A pesquisadora tem em `main` a pilha do piloto estrutural offline (PR #456) e a governança acadêmica e operacional do PR #457 (quarentena pré-auditoria, D6, D3 e hibernação reversível da Frente B), com as changes OpenSpec concluídas arquivadas. Esta fase reflete o marco M0; os dois PRs já estão abertos e a ordem de merge entre eles é a Open Question 5 (não decidida aqui).
**Depends on**: Nothing (first phase)
**Requirements**: GOV-01, GOV-02, GOV-03, GOV-04, GOV-05, GOV-06
**Success Criteria** (what must be TRUE):
  1. A pilha do piloto estrutural offline (estudo de ruído, importador, entrada materializada, reensaio) está em `main` e a suíte offline passa (GOV-01, PR #456)
  2. As 4 changes OpenSpec do piloto estão validadas com `--strict`, arquivadas, e `openspec/specs/retrieval-evaluation/spec.md` reflete as mudanças sincronizadas (GOV-02, PR #456)
  3. `docs/paper/paper.md`, `docs/presentation/slides.md`, `docs/paper/paper_metrics.md` e `data/eval/retrieval_only_validation.md` exibem o aviso de quarentena pré-auditoria com os defeitos auditados (GOV-03, PR #457)
  4. `AGENTS.md` traz a governança D6 (macro-changes por marco, WIP ≤ 2 / ≤ 3, PR obrigatória com `tests.yml` + `mira-review.yml`, 3 baldes SonarQube) e `docs/ops/README.md` documenta D3 e a hibernação reversível da Frente B com as referências do arquivo local (GOV-04, GOV-05, PR #457)
  5. `openspec/changes/archive/` segue o padrão de nome com data, por exemplo `2026-06-29-fix-path-injection-ingest-news` (GOV-06, PR #457)
**Plans**: TBD

*Fonte: PRs #456 e #457; `PROJECT.md` → Active → Marco M0.*

### Phase 2: Modelo 1 — Estágio 1 determinístico
**Goal**: A pesquisadora executa o Estágio 1 do Modelo 1 (*Anatomia da Degradação Estrutural*) de forma determinística, a `$0` LLM, sobre a amostra limpa `n=54 in_scope`, lendo o grafo exclusivamente pelo fluxo D3 e reaproveitando as medições já apuradas de composição de `:Norma` e esparsidade normativa. **Somente o Estágio 1 está especificado**: estágios seguintes, entregáveis e critérios de "pronto" não existem no repositório (Open Question 3) e por isso não há fase para eles.
**Depends on**: Phase 1 (o enquadramento aprovado e o fluxo D3 estão em `docs/paper/paper.md` e `docs/ops/README.md`, entregues pelo PR #457, ainda não em `main`)
**Requirements**: MOD-01, MOD-02, MOD-03, MOD-04
**Success Criteria** (what must be TRUE):
  1. A leitura do grafo para o estudo passa apenas pelo fluxo D3 (dump L0 → contêiner efêmero somente leitura com fachada C2 → pacotes L1 assinados com GPG) e a instância principal do Neo4j não é mutada (MOD-01)
  2. A avaliação roda somente sobre as 54 perguntas `in_scope`; as 27 perguntas fora de escopo não aparecem nos resultados (MOD-02)
  3. O Estágio 1 roda a partir dos pacotes L1 sem nenhuma chamada a LLM (`$0`) e duas execuções sobre os mesmos pacotes produzem o mesmo resultado (MOD-03)
  4. As medições de composição de `:Norma` e de esparsidade normativa da Frente B aparecem como evidência estrutural do Modelo 1, reaproveitadas (já apuradas) e não remedidas (MOD-04)
**Plans**: TBD

*Fonte: PR #457 (`docs/paper/paper.md`, `docs/ops/README.md` §1 e §2). A relação com o estudo de ruído estrutural do PR #456 ("é o Estágio 1?") é a Open Question 7 e não é decidida aqui.*

### Phase 3: Frente B — comunidades de texto normativo (bloqueada/aguardando decisão)
**Goal**: Concluir as tasks abertas da change OpenSpec `study-normative-text-communities` (marco mínimo da Frente B): portão de decisões, acesso somente leitura com retrato congelado, auditoria de dados e agrupamento textual com comunidades, comparação e validação. **Status: bloqueada/aguardando decisão (Open Question 1, D10).** O quadro (Project 35) mostra os 4 itens "Em Andamento", enquanto o PR #457 declara a Frente B em hibernação reversível desde 2026-11-27; esta fase representa os dois fatos sem decidir entre eles. D10 (alinhamento com a professora) permanece aberto.
**Depends on**: Decisão pendente (Open Question 1 e D10, não decididas aqui); Phase 1 (a hibernação está documentada em `docs/ops/README.md` pelo PR #457)
**Requirements**: NORM-01, NORM-02, NORM-03, NORM-04
**Success Criteria** (what must be TRUE):
  1. As tasks §0 0.5 e 0.6 estão concluídas e a v2 congelada das regras está emitida; D10 continua registrado como aberto, não decidido (NORM-01, issue #452)
  2. O estudo acessa o grafo somente em leitura, sobre um retrato congelado, sem mutar o grafo de origem (NORM-02, issue #453; tasks §1 1.2 e 1.3)
  3. A auditoria de dados, relações e revisão humana está concluída (tasks §2 2.1, 2.2 e 2.6–2.9) e o avaliador único (D9) está declarado como limitação (NORM-03, issue #454)
  4. O agrupamento textual (TF-IDF + k-means), as comunidades (Louvain/NetworkX, não GDS), a comparação (ARI, NMI, tabela de contingência) e a validação estão produzidos (tasks 3.1, 4.1 e 4.3–4.7) (NORM-04, issue #455)
**Plans**: TBD

Itens do quadro (GitHub Project 35). As datas são as do quadro e, segundo o `proposal.md`, "alvos do plano de estudo, não compromisso de execução"; todas já passaram em 2026-11-27 (Open Question 1):

| Item | Issue | Requisito | Tasks abertas | Data no quadro (alvo, não compromisso) |
|------|-------|-----------|---------------|----------------------------------------|
| Portão de decisões e credencial de leitura | #452 | NORM-01 | §0: 0.5, 0.6 | 2026-11-11 |
| Acesso somente leitura e retrato congelado | #453 | NORM-02 | §1: 1.2, 1.3 | 2026-11-11 |
| Auditoria de dados, relações e revisão humana | #454 | NORM-03 | §2: 2.1, 2.2, 2.6–2.9 | 2026-11-11 |
| Agrupamento textual, comunidades, comparação e validação | #455 | NORM-04 | §3–§4: 3.1, 4.1, 4.3–4.7 | 2026-11-17 |

*Fonte: change `study-normative-text-communities` (repositório `frederico-mello/study-normative-text-communities`; trabalho preservado no branch local `archive/normative-study-paused-2026-11-27` e na tag `archive-normative-study-2026-11-27`). Fora do marco mínimo e não mapeados: classificação supervisionada, regras de associação e análise de pares (v2, dependem de D10).*

### Phase 4: Endurecimento da UI de consulta (proposta)
**Goal**: **(proposta — sem decisão de prioridade; origem: `.planning/codebase/CONCERNS.md`).** Usuários da UI Gradio têm limite de requisições por usuário que sobrevive a reinícios, a UI exige login por padrão e a sanitização de consulta testa os padrões no texto já sem caracteres de controle (o que torna segura uma única chamada), sem rejeitar texto legítimo. Se este grupo entra no balde "P0 Segurança" da D6, e em qual marco, é a Open Question 6.
**Depends on**: Nothing (nenhuma dependência técnica declarada; estar após as fases comprometidas não implica prioridade)
**Requirements**: RISK-01, RISK-02, RISK-03
**Success Criteria** (what must be TRUE):
  1. Dois usuários consultando a UI ao mesmo tempo têm limites de requisição independentes: um usuário esgotar a cota não bloqueia o outro (RISK-01)
  2. Reiniciar o processo da UI não zera o limite já consumido (RISK-01)
  3. Iniciar a UI sem credenciais configuradas, ou com `--share`, não deixa a UI acessível sem login (RISK-02)
  4. `sanitize_query` testa os padrões no texto já sem caracteres de controle, e por isso uma única chamada por consulta rejeita `DE\x00LETE`. A chamada duplicada em `src/ui.py` só é removida depois dessa mudança, e os testes de `tests/test_ui.py:683-695` continuam passando. Texto legítimo com palavras bloqueadas ("remove", em qualquer caixa) não é rejeitado, e a detecção cobre variantes em português e a caixa dos padrões de tag `<system>`/`[system]` (RISK-03)
**Plans**: TBD
**UI hint**: yes

*Fonte: `.planning/codebase/CONCERNS.md` (Known Bugs, Security Considerations, Tech Debt); `src/ui.py`, `main.py`, `src/utils/sanitize.py`.*

### Phase 5: Confiabilidade e reprodutibilidade da base de código (proposta)
**Goal**: **(proposta — sem decisão de prioridade; origem: `.planning/codebase/CONCERNS.md`).** Operações destrutivas no grafo têm guarda prévia, falhas deixam de ser engolidas silenciosamente, artefatos gerados saem do versionamento, as dependências ficam fixadas por lockfile e os scripts de escrita e o enriquecimento passam a ter testes, com Neo4j disponível na CI. Serve ao valor central (medições reproduzíveis), mas não há decisão sobre prioridade ou marco (Open Question 6).
**Depends on**: Nothing (nenhuma dependência técnica declarada; estar após as fases comprometidas não implica prioridade)
**Requirements**: RISK-04, RISK-05, RISK-06
**Success Criteria** (what must be TRUE):
  1. Toda operação destrutiva (`DETACH DELETE` ou `DROP DATABASE`) tem confirmação ou guarda **antes** de executar, e não apenas contagem de relações depois do fato, inclusive `scripts/utils/recreate_neo4j_db.py` (`DROP DATABASE`), `scripts/rerun_articles.py` (`DETACH DELETE` de `Artigo`) e `scripts/utils/clear_neo4j.py` (RISK-04)
  2. Quando um `except` amplo captura uma falha (por exemplo na análise de grafo), a falha é registrada em vez de engolida em silêncio (RISK-04)
  3. `data/eval/results/`, `graphify-out/` e `.task_orchestrator/*.db*` não estão mais versionados no git (RISK-05)
  4. Uma instalação limpa usa dependências fixadas por lockfile, não os intervalos abertos de `requirements.txt` (RISK-05)
  5. Os scripts de escrita no grafo e o pipeline de enriquecimento têm testes, e a CI roda testes de integração contra um serviço Neo4j (RISK-06)
**Plans**: TBD

*Fonte: `.planning/codebase/CONCERNS.md` (Tech Debt, Security Considerations, Dependencies at Risk, Test Coverage Gaps); `src/graph_ops_safety.py`, `requirements.txt`, `.github/workflows/tests.yml`.*

## Coverage

Cada requisito v1 está mapeado a exatamente uma fase.

| Fase | Requisitos | Quantidade |
|------|------------|------------|
| Phase 1 | GOV-01, GOV-02, GOV-03, GOV-04, GOV-05, GOV-06 | 6 |
| Phase 2 | MOD-01, MOD-02, MOD-03, MOD-04 | 4 |
| Phase 3 | NORM-01, NORM-02, NORM-03, NORM-04 | 4 |
| Phase 4 | RISK-01, RISK-02, RISK-03 | 3 |
| Phase 5 | RISK-04, RISK-05, RISK-06 | 3 |

**Total: 20/20 requisitos mapeados; 0 órfãos; 0 duplicados.**

## Open Questions

Lacunas que o repositório não resolve. Foram registradas, não decididas. Referência: `PROJECT.md` → Open Questions (itens 1–10).

| Ref. | Questão | Fase afetada | Como o roadmap trata |
|------|---------|--------------|----------------------|
| OQ 1 | Frente B ativa (quadro: 4 itens "Em Andamento") ou hibernada (PR #457, desde 2026-11-27)? As datas passadas devem ser revistas? | Phase 3 | Fase mantida e marcada "bloqueada/aguardando decisão"; datas citadas só como "alvo, não compromisso" |
| OQ 2 | D10 (alinhamento com a professora sobre o recorte mínimo) segue aberto; é condição para retomar a Frente B | Phase 3 | Registrado em NORM-01 e na fase; não decidido |
| OQ 3 | Estágios, entregáveis e critério de "pronto" do Modelo 1 além do Estágio 1 não estão especificados | Phase 2 | Só o Estágio 1 tem fase; nenhum estágio posterior foi inventado |
| OQ 4 | Conteúdo e datas dos marcos M1–M4 não estão definidos | Todas | Só M0 foi associado a uma fase (Phase 1); as demais fases não são atribuídas a marco |
| OQ 5 | Ordem de merge de #456 e #457 e se a hibernação da Frente B depende do merge do #457 | Phase 1, Phase 3 | Ambos os PRs ficam na Phase 1 sem ordem interna; a dependência da Phase 3 em relação à hibernação está só descrita |
| OQ 6 | Quais riscos do CONCERNS.md entram no balde "P0 Segurança" da D6 e em qual marco | Phase 4, Phase 5 | Fases rotuladas "(proposta)", sem ordem; o agrupamento é só temático |
| OQ 7 | O estudo de ruído estrutural do PR #456 é o Estágio 1 do Modelo 1? | Phase 1, Phase 2 | Fases separadas; relação não afirmada |

**Lacunas levantadas por este roadmap** (já incluídas em `PROJECT.md` → Open Questions como itens 8–10):

- **OQ 8:** NORM-01 cita "credencial de leitura", e o PR #457 declara o RBAC vivo para leitura do grafo substituído por D3 (`PROJECT.md` → Out of Scope). Não está claro se a credencial do §0 continua existindo ou se é absorvida pelo fluxo D3 (MOD-01). Não decidido.
- **OQ 9:** O texto das tasks §0–§4 (0.5, 0.6, 1.2, 1.3, 2.x, 3.1, 4.x) está na change do repositório `frederico-mello/study-normative-text-communities` e no archive local, não neste checkout. Os critérios da Phase 3 foram derivados apenas do texto dos requisitos NORM-01..04; podem precisar de refinamento ao planejar.
- **OQ 10:** MOD-04 reaproveita medições que, segundo `PROJECT.md`, estão preservadas no branch local `archive/normative-study-paused-2026-11-27` e na tag `archive-normative-study-2026-11-27`. O repositório não define como entram no Modelo 1 (referência, cópia ou reexecução). Não decidido.

**Decisão estrutural deste roadmap (reversível):** os 4 itens do Project 35 (NORM-01..04) foram agrupados numa única Phase 3, porque correspondem a uma única change OpenSpec (uma macro-change na D6) e a granularidade é `standard`. Se for preferível uma fase por item (#452–#455), a divisão pode ser feita depois com `/gsd-phase`.

## Progress

**Execution Order:**
Fase 1 → Fase 2 são as fases ativas. A Fase 3 aguarda decisão. As Fases 4 e 5 são propostas, sem ordem entre si.

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Governança e integração M0 | 0/0 | PRs abertos (#456, #457) | - |
| 2. Modelo 1 — Estágio 1 determinístico | 0/0 | Não iniciada | - |
| 3. Frente B — comunidades de texto normativo | 0/0 | bloqueada/aguardando decisão (Open Question 1, D10) | - |
| 4. Endurecimento da UI de consulta (proposta) | 0/0 | Não iniciada (proposta) | - |
| 5. Confiabilidade e reprodutibilidade da base de código (proposta) | 0/0 | Não iniciada (proposta) | - |

---
*Roadmap criado: 2026-11-27*
