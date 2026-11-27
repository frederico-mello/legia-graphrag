# Tasks

Estas tarefas descrevem execução futura, não autorizada por esta proposta. A entrega atual termina nos artefatos locais validados e commitados. Evidências de 27/11 estão em `design.md`; não refazer a investigação concluída.

## 1. Portões e preparação

- [ ] 1.1 Registrar autorização explícita de publicação (push/PR) antes de qualquer publicação; verificar registro inequívoco do autorizador e escopo. Ausência de autorização mantém publicação bloqueada.
- [ ] 1.2 Conferir capacidade D6 antes de iniciar integração; registrar contagem de até 2 macro-changes e 3 worktrees, reutilizando o existente sem descartar trabalho alheio.
- [ ] 1.3 Registrar refs da execução, incluindo base synthetic-next `6084b15`, e manifesto de v1, v2, léxico e stopwords extraído dessa base; verificar caminhos, SHA-256, bytes e correspondência com constantes/manifestos existentes. Não alterar arquivos congelados.
- [ ] 1.4 Registrar que esta consolidação não retoma Frente B; verificar #457 como hibernada, D10 pendente somente para 4.6 e exclusões 2.7/2.8/2.9 mantidas. Se alguma ação exigir retomada, bloqueá-la até levantamento explícito da hibernação.

## 2. Integração mecânica e reconciliação

- [ ] 2.1 Incorporar os 34 commits exclusivos de main no branch de integração baseado em synthetic-next, preservando histórico; verificar ancestralidade de ambas as refs no resultado. Usar a prévia sem conflitos já registrada; repetir prévia somente se as refs mudarem, interrompendo diante de conflito inesperado.
- [ ] 2.2 Conferir no resultado integrado a igualdade byte a byte e SHA-256 dos quatro conjuntos congelados com o manifesto de 1.3; verificar os três hashes explícitos de `design.md` e stopwords sem normalização/regeneração. Divergência bloqueia avanço.
- [ ] 2.3 Verificar que os 12 arquivos de `.planning/` de main foram preservados, registrando comparação com a ref incorporada; não restaurar o estado antigo do main local.
- [ ] 2.4 Reconciliar apenas os artefatos mutáveis da change original; verificar no diff 0.1 fechada, F0.1–F0.3 conformes, conferência 13/13, v2 ativa em `4021a36`, X preservado e “fim” liberado sem autorização de sorteio. Manter v1 e as pendências D10/4.6 e Frente B.
- [ ] 2.5 Rodar a suíte completa conforme o comando vigente do projeto e documentar comando, ambiente e resultado; verificar sucesso incluindo testes normativos existentes, sem mudar código, testes, CI ou congelados para forçar aprovação e sem provisionar Neo4j descartável. Falha ou dependência indisponível deve ser relatada como bloqueio real.

## 3. Publicação e verificação de integração

- [ ] 3.1 Com autorização 1.1 vigente e verificações 2 concluídas, publicar branch e abrir PR de consolidação para `main`; verificar base/head e escopo no diff. Se houver PR documental deste branch de sessão, sua base é `ao/normative-communities/synthetic-next`, não main; não confundir as duas PRs.
- [ ] 3.2 Verificar `tests.yml` aprovado no head final da PR e registrar evidência; não exigir Mira suspenso ou SonarQube como gates adicionais.
- [ ] 3.3 Obter autorização de merge e integrar somente após 3.2; verificar commit resultante em main e preservação dos hashes/bytes congelados, dos arquivos de `.planning/` e do estado documental reconciliado.

## Workflow follow-up

- Após merge confirmado, executar `openspec archive consolidate-normative-study-main` e validar o resultado conforme o CLI vigente; preservar evidência do commit de integração e da validação. Arquivamento pós-merge é exceção específica desta missão à convenção global, não autorização para publicar nesta sessão.
- Atualizar `.planning/ROADMAP.md` e `.planning/STATE.md`, Project 35 e issues #452–#455, sob autorização correspondente, vinculando commit/PR e evidências de testes e integridade; verificar registros consistentes sem declarar sorteio, julgamentos, D10/4.6 ou Frente B concluídos.
- Publicar eventual follow-up de arquivamento/rastreabilidade apenas com autorização aplicável; não publicar artigo em quarentena.
