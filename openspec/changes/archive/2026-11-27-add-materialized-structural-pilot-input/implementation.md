# Apply local: entrada materializada sintética

## Base verificada antes da edição

- Branch `integration/materialized-structural-pilot-apply`, inicialmente limpa.
- HEAD `73dac2e79b54f0529482bb88338daac6a77db7d0`, árvore `092489485b040f6b7c5ba0df08e1e70ed445a200`.
- Comparador `91139c6977f1d4985ce88839ad8ad3b27ce30db2`, pai direto de HEAD. `ffd3aef` é apenas a base de planejamento.
- Importador original `c916d32512aca27782a78a8583d951240dadfb9c`; seu patch-id estável coincide com o cherry-pick em HEAD: `281a5e1b37f18a98d90c020a25065a0742113950`. O contrato e o módulo em HEAD coincidem com os SHA-256 brutos do design (`eac062e014453fde85fda59594e8ffc81948e3f4179abd1f0cb3223247acc3eb` e `fb55b99ffdf1c491344567e605beb81f15367c8f33eecdabd238ef4ad0b76ced`).
- Somente `.openspec.yaml`, `proposal.md`, `design.md`, `specs/retrieval-evaluation/spec.md` e `tasks.md` foram transferidos, comparados com `cmp` antes do Apply. OpenSpec retornou `spec-driven`, `ready`, 0/8.

Os deltas dos precedentes são aditivos. O comparador recebe `GraphFixture`/`QueryInput`, calcula hits com regex sem preservar temas sem hits, projeta/deduplica por texto e exige cobertura para todos os elegíveis em `Study`. O contrato v1 lê pacote e recibos locais e valida cobertura, agenda, vínculos e a forma de `content_sha256`; não atesta a normalização nem executa replay. D1–D4 exigem um adaptador e um contrato explicitamente novo, sem redefinir v1, afrouxar o gate ou mudar os parâmetros do comparador. A tarefa 3.2 de `prepare-structural-noise-pilot-bundle` permanece pendente e fora do Apply.

## Implementado

- `structural_pilot_bundle.py` e `docs/evaluation/structural-pilot-bundle.md`: schemas v2 de pacote e recibos, descritor `structural-chunk-content/v1` e evidência imutável vinculada a pin independente. O importador v1 permanece compatível e não habilita replay.
- `structural_retrieval.py`: entrada materializada explícita, com agenda, chaves casadas e proveniência atestadas, sem regex de casamento; ambos os adaptadores convergem antes da seleção e ranking, com descritores comuns e sem alteração de pesos ou algoritmo experimental.
- `structural_inputs.py` e `structural_study.py`: seleção e cobertura distintas da coorte, selo versionado, replay canônico público para relatório e gate, recusa de pacote somente piloto para rodada completa mesmo quando a cobertura coincide, e recusa de classe real.
- As quatro suítes `tests/test_structural_noise_{inputs,retrieval,study}.py` e `tests/test_structural_pilot_bundle.py` cobrem importação, rejeições, paridade por braço e equivalência de síntese. `tests/fixtures/structural_pilot_bundle/content-vectors.json` fixa os vetores de referência.

## Verificação local

```bash
export DO_NOT_TRACK=1 OPENSPEC_TELEMETRY=0 PYTHONDONTWRITEBYTECODE=1
python3 -m pytest -q -p no:cacheprovider \
  tests/test_structural_noise_{inputs,retrieval,study}.py tests/test_structural_pilot_bundle.py \
  -k 'not test_versioned_csv_static_audit'
ruff check --no-cache src/evaluation/structural_{inputs,retrieval,study,pilot_bundle}.py \
  tests/test_structural_noise_{inputs,retrieval,study}.py tests/test_structural_pilot_bundle.py
for change in study-structural-noise-legal-retrieval prepare-structural-noise-pilot-bundle \
  add-materialized-structural-pilot-input; do openspec validate "$change" --strict; done
git diff --check
```

Resultado: 119 testes aprovados, 1 desmarcado por usar o CSV real; Ruff, três validações estritas e `git diff --check` aprovados.

O Apply está local e sem commit ou publicação. Os resultados provam paridade para fixtures admitidas, não ganho empírico, origem, completude externa nem cálculo do fingerprint de texto ausente. O manifesto identifica a revisão declarada do comparador separadamente do perfil do importador; o Apply local não cria revisão Git. Não houve acesso a dados, retrato ou piloto reais.

## Follow-up: aritmética de scores finitos

`structural_retrieval.py` preserva a média e a normalização em `float` quando
os cálculos cabem. Se a soma intermediária ou a faixa transbordar, calcula a
mesma média ou quociente em aritmética racional exata e arredonda o resultado
para `float`. Não muda os limites da faixa, os pesos, o desempate nem o
protocolo. Se a fusão não produzir scores representáveis, o braço retorna
`failed` e registra `fusion/hybrid: unrepresentable_score` sem valor não finito.
O relatório não imputa métricas nem conta essa consulta como vazia ou válida
para o gate.

Na reprodução independente com dois `1e308` para o mesmo chunk, `c1` passou
a ter score de grafo `1.0` (máximo relativo do conjunto) e score de fusão
`1.0504`, com os escores vetorial e de grafo ponderados e o fator de autoridade
aplicado. O resultado não expressa probabilidade, ganho empírico ou autorização.
O relatório aceitou os dois braços, mas só uma consulta qualificou para o
gate, abaixo do limiar de duas. A regressão também cobre extremos opostos,
cancelamento, paridade no caminho regular e falha auditável injetada.

Verificação: o comando pytest acima, acrescentando
`tests/test_evaluation_metrics.py`, retornou **158 aprovados, 1 desmarcado**.
Os cinco casos novos e a reprodução independente adaptada passaram com
`PYTHONHASHSEED=0`, `1` e `2`. Ruff focado, `git diff --check` e validação
OpenSpec estrita das três changes passaram; o Apply segue 8/8. O Ruff
ampliado a `src/evaluation/metrics.py` apontou `F821` (`Any` ausente na
linha 300), confirmado no HEAD e não alterado neste follow-up.
