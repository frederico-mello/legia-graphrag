# Operações, Runbooks e Retratos (`docs/ops/`)

Este diretório centraliza os **runbooks operacionais**, **portões do ambiente Avell/Neo4j** e **registros de congelamento/hibernação** do projeto `legia-graphrag`. Conforme a governança aprovada em **D6** (ver [`AGENTS.md`](../../AGENTS.md)), portões operacionais e procedimentos de coleta no host Avell são mantidos aqui como documentação versionada — nunca como branches paralelas bloqueando desenvolvimento ou testes offline.

---

## 1. Decisão Arquitetural D3 — Fluxo Único de Leitura do Grafo

A decisão **D3** substitui definitivamente a estratégia anterior de acesso via RBAC vivo (prevista nas frentes/worktrees `17`, `117` e `119`) por um fluxo único, auditável e reproduzível:

```text
Dump L0 → Contêiner Efêmero RO + Fachada C2 → Pacotes L1 Assinados GPG
```

1. **Dump L0**: extração controlada de retrato congelado da base Neo4j sem mutação da instância principal.
2. **Contêiner Efêmero RO + Fachada C2**: montagem do retrato `L0` em contêiner efêmero somente leitura exposto atrás da fachada `C2`, isolando leituras experimentais de qualquer operação de escrita ou ingestão.
3. **Pacotes L1 Assinados GPG**: geração de pacotes de entrada/evidência determinísticos assinados com GPG para execução e reensaio offline (`$0` LLM no Estágio 1 do Modelo 1).

O procedimento operacional da cadeia (captura, contêiner, emissão, assinatura, verificação por terceiros, chave do emissor e lista de recusas) está em [`cadeia-d3-runbook.md`](cadeia-d3-runbook.md). Em 29/11/2026 ele foi exercitado apenas com servidor fictício; a captura e a emissão reais não foram feitas e dependem das pendências listadas no próprio runbook. Em 01/12/2026, um ensaio sintético (runbook, seção 3.4) restaurou dump e backup full online de banco sintético nas imagens fixadas 2026.04.0 → 2026.10.1; isso reduz, mas não resolve, a pendência do formato de L0 (P2), e não homologa a origem real.

---

## 2. Hibernação Reversível da Frente B (`study-normative-text-communities`)

A Frente B (`study-normative-text-communities`) foi colocada em **hibernação reversível** em `2026-11-27` para eliminar a dispersão paralela e concentrar o programa principal no **Modelo 1 (*Anatomia da Degradação Estrutural*, `n=54 in_scope`, Estágio 1 `$0` LLM)**.

### Estado Exato no Congelamento

- **Captura de referência**: `captura-2026-11-26f`
- **Universo comparável efetivo**: `U_cmp = 74` (`0,87%` do universo elegível; no retrato bruto, apenas `159` de `8.764` normas numéricas — `1,8%` — possuíam relação `REVOGA`/`ALTERA` não autorrelativa, enquanto `66,9%` dos nós `:Norma` correspondiam a prefixos não normativos `not-`/`pag-`/`grad-`)
- **Decisão D9**: mantida com **avaliador único** (sem concordância interavaliadores $\kappa$)
- **Decisão D10**: alinhamento formal com a professora da disciplina **em aberto**
- **Reaproveitamento imediato**: as medições de composição de `:Norma` e esparsidade normativa já apuradas permanecem aproveitadas como evidência estrutural no Modelo 1.

### Salvaguarda Local 100% Reversível (0 bytes perdidos)

Todo o trabalho em andamento e estados sujos das worktrees da Frente B foram preservados localmente em um commit órfão (não publicado no repositório remoto, sem incorporar `legia-graphrag-6` nem `626bd29`):

> **Nota (2026-11-27):** a afirmação acima continua válida para a tag `archive-normative-study-2026-11-27`. O estado não commitado (index) da antiga worktree `legia-graphrag-6` (branch `ao/normative-communities/root`) foi preservado **depois**, em `2026-11-27`, numa tag anotada local separada: `archive-normative-study-2026-11-27-wt6` → commit `43afac26a02535beac8a1eff1a9733597bf55d44` (tree `fdcc26be`, pai `ffd3aef`). Ela captura 4 arquivos que não existiam em nenhum commit — `openspec/changes/study-normative-text-communities/design.md` (blob `44e4e122`), `openspec/changes/study-normative-text-communities/tasks.md` (blob `e7db8bb0`), `src/normative_cluster/contrato.py` (blob `7b72ab4b`) e `tests/test_normative_cluster_exportacao.py` (blob `32e7236a`) — mais 583 deleções preparadas (`data/eval`, `.opencode`, `graphify-out/cache`). Após o arquivamento, a worktree 6 foi resetada para `ffd3aef` e removida (sessão `legia-graphrag-6` apagada no Orchestrator); a branch local `ao/normative-communities/root` foi mantida.

