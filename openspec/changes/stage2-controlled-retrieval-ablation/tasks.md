# Tasks

Plano de uma **futura** etapa Apply do Estágio 2 (MOD-02). Nenhuma tarefa abaixo foi executada nesta entrega documental. Referências: `design.md` (E1–E6), `preregistration.md` e `specs/retrieval-evaluation/spec.md`. Dependências: 1 → 2 → 3. A seção 3 depende ainda de autorização futura explícita.

## 1. Pré-registro e manifesto

- [x] 1.1 Registrar no manifesto do harness (`src/evaluation/structural_inputs.Manifest`, sem alterar os campos existentes) o SHA-256 de `preregistration.md` e recusar a comparação quando o arquivo divergir; verificar em fixture com hash correto, ausente e divergente.
- [x] 1.2 Verificar em teste que o manifesto do Estágio 2 fixa A/B, α=0,6/β=0,4, k=5, ordenação comum antes de `LIMIT 50`, o SHA-256 `30fb9357…` do gabarito primário, o quadro de 54 legislativas e os IDs do piloto. Qualquer divergência sem linha de desvio bloqueia a execução.
- [x] 1.3 Adicionar suporte futuro no manifesto/coorte de `src/evaluation/` ao perfil suplementar B-11 (`data/raw/testes-rag-tema-11.csv`, SHA-256 `b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223`, 22 expostas em 11 temas alcançáveis com `|E(q)|=1` + 8 controles `CTRL-01..CTRL-08`, piloto estratificado `PES-01`, `NOR-01`, `FUN-01`, `LIC-01`, `REC-01`, `ATE-01`), preservando intactos o gabarito primário e `src/retrieval/`.

## 2. Controle procedimental e relatório

- [x] 2.1 Acrescentar sobre a saída de `structural_study.describe` (sem reimplementar `_groups`/`_aggregate`) a verificação de B−A = 0 exato, em frações, nas perguntas não expostas, marcando erro de protocolo em caso de violação; verificar em fixture um caso de paridade e um caso adulterado.
- [x] 2.2 Verificar em fixture que o relatório da coorte primária mostra estimando, contagens de melhora/empate/piora separadas por grupo exposto e não exposto, denominadores, piloto separado, recorte sem piloto e ausência de qualquer estatística de significância.
- [x] 2.3 Conferir que o relatório sem autorização emite o escopo `synthetic_offline_mechanism_only`, que as observações O1–O4 aparecem só em seção exploratória separada e que a afirmação em quarentena de 99,5% não aparece.
- [x] 2.4 Implementar em `src/evaluation/` (com testes em `tests/`) o suporte ao perfil B-11: regra operacional descritiva `R2_B2` para H2a, verificação de `B−A = 0` exato nos 8 controles `CTRL-01..CTRL-08`, diagnóstico pré-registrado de acoplamento/sobreposição de pools de candidatos entre componentes (sem consultar métricas: fração de pares sobrepostos e Jaccard nos pools top-50/top-5 em A/B), formação de $C_{\text{val}}$ componentes válidos não vazios após elegibilidade e falhas (mantendo parciais $m_c = 1$ sem imputação, descartando vazios sem padding e fundindo componentes multitema) e enumeração determinística de permutação de sinais (`2^{C_{\text{val}}}` inversões para $7 \le C_{\text{val}} \le 11$, `2^11 = 2.048` no nominal, $\alpha_{\text{Bonf}} = 0{,}025$) em $\Delta|R\cap G|$ (H2a) e $\Delta R$ (H2b) exclusivo da coorte B-11, emitindo rótulo explícito condicional a $H_0^{\text{inv}}$, fallback obrigatório para análise de sensibilidade descritiva quando $H_0^{\text{inv}}$ não for justificável, fail-closed somente descritivo sem valor-p quando $C_{\text{val}} < 7$ e bloqueio por desvio se $C_{\text{val}} > 11$, mantendo ΔP descritivo e a coorte primária sem valor-p (verificar todos os regimes em fixture).

## 3. Execução condicionada (somente com autorização futura explícita)

- [ ] 3.1 Somente com autorização explícita registrada e pacotes L1 do fluxo D3 verificados (`docs/ops/README.md`, §1), executar o piloto real no mesmo retrato, em modo somente leitura e sem LLM; registrar o gate sem substituir perguntas nem ajustar o limiar.
- [ ] 3.2 Somente se o piloto passar no limiar, executar a rodada completa (coorte primária de 54 e/ou coorte suplementar B-11 conforme autorização) e interpretar H2a–H2c pelo pré-registro, aplicando `reference_not_in_catalog` a `Por 48/2025` e `Res 13/2025` sem substituição pós-dados e registrando desvios antes de interpretar. Sem autorização ou com o gate falho, manter esta tarefa aberta e relatar só o mecanismo em fixture.

## Workflow follow-up

- Esta entrega: artefatos documentais da Variante B-11 e dataset suplementar congelado `data/raw/testes-rag-tema-11.csv` (SHA-256 `b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223`), `openspec validate stage2-controlled-retrieval-ablation --strict`, commit, push e PR contra `main`, aguardando `tests.yml` (Mira suspenso). Sem merge.
- O nulo por permutação de H1.2 (1.000 permutações, seed 42) foi incorporado a `stage1-normative-degradation` na mesma PR; sua implementação é tarefa daquela change.
