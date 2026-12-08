# Tasks

Plano da etapa Apply. Estado em 29/11/2026: 0.1 e as seções 1 e 2 foram concluídas **somente em fixtures** (`src/normative_cluster/cadeia_d3/`, testes `tests/test_cadeia_d3_*.py`); 0.2 tem as respostas registradas, mas segue aberta por complementos pendentes; a seção 3 foi exercitada **somente com servidor fictício** (banco sintético, sem dado real), exceto 3.7, que não foi pedida; 4.1 foi escrita com marcadores de pendência; 4.2 e as seções 5 e 6 não foram iniciadas. Referências: `design.md` (decisões 1–9 e *Decisões do pesquisador* P1–P10) e `specs/d3-provenance-chain/spec.md`.

Marcação de onde cada tarefa pode ser verificada:

- `[F]` fixtures: dados sintéticos, driver falso e chaveiro GPG descartável; roda em `tests.yml`.
- `[R]` runtime local sem dados reais: precisa de Neo4j e de runtime de contêiner, usa somente banco fictício; não roda em `tests.yml`.
- `[H]` host e instância reais: precisa de L0 real, da chave do emissor e de autorização datada do pesquisador.

Dependências: 0 → 1 → 2 → 3 → 4 → 5 → 6. As seções 1 e 2 não acessam Neo4j. Nenhuma tarefa `[R]` ou `[H]` pode ser marcada como concluída a partir de resultado em fixture. Não acessar a origem, backups ou `/var/tmp/rq1-*` para preencher checkboxes.

## 0. Decisões do pesquisador (portões)

- [x] 0.1 Registrar nesta change, com data, as respostas a P5, P7, P8 e P9, que orientam as tarefas em fixture. Verificação: cada resposta citada em `design.md` com data e autor; sem resposta, as tarefas que dependem dela ficam abertas.
- [ ] 0.2 Registrar, com data, as respostas a P1, P2, P3, P4, P6 e P10, que bloqueiam as tarefas `[H]`. Verificação: idem; nenhuma tarefa da seção 5 começa sem as decisões e autorizações aplicáveis à rota e à etapa (ver decisão 1).
  - Estado em 29/11/2026: as seis respostas estão registradas em `design.md` com data e autor, mas a tarefa **permanece desmarcada**. Faltam partes das próprias perguntas: P2 (janela da captura, autorização datada por captura, e a conferência de que o backup online existe na edição/versão instalada — se não existir, a questão volta ao pesquisador), P4 (algoritmo, validade, local de guarda da primária e do certificado de revogação, quem pode assinar) e P10 (caminho do diretório, prazo de retenção, quem tem acesso). Nenhuma tarefa da seção 5 começa.
  - Atualização de 29/11/2026: o complemento de P1 (origem, host e runtime do contêiner) foi informado e está em `design.md`. P3 foi reavaliada e mantida em (c), com declaração obrigatória no recibo L0 e verificação do `snapshot_id` antes da assinatura. **Pendência nova:** o esquema de `recibo-l0.json` não tem campo nem validação para essas declarações, e a verificação do `snapshot_id` não está no código (ver P3 em `design.md`); o esquema não foi ampliado.

## 1. Contratos e recibos `[F]`

- [x] 1.1 Definir o esquema de `recibo-l0.json` e seu validador, sem tocar em `entrada_l1.py`. Verificação: testes com recibo completo, campo ausente, hash divergente, credencial ou caminho absoluto no recibo, e artefato que é link simbólico ou muda durante a leitura; todos os casos inválidos são recusados.
- [x] 1.2 Definir o esquema de `recibo-c2.json` com serialização canônica e a derivação `c2.id = "c2-" + SHA-256(recibo)`. Verificação: teste de que o identificador obedece ao padrão aceito pelo consumidor, de que dois recibos iguais geram o mesmo identificador e de que qualquer campo alterado o muda; teste de que o recibo não contém relógio, host, identificador de contêiner nem caminho.
- [x] 1.3 Definir `recibo-operacional.json`, separado, para relógio, host, operador, identificadores e caminhos. Verificação: teste de que nenhum de seus campos aparece nos arquivos comparados.
- [x] 1.4 Implementar o verificador de cadeia para terceiros (assinatura → envelope → recibo C2 → recibo L0 → SHA-256 de L0). Verificação: testes com cadeia íntegra e com cada elo trocado isoladamente; cada troca é detectada sem acesso a L0.

