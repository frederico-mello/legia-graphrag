# Proposal

## Why

A implementação do estudo normativo e sua cadeia de congelamento concluída existem apenas no branch não publicado `ao/normative-communities/synthetic-next` (tip `6084b15`, 17/11/2026); `origin/main` não contém nem o código nem os artefatos da change original. Consolidar esse trabalho preserva a proveniência e elimina a divergência entre o estado implementado e o repositório publicado, sem executar novas etapas do estudo.

## What Changes

- Planejar a integração mecânica de synthetic-next em `main` por PR, incorporando os 34 commits exclusivos de main, sem trocar a base desta sessão.
- Usar a evidência de 27/11/2026: merge-tree sem conflitos, árvore `05fd6db8efc2a4e661cdac94cac1db3828ab2a4b`, com os 12 arquivos de `.planning/` preservados.
- Conferir após a integração os bytes e hashes congelados de v1, v2, léxico e stopwords; reconciliar os artefatos antigos com o estado vivo de 17/11, sem reabrir conclusões verificadas.
- Rodar a suíte e exigir `tests.yml` no PR; após merge autorizado, arquivar esta change e atualizar `.planning/ROADMAP.md`, `.planning/STATE.md`, Project 35 e issues #452–#455.
- Bloquear push/PR até autorização explícita de publicação, ainda não concedida. Qualquer retomada da Frente B depende de levantar a hibernação registrada no #457.
- Excluir sorteio (2.7), julgamentos humanos (2.8/2.9), decisão D10, instância Neo4j descartável, alteração de bytes congelados e publicação do artigo em quarentena.

## Capabilities

### New Capabilities

Nenhuma. Esta change organiza integração e rastreabilidade do trabalho existente, sem introduzir comportamento novo.

### Modified Capabilities

Nenhuma. Inventário consultado com `openspec list --specs`; não há requisito comportamental a modificar nesta consolidação. `skip_specs: true` explicita a dispensa de deltas, sem substituir ou reescrever os contratos da change original.

## Impact

Integração futura de 176 arquivos (+27.935/-8.031): 69 tests, 51 src, 33 openspec, 12 .planning, 7 docs e um arquivo em cada área README, .gitignore, data e AGENTS.md. O branch contém 46 arquivos em `src/normative_cluster` e 58 testes com “normative” em `tests/`.

Nesta entrega somente os artefatos desta nova change são escritos e commitados no branch da sessão. Código, testes, CI, arquivos congelados, Project 35 e issues permanecem intocados; nenhum push, PR ou merge é autorizado. Uma eventual PR deste branch de documentação deve ter como base `ao/normative-communities/synthetic-next`, não `main`; a PR posterior de consolidação do branch de implementação terá destino `main`, mediante autorização específica.
