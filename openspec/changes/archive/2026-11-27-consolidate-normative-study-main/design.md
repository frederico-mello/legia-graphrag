# Design

## Context

Ver `proposal.md` para motivação e escopo. As evidências abaixo foram fornecidas e verificadas em 27/11/2026; não constituem tarefas de investigação a repetir:

- Synthetic-next está 192 commits à frente e 34 atrás de `origin/main`, sem branch remoto. O main local `52a6e22` (11/11) é ancestral, 151 commits atrás do branch; contém artefatos antigos com 0.1 aberta e não representa o main publicado.
- `git merge-tree --write-tree origin/main ao/normative-communities/synthetic-next` produziu zero conflitos e árvore `05fd6db8efc2a4e661cdac94cac1db3828ab2a4b`. A árvore preserva os 12 arquivos de `.planning/`; o branch é anterior a esse diretório, mas o merge não o remove.
- O `regras.md` vivo fecha 0.1 (F0.1–F0.3 conformes), registra conferência repetida dos bytes de X em 13/13 decisões e marca “fim” como `liberado`: liberação técnica, não autorização para sortear.
- v2 emitida e ativada em `4021a36`; X = `fd4c3da1d6f226a0bb626c97c63e6e511333a4fb`. v1 conserva os bytes de `93dded6`.
- Frente B hibernada desde 27/11 (#457, `ceaa212`); D10 aberta bloqueia somente 4.6. Mira está suspenso desde 25/10; somente `tests.yml` é gate obrigatório de PR.

Hashes conferidos na árvore de merge:

| Arquivo | SHA-256 esperado |
|---|---|
| `src/normative_cluster/congelado/regras_v1.md` | `17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261` |
| `src/normative_cluster/congelado/regras_v2.md` | `c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba` |
| `src/normative_cluster/lexico_busca.json` | `54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7` |

Os valores correspondem a `REGRAS_V1_SHA256`, `REGRAS_V2_SHA256` e `LEXICO_SHA256`. O hash literal de stopwords não foi fornecido: na execução futura, registrar seu caminho e SHA-256 diretamente da base imutável `6084b15`, junto ao contrato/manifesto existente, antes de integrar; comparar byte a byte depois. Não inventar valor nem regenerar conteúdo.

## Goals / Non-Goals

**Goals:** transportar o histórico existente pelo caminho mecânico mais curto, mantendo proveniência, evidência de testes e rastreabilidade pós-merge; distinguir prontidão documental de autorização de execução.

**Non-Goals:** reimplementar ou refatorar o estudo, converter liberação técnica em autorização operacional, retomar Frente B implicitamente ou executar as exclusões da proposta.

## Decisions

1. **Integrar por merge do histórico, não por cherry-pick/rebase da implementação.** Incorporar `origin/main` ao branch de integração derivado de synthetic-next, preservando os 34 commits exclusivos e depois abrir PR para main, somente após autorização. Zero conflitos é a previsão apoiada no merge-tree, não uma promessa para refs futuras. Cherry-pick de 192 commits aumenta custo e risco de perder proveniência; usar o main local antigo perpetuaria a defasagem.
2. **Preservar todos os congelados como bytes, não apenas semântica.** Capturar um manifesto da base com v1, v2, léxico e stopwords; comparar arquivos e hashes no resultado integrado e no main pós-merge. Não usar formatadores, conversores de fim de linha ou regeneração. Em divergência, parar a integração e investigar sem editar os congelados.
3. **Reconciliar documentação mutável com o estado vivo.** Manter 0.1 fechada, 13/13, ativação v2 e “fim” liberado com a ressalva de sorteio; preservar v1 e cadeia X. Não substituir o estado de 17/11 pela versão de 11/11 nem tratar D10 como bloqueio global.
4. **Separar gates e entregas.** Esta sessão entrega apenas proposta commitada, sem publicação. A execução futura requer autorização explícita de push/PR e autorização de merge antes de realizá-lo; `tests.yml` deve passar, sem ressuscitar Mira nem adicionar SonarQube como gate. A consolidação não é retomada da Frente B; qualquer tarefa que o exija para até levantamento explícito da hibernação #457.
5. **Arquivar após merge, por requisito específico desta missão.** Esta sequência é exceção deliberada à convenção global de arquivar antes da PR: manter a change ativa até haver evidência do merge e então arquivar em follow-up rastreável. Não arquivar agora nem executar o script automático de finish, pois publicaria sem autorização. Deltas são dispensados (`skip_specs: true`): não muda comportamento contratado.
6. **Respeitar o empilhamento e D6.** A eventual PR documental desta sessão aponta a synthetic-next; não confundir com a PR posterior synthetic-next → main. Reutilizar este worktree, sem criar outro; execução futura deve caber em até 2 macro-changes e 3 worktrees, sem encerrar trabalho alheio para liberar vaga.

## Risks / Trade-offs

- [Main avançar e criar conflitos com os 34 commits já considerados] → repetir prévia somente se as refs mudarem; suspender diante de conflito inesperado, sem resolução automática em congelados.
- [Divergência entre artefatos de 11/11 e 17/11] → reconciliar apenas documentação mutável com os fatos acima e revisar o diff.
- [Quebra dos hashes por normalização ou resolução incorreta] → comparação byte a byte e SHA-256 antes/depois; qualquer diferença bloqueia publicação/merge.
- [Suíte ampla em diff de 176 arquivos] → rodar suíte completa do projeto e registrar resultados; falha não autoriza consertar código nesta missão nem ampliar seu escopo.
- [WIP D6 excedido] → verificar capacidade antes da execução; aguardar vaga sem abrir worktrees adicionais.
- [Arquivo pós-merge exige follow-up] → vincular o commit de integração e efetuar arquivamento/atualizações com autorização correspondente, sem declarar encerrado antes disso.

## Migration Plan

1. Entregar estes artefatos locais validados; aguardar autorização de publicação. Nenhuma operação remota mutável nesta missão.
2. Com autorização e capacidade D6, registrar refs e manifesto de congelados; incorporar main mecanicamente no branch de integração baseado em synthetic-next.
3. Conferir hashes/bytes, preservação dos 12 arquivos de `.planning/` e reconciliação dos artefatos mutáveis; rodar suíte completa.
4. Publicar branch e PR de consolidação para main apenas no escopo autorizado. Exigir `tests.yml` verde e autorização de merge; não incluir sorteio, julgamentos ou retomada da Frente B.
5. Após merge, conferir os invariantes no main resultante, arquivar esta change com validação OpenSpec e atualizar ROADMAP/STATE, Project 35 e #452–#455 com commit/PR de evidência e pendências reais, sem fechar 4.6 ou D10 indevidamente.

Rollback: antes do merge, suspender a PR sem reset destrutivo nem descarte de trabalho alheio. Depois do merge, propor revert revisado e autorizado do commit de integração, mantendo congelados e histórico de evidências; não reescrever histórico publicado e reconciliar os registros de acompanhamento.
