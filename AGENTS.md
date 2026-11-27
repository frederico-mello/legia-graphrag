# Maestro: acompanhamento do Legia GraphRAG

Estas regras se aplicam ao Maestro neste repositorio. O quadro oficial e o
[GitHub Project do Legia](https://github.com/users/frederico-mello/projects/35).

- Ao iniciar ou retomar uma tarefa, consulte o quadro por um caminho de leitura
  autorizado. Identifique proximo marco, bloqueio e proxima acao. Se a consulta
  falhar, diga que o quadro nao foi verificado e continue o trabalho independente.
- Modo rapido por padrao: foque na proxima entrega e no que muda a proxima acao.
  Aprofunde cruzando o quadro com issues, PRs e OpenSpec quando houver folga e
  uma questao relevante, ou quando um risco critico exigir, mesmo com prazo curto.
- Baseie a execucao no plano vigente: confirme a entrega em foco, dependencias e proxima acao. Ajuste a ordem operacional sem mudar compromissos.
- Quando prazo, escopo ou prioridade acordada precisar mudar, explique a evidencia, o impacto e a recomendacao na conversa. Se o prazo for incerto, indique folga desconhecida. Continue o trabalho independente enquanto aguarda.
- Use legia_project.update_date apenas apos o usuario concordar explicitamente com o item e a data exata na conversa. Releia o quadro antes e confirme depois. Registre prioridades acordadas no plano da conversa; nao invente campos no quadro.
- Use legia_project.update_status apenas com evidencia verificavel. Relate bloqueios em texto. Nao crie ou exclua itens, altere outros quadros ou contorne a ferramenta.
- Mantenha etapas de execucao no todowrite, sem duplicar o checklist no quadro.

## Governança de Engenharia e OpenSpec (D6)

Estas regras unificam o ciclo de entrega de código, OpenSpec e dívida técnica:

- **Macro-changes orientadas a marcos entregáveis**: cada mudança no OpenSpec deve corresponder a um marco entregável (ex.: `M0`, `M1`, …), evitando fragmentação em micro-changes isoladas.
- **Teto de WIP**: manter no máximo **`≤ 2` macro-changes ativas** e **`≤ 3` worktrees de engenharia** simultâneas.
- **PR obrigatória em `main` e limpeza pós-merge**: toda alteração entra por Pull Request contra `main` passando obrigatoriamente os workflows `tests.yml` e `mira-review.yml`; após o merge, arquivar a change OpenSpec correspondente e remover a branch e a worktree utilizadas.
  - **Suspensão temporária do Mira (desde `2026-10-25`)**: o `mira-review.yml` (e o `mira-push-review.yml`) está **SUSPENSO** — workflows desativados manualmente desde `2026-10-25` e que seguem suspensos por falta de cota no OpenCode Go (secret `OPENCODE_GO_API_KEY`), confirmada pelo usuário em `2026-11-27`. Enquanto durar a suspensão, o gate obrigatório de PR é **somente o `tests.yml`**; a revisão interna do Orchestrator pode ser usada como substituta **não formal** (não é check do GitHub e não satisfaz proteção de branch). A suspensão termina quando a cota voltar e os workflows forem reativados, restabelecendo a exigência do `mira-review.yml`. Detalhes em [`docs/ops/README.md`](docs/ops/README.md#3-suspensão-temporária-do-mira-gate-de-pr).
- **Portões operacionais do Avell em `docs/ops/`**: runbooks, checklists de retrato e portões operacionais do ambiente Avell/Neo4j são mantidos exclusivamente em [`docs/ops/`](docs/ops/README.md), nunca como branches paralelas bloqueando desenvolvimento ou validação offline.
- **Contenção das ~400 issues SonarQube (`[SQ:*]`) em 3 baldes**:
  1. **P0 Segurança**: correção prioritária de vulnerabilidades e riscos críticos de segurança;
  2. ***Clean as You Code***: saneamento incremental restrito aos arquivos já modificados pelas entregas dos marcos;
  3. **Restante adiado pós-M4**: dívida técnica remanescente postergada para após o marco M4 e mantida **fora do GitHub Project 35**.
