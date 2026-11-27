# Tasks

Checklist para Apply futuro e explicitamente autorizado. Todas as verificações de produto previstas abaixo são offline, com fixtures inteiramente fictícias; nenhuma é executada no Propose.

## 1. Bases e contrato versionado

- [x] 1.1 Antes de editar código, confirmar em uma base reproduzível o comparador de `91139c6977f1d4985ce88839ad8ad3b27ce30db2` e uma revisão que contenha o importador e contrato hoje locais na `legia-graphrag-111`. Conferir interfaces, identidade e os deltas dos precedentes com D1–D4, registrar a revisão e as diferenças, e manter a integração bloqueada se faltar dependência identificável. `ffd3aef` não é evidência de implementação.
- [x] 1.2 Em `src/evaluation/structural_pilot_bundle.py` e `docs/evaluation/structural-pilot-bundle.md`, versionar pacote/recibos e o perfil de usabilidade/fingerprint de D4 sem alterar silenciosamente o v1. Em `tests/test_structural_pilot_bundle.py` e `tests/fixtures/structural_pilot_bundle/`, verificar vetores conhecidos para vazio, whitespace ASCII/Unicode, conteúdo UTF-8 equivalente e não equivalente, digest bruto, perfil ausente, combinação flag/digest inválida e âncora independente. Demonstrar que importar continua sem ranking, replay, rede ou textos de chunks, e documentar o que a verificação offline não pode provar.

## 2. Entradas e núcleo de comparação

- [x] 2.1 Em `src/evaluation/structural_retrieval.py`, preservar a entrada pública de fixture e introduzir o adaptador explícito de materializações validadas. Verificar em `tests/test_structural_noise_retrieval.py` casamento por ordinal/parâmetro com tema casado sem par, agenda sem fallback diferencial, `REGULAMENTA` e ambas as vias indiretas com artigo/ponte e identidades preservadas, rotas comuns e vetor na sua ordem pré-filtro. Verificar que materializações não disparam regex, e distinguir vazio atestado, unidade não agendada, falha, omissão e truncamento; recusa de pacote não produz par.
- [x] 2.2 No mesmo núcleo, usar os descritores comuns sem substituir dedup por ID. Verificar projeção do primeiro chunk utilizável por ID, ausência de chunk, referência explícita inutilizável sem reposição e candidato vetorial abaixo do mínimo excluído antes de projeção. Em fixtures, verificar saturação superior a 50, ordenação estável agnóstica à origem, descarte por invocação temática posterior, fusão por ID, dedup por conteúdo entre IDs distintos, pesos/autoridade, desempate e top 5 sem reposição. Verificar que B retira somente as duas vias indiretas da expansão direta e que uma consulta sem o ramo alvo mantém os dois braços semanticamente iguais.

## 3. Escopo, selo e fluxo público

- [x] 3.1 Em `src/evaluation/structural_inputs.py` e `structural_study.py`, separar coorte e cobertura; em `tests/test_structural_noise_inputs.py` e `tests/test_structural_noise_study.py`, verificar primeira seleção tematicamente elegível até seis em ordem original, rejeição de duplicata, omissão, reordenação ou extra, inclusive ID legítimo fora do piloto. Conferir relatório e denominadores sem imputação e recusa de rodada completa com pacote somente piloto, mesmo com gate e autorização simulada ou cobertura coincidente; manter a simulação completa por fixture.
- [x] 3.2 Em `src/evaluation/structural_{inputs,retrieval,study}.py`, selar a entrada admitida e revalidar pares por replay público a partir do estudo congelado. Nas regressões sintéticas, modificar agenda, casamento/proveniência e candidatos comuns, trocar a âncora ou a captura, mutar payload do chamador depois da validação e tentar injetar `Prepared`; verificar que nenhum substitui os insumos validados. Adulterar estado, trilha/score ou ordem do par, inclusive com hashes autocoerentes, e verificar recusa pelo relatório e pelo caminho de validação do gate.
- [x] 3.3 No importador e nas entradas públicas de preparo, replay e relatório do comparador, verificar recusa de entradas declaradamente reais, inclusive com todos os campos de autorização simulada preenchidos. Usar apenas dados fictícios rotulados como caso negativo, sem acessar ou reetiquetar nenhum dado real; verificar que diagnósticos de recusa não acionam ranking ou rede.

## 4. Paridade integrada

- [x] 4.1 Nas regressões de `tests/test_structural_noise_{retrieval,study}.py`, comparar fixture de grafo e pacote evoluído admitido, por braço e consulta, na projeção semântica de D5. Cobrir combinações de whitespace, tema casado sem pares, ambas as vias indiretas, fontes sobrepostas, saturação, dedup e coorte com elegíveis fora do piloto. Conferir candidatos/descartes, proveniência, pesos e scores, ordem/top 5, métricas/deltas/denominadores e gate, inclusive mudança só de ordem e recusa de soma de sinais de consultas distintas. Validar o envelope de cada fonte separadamente, sem exigir hashes iguais nem ignorar diferenças de proveniência. Para falha versus vazio, verificar cada fronteira prevista, sem comparar um pacote recusado a um par válido.

## Workflow follow-up

- A tarefa 3.2 de `prepare-structural-noise-pilot-bundle` não é a tarefa 3.2 deste checklist. Permanece bloqueada e não é alterada aqui. Qualquer reavaliação depende da interface integrada e de autorização separada.
- Nenhuma tarefa libera captura, dados reais, piloto ou rodada real, tuning, alterações na recuperação de produção ou publicação. Status de planejamento completo não equivale a Apply autorizado.
