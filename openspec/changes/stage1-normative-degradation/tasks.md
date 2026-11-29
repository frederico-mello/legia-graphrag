# Tasks

Implementação do marco único Estágio 1 do Modelo 1, conforme decisão do pesquisador de **27/11/2026**. O Apply valida a integração com fixtures assinadas. Referências: `design.md` e `specs/normative-structure-diagnosis/spec.md`.

Dependências: 1 → 2 → 3 → 4 → 5. Pacotes D3 disponíveis/autorizados são pré-condição somente da execução empírica em 5.2; sua ausência não impede preparar/testar a integração offline. Não provisionar Neo4j, acessar origem ou executar o estudo para preencher checkboxes.

## 1. Fronteira L1 autenticada e congelados

- [x] 1.1 Integrar verificação GPG de L1, confiança explícita no fingerprint do emissor, hashes e proveniência L0/C2 antes da materialização; verificar com fixtures offline assinadas, assinatura ausente/inválida, chave não confiável e payload adulterado, provando recusa antes da análise e ausência de conexão/fallback à origem.
- [x] 1.2 Adaptar materialização L1 ao contrato existente de `contrato.py`/`exportacao.py`, sem reutilizar leitores sintéticos como empíricos; verificar schemas, snapshot, consistência e equivalência das entradas de API em fixtures, mantendo as recusas sintéticas existentes e documentando o contrato do adaptador na change.
- [x] 1.3 Integrar guardas de `congelamento.py`, stopwords e léxico sem emitir novas versões; verificar hashes v1 histórica/v2 ativa e testar recusa de cópia ausente/divergente, sem fallback nem alteração dos bytes, registrando as referências no manifesto.

## 2. Auditoria e grafo normativo reutilizados

- [x] 2.1 Compor `auditoria.py`, `identidade.py` e `texto.py` sobre entrada L1 validada; verificar por fixtures listas ordenadas, D11/D13, colisões, texto ausente e contagens fechadas, distinguindo base 8.764 de U_corpus utilizável e documentando os denominadores da saída.
- [x] 2.2 Compor `relacoes.py`, extrator/léxico e `grafo.construir_grafo_induzido` sem reimplementar elegibilidade; verificar fixtures de `ALTERA`/`REVOGA`, evidência ausente, extremos fora do universo, autorrelações e duplicatas, provando grafo simples sem pesos e contagem D5 por aresta simples.

## 3. Texto, partições e inconclusão

- [x] 3.1 Reutilizar `vetorizacao.py` e a serialização CSR de `preparacao_vetores.py` para um fit no corpus utilizável e seleção de U_cmp pós-zero sem refit; verificar parâmetros de `parametros.py`, stopwords, exclusão de vetores zero de ambas as partições e mapas ID→linha em fixtures, documentando a população de fit.
- [x] 3.2 Compor `agrupamento.py`, `comunidades.py` e `comparacao.py`, mantendo seeds/parâmetros e seleção k por silhouette sem ARI/NMI; verificar casos limítrofes n=29/30 e arestas=9/10, partições vazias/constantes/unitárias, ausência de k válido e conjuntos de IDs distintos. Provar que D5 impede ARI/NMI e que modularidade sem arestas é nula; documentar estados e motivos.
- [x] 3.3 Reutilizar `caracterizacao.py` para relatório automático por norma, com cobertura, grupos, granularidade antes de métricas e casos rastreáveis; verificar snapshots de saída informativa e inconclusiva, campos indisponíveis e rótulo de hipótese automática, sem julgamento humano ou inferência jurídica.

