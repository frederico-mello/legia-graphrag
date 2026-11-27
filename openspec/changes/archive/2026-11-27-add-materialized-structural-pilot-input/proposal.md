# Entrada materializada para o piloto estrutural sintético

## Why

O comparador estrutural offline opera sobre fixtures de grafo, enquanto o importador local valida um pacote sintético com casamento e proveniência já materializados por invocação. Um mapeamento isolado não é suficiente: a interface do comparador recalcula o casamento, usa texto de chunk e exige entradas para todos os elegíveis, ao passo que o pacote cobre somente o piloto.

## What Changes

- Acrescentar uma entrada pública explícita para materializações sintéticas validadas. Essa entrada e a fixture de grafo convergem ao mesmo núcleo A/B de seleção de candidatos, ranking, escores e relatório. O importador continua sem executar ranking ou replay.
- Vincular a entrada congelada à identidade da captura sintética, à coorte, à cobertura executável e às fontes comuns; reexecutar o fluxo público para validar pares no relatório, sem tomar `Prepared` ou hashes apresentados pelo par como autoridade.
- Distinguir coorte congelada de cobertura do piloto e preservar o casamento por invocação, inclusive temas sem pares, agenda, proveniência e pares completos pré-limite. Preservar usabilidade e deduplicação por conteúdo com uma evolução explícita do contrato de fingerprints, sem exigir texto de chunk no pacote.
- Exigir paridade semântica por braço em fixtures equivalentes e manter a recusa de entradas reais mesmo diante de autorização declarada.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `retrieval-evaluation`: acrescenta requisitos para admissão, replay canônico, cobertura e paridade da entrada materializada do piloto estrutural sintético. Não substitui requisitos da avaliação vigente nem dos deltas precedentes.

## Impact

- Base de planejamento: `ffd3aefd9669be9d88dd198c9b2852a14c161b54`, com `openspec/specs/retrieval-evaluation/spec.md`. Essa base não contém as implementações do comparador ou do importador.
- Dependências futuras: comparador e delta `study-structural-noise-legal-retrieval` na revisão local `91139c6977f1d4985ce88839ad8ad3b27ce30db2`; contrato e importador de `prepare-structural-noise-pilot-bundle`, ainda locais e sem revisão Git que contenha a entrega observada. A tarefa 3.2 dessa change permanece bloqueada e não é marcada neste Propose.
- Impacto futuro restrito ao comparador offline, à evolução do contrato/importador e a verificações exclusivamente fictícias. Fora de escopo: coletor, acesso ao Neo4j ou a retrato real, dados reais, piloto ou rodada real, credenciais, produção, tuning, gasto e publicação. Este Propose não autoriza Apply, código, testes de produto, archive, commit, push, PR ou alterações no quadro.