- **Branch local de arquivo**: `archive/normative-study-paused-2026-11-27`
- **Tag anotada local**: `archive-normative-study-2026-11-27`
- **Escopo preservado**: `wt104` (`openspec/calibracao-offline-104` @ `aa081bd`), `wt106` (`ao/study-audit/root` @ `48d9930`), `wt107` (`openspec/study-4-1-sintetica` @ `d470ec9`), `wt14` (`openspec/add-offline-normative-cluster-comparison` @ `52a6e22`) e `main` local (`52a6e22`).

**Commits base preservados em refs dedicadas.** O commit órfão da tag acima guarda arquivos copiados, patches, status, manifesto e checksums, mas **não** os commits base sobre os quais os patches se aplicam (a retomada em `HIBERNATION_INDEX.md` começa com `git worktree add ... <SHA_BASE>`). Para que esses SHAs não dependam das branches de trabalho (que podem ser apagadas numa limpeza e, após expirar o reflog, ter os commits descartados pelo `git gc`), cada base tem uma tag anotada local própria:

| Worktree | Tag anotada local | Commit base |
|---|---|---|
| `wt104` | `archive-normative-study-2026-11-27-base-wt104` | `aa081bde93505ca4de7794eca605aa1fb9ecd5fc` |
| `wt106` | `archive-normative-study-2026-11-27-base-wt106` | `48d99307bcf559f3a81dba0a574499fb8e7f42e0` |
| `wt107` | `archive-normative-study-2026-11-27-base-wt107` | `d470ec946c909c15926a5f17caab402e8397f31a` |
| `wt14` / `main` local | `archive-normative-study-2026-11-27-base-wt14` | `52a6e22c1ef2ee062bbbb392cb9b44191f9671e2` |
| `legia-graphrag-6` (estado capturado, **não** é base) | `archive-normative-study-2026-11-27-wt6` | `43afac26a02535beac8a1eff1a9733597bf55d44` (o próprio estado capturado; pai `ffd3aef`) |

A restauração **depende** dessas quatro tags e da tag `archive-normative-study-2026-11-27` existirem no clone local: todas são locais (não publicadas no remoto), portanto não devem ser apagadas, e a perda do clone local implica perda do arquivo. O mesmo vale para a tag `archive-normative-study-2026-11-27-wt6`: as seis tags `archive-normative-study-2026-11-27*` são locais e se perdem com o clone. Use a tag da base como `<SHA_BASE>` e confira antes de restaurar:

```bash
git tag -l 'archive-normative-study-2026-11-27*'
git rev-parse 'archive-normative-study-2026-11-27-base-wt104^{commit}'   # deve ser aa081bde…
git rev-parse 'archive-normative-study-2026-11-27-wt6^{commit}'          # deve ser 43afac26…
```

Para inspecionar o manifesto completo (`HIBERNATION_INDEX.md`), patches e checksums (`SHA256SUMS.txt`) antes de uma eventual retomada (condicionada ao fechamento explícito de D10):

```bash
git show --stat archive-normative-study-2026-11-27
git show archive-normative-study-2026-11-27:HIBERNATION_INDEX.md
```

---

## 3. Suspensão Temporária do Mira (Gate de PR)

- **Estado**: **SUSPENSO** desde `2026-10-25`. Os workflows `Mira Code Review` (`.github/workflows/mira-review.yml`) e `Mira Push Review` (`.github/workflows/mira-push-review.yml`) estão desativados manualmente (`disabled_manually`); a última revisão do Mira em PR ocorreu em `2026-10-20`.
- **Causa da suspensão atual**: os workflows seguem suspensos por falta de cota no OpenCode Go (secret `OPENCODE_GO_API_KEY`), confirmada pelo usuário em `2026-11-27`. O motivo da desativação manual em `2026-10-25` não foi verificado.
- **Gate vigente**: enquanto durar a suspensão, o único workflow obrigatório para PR em `main` é o `tests.yml` (ver D6 em [`AGENTS.md`](../../AGENTS.md)).
- **Substituta não formal**: a revisão interna do Orchestrator pode ser usada como revisão substituta, mas não é check do GitHub, não aparece como status obrigatório e não satisfaz proteção de branch.
- **Encerramento**: a suspensão termina quando a cota do OpenCode Go voltar e os workflows forem reativados; a partir daí o `mira-review.yml` volta a ser obrigatório, conforme a D6.