## 2. Emissor L1 `[F]`

- [x] 2.1 Reproduzir em teste a análise da decisão 5: exportar o mesmo grafo sintético duas vezes pelo caminho `origem` atual e demonstrar quais campos variam. Verificação: o teste falha no código atual pelos motivos descritos, ou a análise é corrigida em `design.md` antes de prosseguir.
- [x] 2.2 Acrescentar o caminho de emissão D3 do lado produtor (consultas determinísticas, `ambiente` de saída conforme o perfil, `data_utc` igual ao instante do recibo L0, host lógico fixo). Verificação: os testes existentes de retrato, exportação e Estágio 1 continuam passando sem alteração; `git diff` não toca `entrada_l1.py` nem `validacao_retrato.py`.
- [x] 2.3 Montar o envelope `l1.json` com exatamente as chaves do contrato. Verificação: teste que compara o conjunto de chaves com o aceito por `ler_l1` e recusa envelope acima de 64 KiB ou com chave extra.
- [x] 2.4 Implementar a etapa de assinatura separada da coleta: reconferência de hashes, exibição do que será atestado, assinatura binária destacada única, recusa de chave com fingerprint primário diferente do registrado. Verificação: testes com chaveiro descartável cobrindo chave primária, subchave, chave errada, modo texto, assinatura dupla e pacote alterado entre conferência e assinatura.
- [x] 2.5 Implementar a autoverificação: sucesso só depois de `ler_l1` aceitar o pacote. Verificação: teste de ponta a ponta no perfil `fixture` em que o pacote emitido é aceito pelo consumidor, e teste em que um pacote adulterado faz a emissão falhar.
- [x] 2.6 Implementar a recusa de perfil cruzado e a pré-conferência opcional da base D11. Verificação: testes de `d3` pedido sobre dado sintético, `fixture` pedido sobre entrada marcada como real, e base derivada diferente da esperada; todos recusam antes de assinar.
- [x] 2.7 Implementar o comparador de dois empacotamentos. Verificação: teste com dois processos em diretórios distintos sobre a mesma entrada sintética com hashes idênticos, e teste com divergência deliberada que bloqueia a assinatura.
- [x] 2.8 Cobrir a tabela de recusas da decisão 7 que não depende de servidor. Verificação: um teste por linha aplicável, conferindo ausência de pacote aceito, ausência de assinatura e diagnóstico sem valores de entrada.

## 3. Contêiner efêmero e fachada C2 `[R]`

- [x] 3.1 Escrever a definição do contêiner: imagem por digest, L0 montado somente leitura, volume de trabalho efêmero, banco declarado somente leitura, serviços auxiliares desligados, somente loopback. Verificação: revisão da definição contra a decisão 2 e teste estático de que não há `pull`, porta publicada nem rede além de loopback.
  - Feito em 29/11/2026: `cadeia_d3/conteiner.py` (`Definicao`, `validar_comando`, `CONFIGURACAO`); imagem `neo4j@sha256:3483f2c9b28f7b9a0114e7942a1df11ed2d40728ed0b4435254dfb8ef029e65b` (2026.10.1-enterprise). Teste estático em `tests/test_cadeia_d3_conteiner.py`, que roda em `tests.yml`. Runtime usado: Docker 29.10.1.
- [x] 3.2 Exercitar o ciclo completo com um banco fictício: restauração, checagem do store, abertura, coleta pela fachada, fechamento, destruição. Verificação: SHA-256 do artefato fictício igual antes e depois; nenhuma instância ou volume remanescente; formato do store e última transação iguais antes e depois.
  - Feito em 29/11/2026 com banco fictício (`cadeia_d3/ciclo.py`, `tests/test_cadeia_d3_conteiner_docker.py`). Rodou **só localmente**: o teste é pulado de forma explícita onde não há Docker ou as imagens. A ordem do ciclo e cada recusa também são cobertas com runtime simulado em `tests.yml`, o que não prova o comportamento do Neo4j.
