# Roadmap: Legia GraphRAG

## Overview

Roadmap de um projeto brownfield que reflete **apenas compromissos já existentes**: o marco M0 concluído em `main` pelos PRs #456, #457 e #459, o programa principal Modelo 1 (*Anatomia da Degradação Estrutural*, enquadramento aprovado), a change OpenSpec `study-normative-text-communities` (Frente B, em hibernação reversível) e, por último, os riscos do `.planning/codebase/CONCERNS.md` como fases **propostas**, sem decisão de prioridade.

Nenhum prazo, prioridade ou escopo foi inventado. Onde o repositório é silencioso, a lacuna está registrada em **Open Questions** (abaixo), com referência cruzada a `PROJECT.md` → Open Questions.

**Valor central:** medições de recuperação reproduzíveis e auditáveis sobre o corpus normativo — nenhuma conclusão é publicada sem evidência reproduzível que a sustente.

**Restrições herdadas (D6, PRs #457 e #459):** macro-changes por marco; WIP ≤ 2 macro-changes e ≤ 3 worktrees; toda mudança entra por PR em `main`; changes OpenSpec validadas com `--strict` e arquivadas após o merge. O `mira-review.yml` está **SUSPENSO desde 2026-10-25 por falta de cota no OpenCode Go**; enquanto durar a suspensão, o gate obrigatório é somente `tests.yml`. A exigência do Mira retorna com a reposição de cota e a reativação dos workflows. Referências: `AGENTS.md` → D6, subitem da suspensão temporária do Mira; `docs/ops/README.md` → seção 3. Leitura do grafo somente pelo fluxo D3.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): trabalho planejado
- Decimal phases (2.1, 2.2): inserções entre fases existentes (urgentes marcadas com INSERTED). A Phase 2.1 não é urgente; o decimal evita renumerar as Fases 3–5, já citadas no Project 35 e nas issues #463/#464

**Leitura da numeração:** a Fase 1 está concluída; as Fases 2 e 2.1 têm a integração offline em `main` desde 2026-11-28 e aguardam a execução pré-registrada (pacotes L1 do fluxo D3 e autorização explícita); a Fase 3 está hibernada, com D10 em aberto; as Fases 4 e 5 são **propostas**. A numeração é só posição de listagem: não afirma ordem de execução nem prioridade entre as Fases 4 e 5, nem entre elas e os marcos M1–M4 (Open Questions 4 e 6).

- [x] **Phase 1: Governança e integração M0** - Concluída em 2026-11-27: #456 (`2e89a13`), #457 (`ceaa212`) e #459 (`503c5b2`) integrados em `main`
- [ ] **Phase 2: Modelo 1 — Estágio 1 determinístico** - Estrutura das normas do `U_corpus` congelado, zero chamada de LLM, leitura só por D3; não as 54 perguntas. Integração offline em `main` (#481 `c5f0d6f`, #483 `7e882af`, #489 `d897dc8`); task 5.2 (execução empírica) aberta
- [ ] **Phase 2.1: Modelo 1 — Estágio 2: estudo controlado de recuperação (MOD-02)** - Ablação pareada A/B da via indireta `DISCUTE_SOBRE` (RQ2), pré-registrada; execução real só com autorização futura explícita via D3. Integração em fixtures em `main` (#482 `43fcbec`); tasks 3.1 e 3.2 abertas
- [ ] **Phase 3: Frente B — comunidades de texto normativo (hibernada)** - Tasks abertas da change `study-normative-text-communities` (itens #452–#455 do Project 35); Open Question 1 respondida pelo #457; D10 continua em aberto
- [ ] **Phase 4: Endurecimento da UI de consulta (proposta)** - Limite de requisições por usuário, autenticação por padrão e sanitização de consulta (RISK-01..03)
- [ ] **Phase 5: Confiabilidade e reprodutibilidade da base de código (proposta)** - Guarda prévia de operações destrutivas (`DETACH DELETE`, `DROP DATABASE`), falhas visíveis, artefatos fora do versionamento, lockfile e testes/CI com Neo4j (RISK-04..06)

## Phase Details

### Phase 1: Governança e integração M0
**Goal**: O pesquisador tem em `main` a pilha do piloto estrutural offline (PR #456) e a governança acadêmica e operacional do PR #457 (quarentena pré-auditoria, D6, D3 e hibernação reversível da Frente B), com as changes OpenSpec concluídas arquivadas.
**Status**: Concluída em 2026-11-27 (GOV-01..GOV-06). Evidência: #456 (`2e89a13`), #457 (`ceaa212`) e #459 (`503c5b2`, suspensão do Mira).
**Depends on**: Nothing (first phase)
**Requirements**: GOV-01, GOV-02, GOV-03, GOV-04, GOV-05, GOV-06
**Success Criteria** (what must be TRUE):
  1. A pilha do piloto estrutural offline (estudo de ruído, importador, entrada materializada, reensaio) está em `main` e a suíte offline passa (GOV-01, PR #456)
  2. As 4 changes OpenSpec do piloto estão validadas com `--strict`, arquivadas, e `openspec/specs/retrieval-evaluation/spec.md` reflete as mudanças sincronizadas (GOV-02, PR #456)
  3. `docs/paper/paper.md`, `docs/presentation/slides.md`, `docs/paper/paper_metrics.md` e `data/eval/retrieval_only_validation.md` exibem o aviso de quarentena pré-auditoria com os defeitos auditados (GOV-03, PR #457)
  4. `AGENTS.md` traz a governança D6 (macro-changes por marco, WIP ≤ 2 / ≤ 3, PR obrigatória, 3 baldes SonarQube) e a suspensão temporária do Mira: somente `tests.yml` é gate obrigatório enquanto durar a suspensão; `docs/ops/README.md` documenta D3, a hibernação reversível da Frente B com as referências do arquivo local e a suspensão na seção 3 (GOV-04, GOV-05, PRs #457 e #459)
  5. `openspec/changes/archive/` segue o padrão de nome com data, por exemplo `2026-06-29-fix-path-injection-ingest-news` (GOV-06, PR #457)
**Plans**: TBD

*Fonte: PRs #456 (`2e89a13`), #457 (`ceaa212`) e #459 (`503c5b2`), mergeados em 2026-11-27; `PROJECT.md` → Active → Marco M0.*

### Phase 2: Modelo 1 — Estágio 1 determinístico
**Goal:** As a researcher, I want to deliver a reproducible diagnosis with traceable examples, so that the professor can assess what the data support about the scarcity of amendment and repeal links and the correspondence between those links and text similarity.
**Mode:** mvp
**Escopo técnico preservado:** Analisar a estrutura das normas, não as 54 perguntas, sobre o `U_corpus` congelado: base de 8.764 normas de identificador numérico, excluídos `not-`/`pag-`/`grad-` e documentos com texto igual à ementa, conforme D11/D13 de `openspec/changes/study-normative-text-communities/regras.md`. Os 8.764 são o universo numérico antes da exclusão por texto; reportar denominadores e exclusões, sem apresentar esse total como corpus utilizável final. Decisão do pesquisador em 27/11/2026. O Estágio 2 (RQ2, MOD-02) está especificado na Phase 2.1; nenhum estágio além deste foi definido (OQ 3).
**Status**: Integração offline em `main` desde 2026-11-28; **não concluída**. #481 (`c5f0d6f`) entregou as tasks 1.1–5.1 e 5.3 da change `stage1-normative-degradation`, verificadas com fixtures assinadas: fronteira L1 autenticada, composição dos módulos existentes, nulo por permutação de H1.2, bundle determinístico e reensaio byte a byte. #483 (`7e882af`) acrescentou o perfil exploratório local da RQ1 (tasks 6.1–6.3) e o porte do normalizador de direção das relações (tasks 7.1–7.3). A task **5.2** (diagnóstico empírico e reensaio sobre L1 D3 válido e autorizado) segue aberta; a cadeia D3 ainda não está provisionada.
**Depends on**: Phase 1 (concluída; o enquadramento aprovado e o fluxo D3 estão em `docs/paper/paper.md` e `docs/ops/README.md`, entregues em `main` pelo PR #457)
**Requirements**: MOD-01, MOD-03, MOD-04. MOD-02 (Estágio 2) está na Phase 2.1.
**Success Criteria** (what must be TRUE):
  1. A leitura do grafo para o estudo passa apenas pelo fluxo D3 (dump L0 → contêiner efêmero somente leitura com fachada C2 → pacotes L1 assinados com GPG) e a instância principal do Neo4j não é mutada (MOD-01)
  2. O universo congelado registra normas como unidade, IDs numéricos, exclusões D11/D13 e denominadores verificáveis; perguntas não compõem a unidade de análise.
  3. Zero chamada de LLM (`$0`); duas execuções sobre os mesmos pacotes L1 produzem hashes de resultados idênticos (MOD-03).
  4. As medições de composição de `:Norma` e de esparsidade normativa da Frente B aparecem como evidência estrutural do Modelo 1, reaproveitadas (já apuradas) e não remedidas (MOD-04)
  5. ARI/NMI respeitam D5: estado inconclusivo se `|U_cmp| < 30` ou houver menos de 10 arestas elegíveis, com motivo registrado; partições degeneradas não são evidência de concordância.
**Plans:** 1 plan
- [ ] [02-01-PLAN.md](phases/02-modelo-1-estagio-1/02-01-PLAN.md) — diagnóstico e reensaio da task 5.2 sobre um único retrato D3 autorizado

*Fonte: decisão do pesquisador em 27/11/2026; PR #457 e regras D5/D11/D13. OQ 7 respondida: #456 NÃO é o Estágio 1, pois mede ablação pareada de retrieval por tema. Rastreamento: #462.*

*Atualização de 2026-11-28: PRs #481 e #483; `openspec/changes/stage1-normative-degradation/tasks.md`. Houve um ensaio exploratório local, de conveniência e não confirmatório, independente de D3, autorizado pelo pesquisador em 28/11/2026 com o desvio registrado antes dos resultados; ele não preenche a task 5.2. O porte do normalizador de direção é um desvio pós-exploratório aprovado pelo pesquisador e afeta também o perfil D3. Registro: `openspec/changes/stage1-normative-degradation/ensaio-exploratorio-rq1.md` e `design.md` → "Desvio pós-exploratório aprovado em 28/11/2026". Este roadmap não reproduz resultados do corpus.*

*Atualização de 2026-11-29: #489 (`d897dc8`) integrou as tasks 8.1–8.5 do desvio da RQ1 somente em fixtures, sem ler o retrato D3 nem os bundles exploratórios. As tasks 8.1–8.4 são pré-requisito da 5.2 e já estão mescladas; a 5.2 segue aberta.*

### Phase 2.1: Modelo 1 — Estágio 2: estudo controlado de recuperação (MOD-02)
**Goal**: Responder à RQ2 do artigo "Diagnóstico e Mitigação de Ruído Estrutural em GraphRAG Jurídico: Um Estudo Controlado de Recuperação de Legislação" (título mantido por decisão do pesquisador em 27/11/2026). O estudo estima, no retrato congelado e apenas para este sistema, a média por pergunta de B−A em precisão e recall das normas anotadas quando se desliga só a via indireta `DISCUTE_SOBRE` no ramo `Tema`. A spec está em `openspec/changes/stage2-controlled-retrieval-ablation/`, com pré-registro de 2026-11-27, e o protocolo é o da #456 arquivada (D1–D5).
**Status**: Integração em fixtures em `main` desde 2026-11-28; **não concluída**. #479 (`46205ee`) e #480 (`683f94f`) revisaram a seção 8 do pré-registro e registraram a coorte suplementar B-11 como desvio pré-dados. #482 (`43fcbec`) entregou as tasks 1.1–1.3 e 2.1–2.4 da change `stage2-controlled-retrieval-ablation`: manifesto com o SHA-256 do pré-registro, controle procedimental, relatório descritivo e o regime da coorte B-11, verificados em fixtures. As tasks **3.1** (piloto real) e **3.2** (rodada completa) seguem abertas; sem autorização, o relatório emite apenas o escopo `synthetic_offline_mechanism_only`.
**Depends on**: Phase 1 (harness `src/evaluation/structural_study` em `main` pela #456). Fica posicionada depois da Fase 2 (RQ1 → RQ2); nenhuma outra dependência técnica foi declarada. A execução real depende de autorização futura explícita e dos pacotes L1 do fluxo D3. Os insumos L1 adicionais do Estágio 2 devem derivar do mesmo L0 e `snapshot_id`; seu formato e o leitor real do harness não foram entregues pela change D3 (P9). Sem datas.
**Requirements**: MOD-02
**Success Criteria** (what must be TRUE):
  1. O harness `src/evaluation/structural_study` é reusado sem reimplementação; `src/retrieval/` e o grafo não mudam (MOD-02)
  2. O manifesto fixa A/B, α=0,6/β=0,4, k=5, ordenação comum antes do `LIMIT 50`, o gabarito com SHA-256 `30fb9357…`, as 54 legislativas `in_scope`, os IDs do piloto (até 6 temáticas na ordem do CSV) e o SHA-256 do pré-registro
  3. Nas perguntas não expostas, B−A = 0 exatamente em precisão e recall (controle procedimental); qualquer violação é erro de protocolo
  4. O relatório é descritivo e pareado por pergunta, com contagens de melhora/empate/piora separadas por grupo exposto e não exposto e sem teste de significância; os desvios ficam registrados com data, motivo e responsável
  5. Sem autorização explícita e gate somente leitura via D3, o resultado é rotulado apenas como demonstração de mecanismo em fixture, sem inferência sobre a UNESP
**Plans**: TBD

*Fonte: decisão do pesquisador em 27/11/2026; change `stage2-controlled-retrieval-ablation` (proposal, design E1–E6, `preregistration.md`); protocolo arquivado `openspec/changes/archive/2026-11-27-study-structural-noise-legal-retrieval/`. O nulo por permutação de H1.2 é critério de decisão e foi incorporado a `stage1-normative-degradation` (refinamento aprovado em 2026-11-27).*

*Atualização de 2026-11-28: PRs #479, #480 e #482; `openspec/changes/stage2-controlled-retrieval-ablation/tasks.md` e `preregistration.md` (seções 7 e 8). Rastreamento: #491 (Project 35).*

### Phase 3: Frente B — comunidades de texto normativo (hibernada)
**Goal**: Concluir as tasks abertas da change OpenSpec `study-normative-text-communities` (marco mínimo da Frente B): portão de decisões, acesso somente leitura com retrato congelado, auditoria de dados e agrupamento textual com comunidades, comparação e validação. **Status: hibernada desde 2026-11-27, reversível, conforme #457 (`ceaa212`). Open Question 1 RESPONDIDA.** Os 4 itens do Project 35 (#452–#455) estão em "A Fazer", conferidos em 2026-11-27, sem alteração de datas. D10 (alinhamento com a professora) continua **EM ABERTO**.
**Depends on**: Decisão de retomada e D10 (em aberto); Phase 1 concluída (a hibernação está documentada em `docs/ops/README.md` pelo PR #457)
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

*Fonte: change `study-normative-text-communities` (repositório `frederico-mello/study-normative-text-communities`; trabalho preservado no branch local `archive/normative-study-paused-2026-11-27`, cuja existência foi confirmada). Correção da referência anterior: a tag `archive-normative-study-2026-11-27` não está publicada no `origin`, conforme consulta remota em 2026-11-27; não é referência remota de preservação. Fora do marco mínimo e não mapeados: classificação supervisionada, regras de associação e análise de pares (v2, dependem de D10).*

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

*Fonte: `.planning/codebase/CONCERNS.md` (Known Bugs, Security Considerations, Tech Debt); `src/ui.py`, `main.py`, `src/utils/sanitize.py`. Rastreamento: issue #463 (criada em 2026-11-27).*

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

*Fonte: `.planning/codebase/CONCERNS.md` (Tech Debt, Security Considerations, Dependencies at Risk, Test Coverage Gaps); `src/graph_ops_safety.py`, `requirements.txt`, `.github/workflows/tests.yml`. Rastreamento: issue #464 (criada em 2026-11-27).*

## Coverage

Cada requisito v1 está mapeado a exatamente uma fase.

| Fase | Requisitos | Quantidade |
|------|------------|------------|
| Phase 1 | GOV-01, GOV-02, GOV-03, GOV-04, GOV-05, GOV-06 | 6 |
| Phase 2 | MOD-01, MOD-03, MOD-04 | 3 |
| Phase 2.1 | MOD-02 | 1 |
| Phase 3 | NORM-01, NORM-02, NORM-03, NORM-04 | 4 |
| Phase 4 | RISK-01, RISK-02, RISK-03 | 3 |
| Phase 5 | RISK-04, RISK-05, RISK-06 | 3 |

**Total: 20/20 requisitos ativos mapeados; 0 órfãos; 0 duplicados. MOD-02 está na Phase 2.1 (Estágio 2).**

## Open Questions

Lacunas registradas e respostas verificadas após o M0. Referência histórica: `PROJECT.md` → Open Questions (itens 1–10).

| Ref. | Questão | Fase afetada | Como o roadmap trata |
|------|---------|--------------|----------------------|
| OQ 1 | RESPONDIDA pelo #457: Frente B hibernada desde 2026-11-27, reversível | Phase 3 | Trabalho preservado no branch local; #452–#455 em "A Fazer". Datas históricas mantidas como "alvo, não compromisso", sem reprogramação |
| OQ 2 | D10 (alinhamento com a professora sobre o recorte mínimo) segue aberto; é condição para retomar a Frente B | Phase 3 | Registrado em NORM-01 e na fase; não decidido |
| OQ 3 | RESPONDIDA para o Estágio 2 em 27/11/2026: o pesquisador mantém o título; RQ1 = Estágio 1 (estrutura das normas), RQ2 = Estágio 2 (MOD-02, estudo controlado de recuperação) | Phase 2, Phase 2.1 | MOD-02 especificado na Phase 2.1; nenhum estágio além do Estágio 2 inventado |
| OQ 4 | Conteúdo e datas dos marcos M1–M4 não estão definidos | Todas | Só M0 foi associado a uma fase (Phase 1); as demais fases não são atribuídas a marco |
| OQ 5 | Resolvida pelos merges em 2026-11-27: #456 (`2e89a13`) antes de #457 (`ceaa212`) | Phase 1, Phase 3 | Fase 1 concluída; hibernação documentada em `main`, sem pendência de merge |
| OQ 6 | Quais riscos do CONCERNS.md entram no balde "P0 Segurança" da D6 e em qual marco | Phase 4, Phase 5 | Fases rotuladas "(proposta)", sem ordem; o agrupamento é só temático |
| OQ 7 | RESPONDIDA em 27/11/2026: #456 NÃO é o Estágio 1 | Phase 1, Phase 2 | #456 mede ablação pareada de retrieval por tema, não a estrutura das normas |

**Lacunas levantadas por este roadmap** (já incluídas em `PROJECT.md` → Open Questions como itens 8–10):

- **OQ 8:** NORM-01 cita "credencial de leitura", e o PR #457 declara o RBAC vivo para leitura do grafo substituído por D3 (`PROJECT.md` → Out of Scope). Não está claro se a credencial do §0 continua existindo ou se é absorvida pelo fluxo D3 (MOD-01). Não decidido.
- **OQ 9 — aberta:** #466 (`bcff67c`) publicou as tasks §0–§4 neste checkout; a ausência documental foi superada. O refinamento dos critérios da Phase 3 ao planejar continua pendente, sem conclusão empírica.
- **OQ 10:** MOD-04 reaproveita medições preservadas no branch local `archive/normative-study-paused-2026-11-27`. A tag `archive-normative-study-2026-11-27` citada anteriormente não foi publicada no `origin` (verificação em 2026-11-27). O repositório não define como entram no Modelo 1 (referência, cópia ou reexecução). Não decidido.

**Decisão estrutural deste roadmap (reversível):** os 4 itens do Project 35 (NORM-01..04) foram agrupados numa única Phase 3, porque correspondem a uma única change OpenSpec (uma macro-change na D6) e a granularidade é `standard`. Se for preferível uma fase por item (#452–#455), a divisão pode ser feita depois com `/gsd-phase`.

## Progress

**Execution Order:**
Fase 1 concluída → Fases 2 e 2.1 com a integração offline em `main` (2026-11-28). O que falta nelas é a execução pré-registrada: task 5.2 do Estágio 1 e, depois, tasks 3.1/3.2 do Estágio 2, condicionadas a pacotes L1 do fluxo D3 e a autorização explícita. O #488 (`606bed2`) integrou as tasks D3 3.1–3.6 com servidor fictício e o runbook 4.1 com pendências. A cadeia real segue não provisionada: 0.2 e 4.2 em aberto, restauração do backup online não implementada e seções 5–6 não iniciadas. A Fase 3 está hibernada e D10 segue em aberto. As Fases 4 e 5 são propostas, sem ordem entre si.

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Governança e integração M0 | 0/0 | Concluída (#456 `2e89a13`, #457 `ceaa212`, #459 `503c5b2`) | 2026-11-27 |
| 2. Modelo 1 — Estágio 1 determinístico | 0/0 | Integração offline em `main` (#481 `c5f0d6f`, #483 `7e882af`, #489 `d897dc8`); task 5.2 aberta (L1 D3 + autorização) | - |
| 2.1. Modelo 1 — Estágio 2: estudo controlado de recuperação (MOD-02) | 0/0 | Integração em fixtures em `main` (#479 `46205ee`, #480 `683f94f`, #482 `43fcbec`); tasks 3.1/3.2 abertas (L1 D3 + autorização) | - |
| 3. Frente B — comunidades de texto normativo | 0/0 | Hibernada (OQ 1 respondida; D10 em aberto) | - |
| 4. Endurecimento da UI de consulta (proposta) | 0/0 | Não iniciada (proposta) | - |
| 5. Confiabilidade e reprodutibilidade da base de código (proposta) | 0/0 | Não iniciada (proposta) | - |

---
*Roadmap criado: 2026-11-27*
*Última atualização: 2026-11-29 — avanços do D3 e do Estágio 1 após os merges #488 e #489 (`main` em `d897dc8`)*
