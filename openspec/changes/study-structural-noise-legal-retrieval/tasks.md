# Tasks

Lista para uma futura etapa Apply autorizada. A conclusão documental de Propose não autoriza implementação, piloto ou acesso a dados reais.

## 1. Protocolo e insumos versionados

- [x] 1.1 No harness experimental de `retrieval-evaluation`, definir o manifesto do par (protocolo, commit, corpus/retrato, índice/modelo local, backend, roteamento, parâmetros, hashes e candidatos comuns); verificar com insumos sintéticos que diferenças no retrato ou nos insumos comuns invalidam o par e que falta de autorização impede qualquer leitura real.
- [x] 1.2 Definir a ingestão de `data/raw/testes-rag-annotated.csv` e o registro de elegibilidade antes de saídas, sem modificar o CSV; conferir o hash e as contagens de 127/54/14/5 por leitura estática e verificar em fixture exclusão por referência ambígua/incompleta, identidade por posição e seleção das primeiras até seis temáticas elegíveis.

## 2. Contraste localizado e ranking

- [x] 2.1 No adaptador de avaliação, espelhar a expansão do ramo Tema de `src/retrieval/cypher.py` até o pré-limite e aplicar o seletor A/B; verificar em fixture cobertura das duas subformas indiretas, preservação de `REGULAMENTA`, proveniência compartilhada e paridade em consulta sem o ramo tratado.
- [x] 2.2 Fixar e documentar a agenda de rotas e a reutilização de listas conforme D1–D2, referenciando `src/retrieval/{hybrid,entities}.py`; verificar que esvaziar B não dispara outra rota, que o fallback planejado é comum, que vazio é distinto de erro e que não há escrita no grafo ou chamadas externas.
- [x] 2.3 Aplicar cortes comuns, projeção em chunks, fusão com α=0,6/β=0,4 e rastreio de pesos efetivos, referenciando `src/retrieval/{chunks,ranking}.py`; verificar em fixture saturação acima de 50, reprodução após permutar a ordem dos candidatos, empate de score, sobreposição com vetor, deduplicação e saída de até cinco chunks sem reposição.

## 3. Trilha, escores e gates

- [x] 3.1 Implementar a trilha do estudo e verificar, em fixture, se IDs, rotas, origens, scores, rankings e motivos explicam onde os candidatos exclusivamente indiretos entram ou saem; incluir deslocamento no limite, perda por falta de chunk e descarte no top-5.
- [x] 3.2 Implementar a avaliação pareada e a síntese separada do piloto conforme D4–D5; verificar em fixture precisão/recall por norma canônica, vazio versus falha, deltas e sinais, denominadores e grupos, mudança só de ordem versus mudança de composição, nulos e trade-offs.
- [x] 3.3 Verificar em fixture o gate do piloto: duas consultas têm de satisfazer ambos os sinais na mesma consulta; casos com os sinais em consultas disjuntas, com proveniência compartilhada ou com menos de dois pares qualificadores não liberam a rodada completa. Documentar o resultado como viabilidade operacional e a limitação sintética sem inferência sobre a UNESP.

## Workflow follow-up

- Qualquer coleta real fica fora do Apply padrão: exigir autorização futura explícita e passar o gate de acesso/viabilidade em somente leitura no mesmo retrato. Congelar manifesto, adjudicação do gabarito, exclusões, IDs do piloto e critérios antes de produzir resultados. Não presumir prazo, acesso, credencial ou gasto.
- Somente depois desses gates, observar o piloto real. Se o limiar não passar, registrar o resultado sem substituir perguntas, ajustar critérios ou avançar. Com gate de acesso falho, restringir o relato a mecanismo sintético offline e separar os registros históricos.
- Somente com autorização para a rodada completa, mesmo retrato e limiar atingido, avaliar os elegíveis do quadro original de 54 legislativas e prestar contas dos denominadores. Não publicar resultados sem autorização específica.