- [x] 3.3 Verificar o leitor de menor privilégio e a sondagem de escrita contra o servidor fictício. Verificação: privilégios efetivos exatamente `ACCESS`, `MATCH`, `SHOW CONSTRAINT`; escrita recusada; resultado gravado no recibo C2.
  - Feito em 29/11/2026 contra o servidor fictício: privilégios efetivos lidos de `SHOW USER … PRIVILEGES`, sondagem recusada pelo servidor (`WriteOnReadOnlyAccessDatabase`), ambos no recibo C2. Rodou só localmente.
- [x] 3.4 Verificar o isolamento de rede. Verificação: dentro do ambiente da instância só existe `lo`; a tentativa com interface extra é recusada.
  - Feito em 29/11/2026: de dentro do contêiner só existe `lo`, sem rota e sem porta; contêiner de teste em rede interna própria é recusado por `conferir_ambiente`, e a definição com outra rede é recusada estaticamente. A fachada roda em namespace próprio só com `lo` (ver *Notas do Apply* em `design.md`). Rodou só localmente.
- [x] 3.5 Verificar os portões de store com fixtures nativas adulteradas (recuperação necessária, formato diferente). Verificação: cada caso interrompe a tentativa sem pacote.
  - Feito em 29/11/2026 com duas fixtures nativas: cópia de trabalho sem o checkpoint (o próprio Neo4j declara `recoveryRequired`) e banco criado em outro formato de store, apresentado com recibo que declara `block`. Formato ou última transação diferentes **entre antes e depois** não puderam ser produzidos nativamente; esses dois critérios são cobertos só com runtime simulado. Rodou só localmente.
- [x] 3.6 Empacotar duas vezes o mesmo artefato fictício em contêineres distintos. Verificação: hashes de envelope, manifesto, JSONL e recibo C2 idênticos, pelo comparador de 2.7.
  - Feito em 29/11/2026: dois ciclos em contêineres, volumes e diretórios distintos, sem divergência; o pacote resultante foi assinado com chave efêmera de fixture e aceito por `ler_l1`. Rodou só localmente.
- [ ] 3.7 Se P7 pedir, verificar se o servidor inicia com a cópia de trabalho fisicamente somente leitura. Verificação: resultado registrado em `design.md` como informação, sem mudar a decisão 2 por conta própria.
  - **Não executada.** A resposta a P7 (29/11/2026) foi (a) e não pediu esta verificação; a tarefa continua condicionada a pedido do pesquisador.
- [x] 3.8 Verificar em fixture nativa a compatibilidade de versão escolhida em P6 (mesma versão da origem ou mais nova). Verificação: ausência de migração no log do banco fictício criado na versão da origem; se não houver como criar essa fixture, registrar a lacuna.
  - Feito em 29/11/2026: banco fictício criado em Neo4j 2026.04.0 Enterprise (imagem local, contêiner novo sem rede) e aberto em 2026.10.1. Formato `block-block-1.1` e última transação iguais antes e depois; o log do banco `neo4j` não registra migração nem recuperação. Limite: a fixture tem poucos nós e foi criada pela imagem oficial, não pelo Neo4j Desktop da origem; ela não substitui o portão sobre o L0 real (tarefa 5.2). Rodou só localmente.

## 4. Runbook e registro do emissor

