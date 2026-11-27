# Tasks

Plano de uma **futura** etapa Apply do Estágio 2 (MOD-02). Nenhuma tarefa abaixo foi executada nesta entrega documental. Referências: `design.md` (E1–E6), `preregistration.md` e `specs/retrieval-evaluation/spec.md`. Dependências: 1 → 2 → 3. A seção 3 depende ainda de autorização futura explícita.

## 1. Pré-registro e manifesto

- [ ] 1.1 Registrar no manifesto do harness (`src/evaluation/structural_inputs.Manifest`, sem alterar os campos existentes) o SHA-256 de `preregistration.md` e recusar a comparação quando o arquivo divergir; verificar em fixture com hash correto, ausente e divergente.
- [ ] 1.2 Verificar em teste que o manifesto do Estágio 2 fixa A/B, α=0,6/β=0,4, k=5, ordenação comum antes de `LIMIT 50`, o SHA-256 `30fb9357…` do gabarito, o quadro de 54 legislativas e os IDs do piloto. Qualquer divergência sem linha de desvio bloqueia a execução.

## 2. Controle procedimental e relatório

- [ ] 2.1 Acrescentar sobre a saída de `structural_study.describe` (sem reimplementar `_groups`/`_aggregate`) a verificação de B−A = 0 exato, em frações, nas perguntas não expostas, marcando erro de protocolo em caso de violação; verificar em fixture um caso de paridade e um caso adulterado.
- [ ] 2.2 Verificar em fixture que o relatório mostra estimando, contagens de melhora/empate/piora separadas por grupo exposto e não exposto, denominadores, piloto separado, recorte sem piloto e ausência de qualquer estatística de significância.
- [ ] 2.3 Conferir que o relatório sem autorização emite o escopo `synthetic_offline_mechanism_only`, que as observações O1–O4 aparecem só em seção exploratória separada e que a afirmação em quarentena de 99,5% não aparece.

## 3. Execução condicionada (somente com autorização futura explícita)

- [ ] 3.1 Somente com autorização explícita registrada e pacotes L1 do fluxo D3 verificados (`docs/ops/README.md`, §1), executar o piloto real no mesmo retrato, em modo somente leitura e sem LLM; registrar o gate sem substituir perguntas nem ajustar o limiar.
- [ ] 3.2 Somente se o piloto passar no limiar, executar a rodada completa sobre as 54 legislativas e interpretar H2a–H2c pelo pré-registro, registrando desvios antes de interpretar. Sem autorização ou com o gate falho, manter esta tarefa aberta e relatar só o mecanismo em fixture.

## Workflow follow-up

- Esta entrega: somente artefatos documentais, `openspec validate stage2-controlled-retrieval-ablation --strict`, commit, push e PR contra `main`, aguardando `tests.yml` (Mira suspenso). Sem merge.
- Pendência externa: ajustar `stage1-normative-degradation` para incorporar, ou rejeitar explicitamente, o nulo por permutação de H1.2 (análise exploratória adicional), fixando número de permutações e semente antes de qualquer execução.