- [x] 3.4 Implementar o nulo por permutação (1.000 permutações, seed 42, tamanhos preservados, mesmo U_cmp, partição Louvain fixa) reutilizando as funções de ARI/NMI de `comparacao.py`; verificar em fixtures que tamanhos e IDs são preservados, que o nulo não é calculado nos estados D5 inconclusivos, que `P2,5`/`P50`/`P97,5`, o método de percentil fixado, a posição observada e a fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`) são emitidos sem valor-p e que o produto determinístico entra no bundle com hash idêntico entre reensaios.

## 4. Bundle determinístico e manifesto

- [x] 4.1 Separar produtos/manifesto determinísticos dos recibos com relógio, exec-id local e caminhos; reutilizar serialização/hashes de `diretorio.py` e `contrato.py`. Verificar testes de ordem de entrada, diretórios distintos e relógios diferentes com hashes idênticos, incluindo manifesto sem hash autorreferente; documentar lista de produtos comparáveis e recibo excluído por contrato.
- [x] 4.2 Registrar SHA do código, versões efetivas via `versoes.py`, parâmetros, ambiente numérico/BLAS/threads, hashes L0/L1/assinaturas e congelados/stopwords/léxico/saídas; verificar manifesto completo e recusa de referência divergente, sem segredo, fixando o ambiente do reensaio e documentando como reproduzi-lo.
- [x] 4.3 Provar $0 LLM e ausência de rede no caminho analítico offline; verificar por testes com sentinelas que nenhuma chamada generativa, embedding remoto, driver da origem ou projeção GDS é alcançada, preservando testes anteriores do pacote.

## 5. Aceite integrado do marco

- [x] 5.1 Executar dois reensaios integrados offline em processos e diretórios distintos com os mesmos pacotes de teste/configuração/ambiente fixado; entregar comparação SHA-256 de cada produto e manifesto, falhando em qualquer diferença sem tolerância, e testar detecção deliberada de divergência.
- [ ] 5.2 Somente após disponibilização autorizada de L1 D3 válido, executar o diagnóstico empírico e seu reensaio sem acesso à origem; entregar manifesto, auditoria, universos/exclusões, grafo, produtos analíticos disponíveis, recibos e prova de igualdade de hashes. Se L1 faltar, registrar bloqueio e manter esta tarefa aberta; se D5 falhar, entregar inconclusão com motivo, não métricas parciais.
- [x] 5.3 Conferir a entrega integrada contra a spec: norma como unidade, base congelada, cobertura, histórico da Frente B datado e distinguido de resultados reexecutados, Open Question 7 respondida “não” e Open Question 3 reservada; verificar ausência de 54 perguntas, sorteio 2.7, julgamentos 2.8/2.9, resolução de D10, provisionamento descartável, alteração de congelados e publicação em quarentena.

A tarefa 5.2 segue pendente até confirmação do L1 específico, autorização expressa e verificação D3.

## 6. Preparação local do ensaio exploratório RQ1

- [x] 6.1 Registrar o desvio antes de resultados e explicitar o backup de conveniência, sua proveniência e seus limites.
- [x] 6.2 Preparar a cópia seletiva e o perfil exploratório, conferindo integridade, segregação do D3 e reensaio com fixtures.
- [x] 6.3 Confirmar a materialização com a instância Neo4j Enterprise descartável depois do aceite da licença pelo pesquisador. O roteiro local para execução pelo pesquisador está em `ensaio-exploratorio-rq1.md`.

## 7. Correção pós-exploratória de direção

- [x] 7.1 Registrar o desvio aprovado em commit próprio antes do código.
- [x] 7.2 Portar a normalização histórica para o fluxo compartilhado e incluir seu produto determinístico no bundle.
- [x] 7.3 Validar com fixtures e documentar a nova rodada para o pesquisador.

## 8. Análises do desvio de 29/11/2026 (pré-requisito da 5.2)

Grupo aberto pelo desvio registrado em `design.md` (“Desvio: o retrato D3 tem o mesmo conteúdo do ensaio exploratório”) e no pré-registro (seção 7, 2026-11-29). Implementação e validação **somente em fixtures**, sem ler o retrato D3 nem os bundles exploratórios. **A tarefa 5.2 passa a depender de 8.1–8.4**: ela só é executada depois de as quatro estarem concluídas e mescladas.

- [ ] 8.1 Implementar a vetorização mascarada (H1.2, rival (d)): remover de todo documento de U_corpus as janelas em que o detector do estudo identifica menção de alteração/revogação, aceitas ou não, e os resíduos de âncora HTML/link associados; refazer TF-IDF + k-means com os parâmetros congelados e comparar com a mesma partição Louvain no mesmo U_cmp, com nulo próprio (1.000 permutações, seed 42, tamanhos preservados). Fixar em fixtures a definição operacional da máscara e registrá-la com hash no manifesto. Verificar em fixtures: janelas aceitas e recusadas removidas; texto fora das janelas intacto; texto não mascarado e produtos existentes com bytes inalterados; U_cmp e partição Louvain idênticos aos da análise sem máscara; estado indeterminado quando D5 falha após a máscara ou quando uma norma de U_cmp vira vetor zero; produto no bundle com hash idêntico entre reensaios.
- [ ] 8.2 Implementar o nulo estratificado (H1.2, rival (e)): permutar os rótulos textuais apenas dentro de estratos tipo × década, com tipo e ano da identidade do cabeçalho auditada, 1.000 permutações, seed 42, estratos unitários fixos, e emitir `P2,5`/`P50`/`P97,5` e a fração de normas de U_cmp em estratos de tamanho ≥ 2. Verificar em fixtures: nenhum rótulo sai do seu estrato; tamanhos dos grupos e IDs preservados; estrato unitário fixo; estado indeterminado, com a fração declarada, abaixo de 50%; ausência de valor-p; hash idêntico entre reensaios.
- [ ] 8.3 Implementar a classificação de evidência dos pares “derivado e ausente” (H1.1): bilateral (voz ativa no texto da alteradora/revogadora e anotação passiva no texto da alterada/revogada, em documentos distintos, mesmo par dirigido e tipo), só ativa e só passiva, com `frac_bilateral` e a comparação `bilateral_ausente ≥ (i) + (iii)`. Verificar em fixtures: um caso de cada classe; par com evidências no mesmo documento, de direções opostas ou de tipos diferentes não contado como bilateral; contagens fechando em (ii); pares ausentes não acrescentados ao grafo; ameaça da fonte comum declarada no produto.
- [ ] 8.4 Implementar a consistência temporal descritiva: contar, nas arestas do grafo e nos pares bilaterais, os casos em que a alteradora/revogadora é anterior à alterada/revogada pelo ano do cabeçalho auditado. Verificar em fixtures: violação contada, ordem correta e anos iguais não contados; contagem sem limiar nem papel de decisão; produto no bundle com hash idêntico entre reensaios.
- [ ] 8.5 Incluir os produtos de 8.1–8.4 no inventário do bundle, no manifesto e no relatório, com o enquadramento por rival do pré-registro (conjunção dos itens 1 e 2 para o rival (a) e resultado pelo critério original rotulado como já observado). Verificar por teste de reensaio em processos distintos, por snapshot do relatório em fixture e pela suíte completa sem regressão.