- [x] 4.1 `[F]` Escrever o runbook da cadeia em `docs/ops/`, com captura, contêiner, emissão, assinatura, verificação por terceiros, rotação e revogação da chave, e a lista de recusas. Verificação: revisão cruzada com a spec, requisito por requisito; nenhum comando com credencial, e nenhum segredo no texto.
  - Feito em 29/11/2026: `docs/ops/cadeia-d3-runbook.md`, com revisão cruzada na seção 10. O runbook traz marcadores `PENDENTE` onde depende de decisão em aberto (P2 janela, autorização e método; P4; P10; 4.2) e terá de ser revisto quando elas forem tomadas. Não há comando de captura nem de geração de chave.
  - **Lacuna registrada (`PENDENTE-P2-ARTEFATO`):** o ciclo restaura L0 que seja um dump (`neo4j-admin database load`). A resposta a P2 é backup online, cujo artefato tem outro formato e outro comando de restauração; esse caminho não foi implementado nem exercitado e tem de ser resolvido antes de 5.1 pela rota Avell.
  - Atualização de 01/12/2026 `[R]`: ensaio sintético A/B/C (`tests/test_cadeia_d3_ensaio_load_docker.py`, runbook seção 3.4, *Notas do Apply* em `design.md`). Comprovados, só para as imagens e digests fixados 2026.04.0 → 2026.10.1 e banco sintético: dump por `load --from-stdin` e backup full online por `load --from-stdin` e por `load --from-path`, com banco somente leitura, escrita recusada e conteúdo preservado. A lacuna fica **reduzida, não resolvida**: o ciclo completo com backup como L0, backup diferencial ou cadeia de backups e a origem real não foram exercitados; nenhum L1 foi emitido. Rodou só localmente, com aceite explícito da licença `evaluation`; no CI só rodam as verificações offline do harness.
- [ ] 4.2 `[H]` Registrar o fingerprint confiável e a chave pública conforme a resposta a P5. Verificação: feita pelo pesquisador; o fingerprint registrado confere com a segunda fonte indicada em P5.

## 5. Captura e emissão reais `[H]`

- [ ] 5.1 Capturar L0 pela rota Avell (P1/P2) ou pela alternativa da decisão 1 (novo dump só de `neo4j` de instância descartável, após conferir o SHA-256 do tar), com autorização datada para a operação, e emitir `recibo-l0.json`. Verificação: validador de 1.1 aceita o recibo; SHA-256 conferido por quem capturou e por quem recebe; instância de origem com as mesmas contagens antes e depois, conferidas pelo executor.
- [ ] 5.2 Executar a cadeia sobre o L0 real, sem assinar. Verificação: todos os portões da decisão 7 passam; C1–C12 passam; SHA-256 de L0 igual antes e depois.
  - Segue aberta: o ensaio sintético A/B/C de 01/12/2026 não usa L0 real nem passa pelo ciclo completo e não conta para esta tarefa.
- [ ] 5.3 Reempacotar o mesmo L0 em nova instância. Verificação: comparador de 2.7 sem divergência; qualquer diferença interrompe a seção.
- [ ] 5.4 Assinar o pacote com a chave do emissor, em passo executado pelo signatário definido em P4. Verificação: autoverificação de 2.5 no perfil `d3`, com a chave pública e o fingerprint registrados em 4.2 e a referência externa da base D11.
- [ ] 5.5 Guardar L0, pacote e recibos conforme P10. Verificação: nenhum desses arquivos no repositório; hashes anotados no registro de entrega.

## 6. Entrega às changes consumidoras

- [ ] 6.1 `[H]` Comunicar a disponibilidade do L1 `d3` verificado, com `l0.id`, `l0.sha256`, `snapshot_id`, hash do envelope e fingerprint, para que a tarefa 5.2 de `stage1-normative-degradation` possa ser autorizada. Verificação: os valores comunicados conferem com o pacote; esta change não executa 5.2 nem edita aquela change.
- [x] 6.2 Conforme a resposta a P9, registrar o que falta para as tarefas 3.1/3.2 de `stage2-controlled-retrieval-ablation`. Verificação: a lacuna do leitor real do Estágio 2 fica descrita com as invariantes do requisito de pacotes adicionais, sem editar aquela change.
- [ ] 6.3 `[F]` Conferir a entrega contra a spec, requisito por requisito, e rodar `openspec validate d3-provenance-chain-provisioning --strict`. Verificação: validação limpa e lista de requisitos com o teste ou a evidência correspondente.
- [ ] 6.4 Arquivar esta change logo após o primeiro L1 `d3` aceito pelo consumidor, encerrando a exceção ao teto de WIP. Verificação: a contagem de macro-changes ativas volta a respeitar o teto da D6.
