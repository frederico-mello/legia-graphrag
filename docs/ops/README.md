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

A restauração **depende** dessas quatro tags e da tag `archive-normative-study-2026-11-27` existirem no clone local: todas são locais (não publicadas no remoto), portanto não devem ser apagadas, e a perda do clone local implica perda do arquivo. Use a tag da base como `<SHA_BASE>` e confira antes de restaurar:

```bash
git tag -l 'archive-normative-study-2026-11-27*'
git rev-parse 'archive-normative-study-2026-11-27-base-wt104^{commit}'   # deve ser aa081bde…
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
