# Pacote congelado para o piloto de ruído estrutural

## Why

O comparador offline demonstra o mecanismo em fixtures, mas não dispõe de um contrato de intercâmbio que permita verificar, de modo independente, se todos os insumos dos dois braços pertencem ao mesmo retrato e preservam a expansão temática antes do corte. É necessário separar a aceitação de um pacote congelado da autorização de uso de dados reais e da decisão experimental de avançar após o piloto.

## What Changes

- Especificar um pacote versionado de insumos comuns: manifesto e evidências de cobertura, catálogo, gabarito, elegibilidade e IDs do piloto fixados antes dos rankings, materializações temáticas pré-limite, candidatos vetoriais e demais fontes.
- Propor um importador/validador separado, offline e exercitado exclusivamente com fixtures fictícias. O produtor futuro é descrito apenas por sua interface e precondições, sem coletor conectado.
- Preservar o protocolo A/B, a recusa atual de replay real e a distinção entre pacote inviável/incompleto e piloto válido abaixo do limiar. Não alterar recuperação, parâmetros ou rotas de produção.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `retrieval-evaluation`: acrescenta requisitos de contrato, importação, validação offline e interpretação do estado do pacote, sem substituir os requisitos do comparador ou da avaliação vigente.

## Impact

- Base documental: `origin/main` no commit `ffd3aefd9669be9d88dd198c9b2852a14c161b54`. A change `study-structural-noise-legal-retrieval` e os módulos `src/evaluation/structural_{inputs,retrieval,study}.py` são uma dependência local não integrada, observada na worktree `legia-graphrag-108`; não estão contidos nesse commit. A integração futura depende de uma base identificável e reproduzível do comparador e de autorização explícita de Apply.
- Impacto futuro restrito ao harness experimental, a um módulo de importação separado e a testes com fixtures fictícias. Nenhuma mudança na avaliação de comunidades, nenhuma dependência nova de infraestrutura e nenhuma autorização de leitura, captura, replay, piloto ou rodada real. Esta entrega é somente planejamento local.
