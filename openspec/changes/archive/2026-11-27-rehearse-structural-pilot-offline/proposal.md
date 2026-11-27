# Ensaio offline do piloto estrutural

## Why

A integração v2 já admite e compara pacotes materializados fictícios, mas não ensaia a produção desses pacotes a partir de respostas de uma origem. É necessário verificar, ponta a ponta e sem acesso real, que o produtor preserva os insumos do protocolo e que a admissão distingue captura inválida de um piloto válido que não atingiu o limiar.

## What Changes

- Exercitar uma interface estritamente de leitura e um produtor v2 com fixtures: respostas no formato esperado do Neo4j e candidatos de uma fonte vetorial fictícia, sem driver conectado ou credenciais. Nenhum deles executa ranking.
- Fixar catálogo, gabarito, exclusões e seleção do piloto antes dos rankings. Simular uma captura consistente e completa, com preflight, escopo de autorização e prova de leitura exclusivamente fictícios. Verificar a cobertura por unidade contra recibos e um pin independentes do pacote.
- Reutilizar a admissão e o replay públicos e o relatório existentes. Tornar reproduzíveis três resultados distintos: pacote recusado antes do ranking, piloto válido abaixo do limiar e piloto válido que atinge o limiar de duas consultas distintas com os dois sinais em cada uma. O limiar não demonstra melhora nem inicia rodada completa.

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `retrieval-evaluation`: acrescenta a produção e o ensaio offline de ponta a ponta, da leitura fictícia à admissão e ao relatório; não substitui os requisitos v2 nem o método do comparador.

## Impact

- Dependência funcional versionada: `5268f0af4f58fefdbf95097cf71390e6e1910051`, base de `integration/materialized-structural-pilot-apply`. Contém o comparador, a entrada materializada pública e o importador v2. Os contratos precedentes são `study-structural-noise-legal-retrieval`, `prepare-structural-noise-pilot-bundle` e `add-materialized-structural-pilot-input`.
- Evidência local distinta: em `legia-graphrag-115`, a reavaliação da tarefa 3.2 levou o checklist de `prepare-structural-noise-pilot-bundle` a 7/7 somente na worktree, com teste, documentação e checklist não commitados. Na base versionada o checklist permanece em 6/7. Esta change não incorpora esses arquivos, não depende deles e não reabre a 3.2.
- O impacto futuro restringe-se ao harness experimental, a fixtures e à documentação do ensaio. Não se presume infraestrutura, retrato, acesso, avaliador ou prazo. O perfil real continua recusado; conexão, privilégios, semântica e compatibilidade do Neo4j e vínculo verificável entre retrato, índice e modelo requerem verificação e autorização separadas.
- A autorização atual abrange apenas este Propose local. Exclui Apply, código, testes de produto, mudanças nos precedentes, rede ou banco de origem, dados ou piloto reais, gasto, quadro, credenciais, commit, archive, push, PR, merge e publicação.
