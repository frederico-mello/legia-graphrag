# Tasks

Todas as tarefas abaixo são para futuro Apply explicitamente autorizado. Planejamento completo não autoriza implementação. Somente fixtures inteiramente fictícias, sem rede, origem ou dados reais, podem ser usadas na verificação prevista.

## 1. Contrato de intercâmbio e fixtures

- [x] 1.1 Definir o esquema versionado e a interface documental do produtor em `docs/evaluation/structural-pilot-bundle.md`, sem implementar o produtor. Conferir que o esquema distingue classe, retrato/captura, revisão de código/protocolo, origem, extrator e índice/modelo, define serialização/hashes e exige evidência positiva por unidade de cobertura.
- [x] 1.2 Criar exemplos fictícios sob `tests/fixtures/structural_pilot_bundle/`. Conferir que incluem coorte e catálogo mínimos, gabarito/exclusões, primeiras até seis temáticas em ordem original, apenas os insumos do piloto, agenda, todas as proveniências temáticas e fontes comuns, candidatos vetoriais ordenados, vínculos de chunk e recibos fictícios de completos não vazios e vazios.

## 2. Importação e validação separadas

- [x] 2.1 Implementar a leitura local e as validações de integridade, identidade, ordem e estrutura em `src/evaluation/structural_pilot_bundle.py`, com diagnósticos sem texto sensível. Verificar em `tests/test_structural_pilot_bundle.py` a aceitação da fixture mínima e a rejeição de esquema/versão, hash, código/protocolo, classe, retrato, IDs ou ordens inconsistentes, duplicatas, scores inválidos e referências órfãs.
- [x] 2.2 No mesmo módulo, verificar cobertura da coorte e da seleção, agenda por consulta, as três vias temáticas e o casamento por invocação, fontes comuns e janela vetorial. Cobrir em `tests/test_structural_pilot_bundle.py` vazio atestado versus falha, ausência ou truncamento com hashes coerentes, materialização pré-limitada e recibo inconsistente; verificar que se preservam múltiplas proveniências legítimas e que os retornos são somente diagnósticos/dados validados, sem rankings.
- [x] 2.3 Em `docs/evaluation/structural-pilot-bundle.md` documentar uso e limites do importador, minimização e o relato com duas decisões separadas. Verificar em fixture e exemplos documentais que validação não dispara rede nem replay e que pacote inviável ou piloto não executado não viram um resultado válido abaixo do limiar; os exemplos do limiar não somam sinais de consultas diferentes nem inferem melhora.

## 3. Compatibilidade condicionada com o comparador

- [x] 3.1 Antes de integrar, identificar a revisão reproduzível que contém o comparador precedente e conferir sua interface e protocolo, sem usar `ffd3aef` como identidade da implementação. Registrar a revisão verificada em `docs/evaluation/structural-pilot-bundle.md`; se indisponível, preservar o trabalho independente autorizado e não iniciar a integração.
- [x] 3.2 Somente se necessário para compatibilidade, adicionar ao módulo separado um mapeamento puro do payload congelado para o contrato comparável. Verificar em `tests/test_structural_pilot_bundle.py`, apenas com fixtures, que preserva identidade, entradas comuns, resultados do casamento, proveniências e agenda, sem reconstruir regex ou ranking. Conferir que o gate atual continua recusando o replay real e que nenhum fluxo reetiqueta dados reais ou altera o protocolo anterior.

**Reavaliação local (3.2):** em `5268f0af4f58fefdbf95097cf71390e6e1910051`, `freeze_bundle` e `prepare_materialized` já cobrem o mapeamento puro para v2; v1 continua restrito à importação. Não foi preciso duplicar o mapeamento, mudar o protocolo ou alterar o gate. O teste `test_v2_bundle_maps_to_public_prepared_input_without_matching_or_ranking` verifica a fronteira com dados fictícios e recusa de replay real com autorização simulada. Evidências e comandos em `docs/evaluation/structural-pilot-bundle.md`, seção “Revisões do comparador e compatibilidade sintética”.

## Workflow follow-up

- Produção/captura real, acesso ao retrato e piloto real estão fora desta change e exigem autorização e viabilidade estabelecidas separadamente. Nenhuma autorização, janela, credencial, pessoa avaliadora, índice local, infraestrutura ou gasto é presumido.
- Somente uma rodada completa separadamente autorizada, no mesmo retrato e após piloto válido atingir o limiar, pode avançar conforme o protocolo precedente. O pacote do piloto não certifica a cobertura da rodada completa.
