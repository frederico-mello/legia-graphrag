# Tasks

Todas as tarefas abaixo são para um Apply futuro, sujeito a autorização própria. A base funcional é `5268f0af4f58fefdbf95097cf71390e6e1910051`; não copiar a worktree 115, alterar os precedentes ou reabrir a tarefa 3.2.

## 1. Origem fictícia e captura

- [x] 1.1 Em módulo isolado de `src/evaluation/` e fixtures próprias em `tests/fixtures/`, definir a interface somente leitura, as respostas no formato esperado do Neo4j e a fonte vetorial fictícia. Testar a interface e o preflight sem driver, rede, credenciais ou ranking: falta de autorização, escopo incorreto, autorização sem prova de leitura e prova de outra captura devem bloquear o fluxo.
- [x] 1.2 No produtor do ensaio, fixar catálogo, gabarito, exclusões, coorte original, IDs e agenda antes de comparar. Testar coorte com exclusões, tipos fora do piloto, posições não contíguas e mais de seis temáticas elegíveis; verificar as primeiras até seis na ordem original e ausência de cobertura para os demais IDs.
- [x] 1.3 Materializar as operações por captura e invocação, com temas casados inclusive sem pares, as três proveniências, fontes comuns e vetor pré-filtro. Verificar em fixtures de respostas paginadas uma única leitura do casamento por invocação, invocações distintas na mesma consulta, mais de 50 pares sem corte no produtor, vínculos estáveis e preservação da ordem e dos scores vetoriais.

## 2. Pacote v2, evidência e admissão

- [x] 2.1 Emitir pacote e recibos v2 em separado, consumindo evidência de cobertura e pin independentes da saída do produtor. Testar com texto fictício conhecido a usabilidade, a equivalência por whitespace e o fingerprint v2, bem como a ausência de texto de chunk no pacote; provar que produzir pacote/recibos não executa ranking.
- [x] 2.2 Conferir sequência, término, janela e cobertura por unidade contra a evidência fictícia prévia. Testar página faltante e truncada, pré-limite cortado, captura parcial e mistura de capturas, índice/modelo incompatível com o retrato, recibo e pin divergentes, hashes internos recalculados, e vazio atestado versus falha explícita, omissão ou unidade não prevista.
- [x] 2.3 Encadear os controles da captura a `freeze_bundle` e `Study.from_materialized` sem alterar o gate existente. Nos testes, impedir chamadas de replay e ranking para qualquer recusa, inclusive perfil real com autorização e prova simuladas, pacote legado para replay e manifesto de retrato divergente. Não oferecer habilitação real nem conversão de rótulos.

## 3. Ensaio ponta a ponta e relatório

- [x] 3.1 Executar exclusivamente `run_pilot`/replay público e `describe` após admissão. Verificar, desde as fixtures de origem até a saída, recusa sem métricas, piloto válido abaixo do limiar com sinais não agregáveis entre consultas, e piloto válido com dois IDs distintos que exibem os dois sinais cada. Verificar distinção de falha após admissão e recusa de rodada completa mesmo no caso que atinge o limiar.
- [x] 3.2 Documentar a execução local e os três resultados esperados em guia próprio em `docs/evaluation/`. Repetir o ensaio documentado sem rede, credenciais ou dados reais e conferir seleção, decisão de admissão, IDs qualificantes e classificação reprodutíveis. Registrar que o limiar não mede melhora, e que conexão, privilégios, semântica/compatibilidade Neo4j e vínculo retrato–índice–modelo dependem de verificação e autorização separadas.
