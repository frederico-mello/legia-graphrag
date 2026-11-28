# Tasks

Plano de implementação **futura** do marco único Estágio 1 do Modelo 1, conforme decisão do pesquisador de **27/11/2026**. Nenhuma tarefa abaixo foi executada nesta sessão de Propose. Referências: `design.md` e `specs/normative-structure-diagnosis/spec.md`.

Dependências: 1 → 2 → 3 → 4 → 5. Pacotes D3 disponíveis/autorizados são pré-condição somente da execução empírica em 5.2; sua ausência não impede preparar/testar a integração offline. Não provisionar Neo4j, acessar origem ou executar o estudo para preencher checkboxes.

## 1. Fronteira L1 autenticada e congelados

- [ ] 1.1 Integrar verificação GPG de L1, confiança explícita no fingerprint do emissor, hashes e proveniência L0/C2 antes da materialização; verificar com fixtures offline assinadas, assinatura ausente/inválida, chave não confiável e payload adulterado, provando recusa antes da análise e ausência de conexão/fallback à origem.
- [ ] 1.2 Adaptar materialização L1 ao contrato existente de `contrato.py`/`exportacao.py`, sem reutilizar leitores sintéticos como empíricos; verificar schemas, snapshot, consistência e equivalência das entradas de API em fixtures, mantendo as recusas sintéticas existentes e documentando o contrato do adaptador na change.
- [ ] 1.3 Integrar guardas de `congelamento.py`, stopwords e léxico sem emitir novas versões; verificar hashes v1 histórica/v2 ativa e testar recusa de cópia ausente/divergente, sem fallback nem alteração dos bytes, registrando as referências no manifesto.

## 2. Auditoria e grafo normativo reutilizados

- [ ] 2.1 Compor `auditoria.py`, `identidade.py` e `texto.py` sobre entrada L1 validada; verificar por fixtures listas ordenadas, D11/D13, colisões, texto ausente e contagens fechadas, distinguindo base 8.764 de U_corpus utilizável e documentando os denominadores da saída.
- [ ] 2.2 Compor `relacoes.py`, extrator/léxico e `grafo.construir_grafo_induzido` sem reimplementar elegibilidade; verificar fixtures de `ALTERA`/`REVOGA`, evidência ausente, extremos fora do universo, autorrelações e duplicatas, provando grafo simples sem pesos e contagem D5 por aresta simples.

## 3. Texto, partições e inconclusão

- [ ] 3.1 Reutilizar `vetorizacao.py` e a serialização CSR de `preparacao_vetores.py` para um fit no corpus utilizável e seleção de U_cmp pós-zero sem refit; verificar parâmetros de `parametros.py`, stopwords, exclusão de vetores zero de ambas as partições e mapas ID→linha em fixtures, documentando a população de fit.
- [ ] 3.2 Compor `agrupamento.py`, `comunidades.py` e `comparacao.py`, mantendo seeds/parâmetros e seleção k por silhouette sem ARI/NMI; verificar casos limítrofes n=29/30 e arestas=9/10, partições vazias/constantes/unitárias, ausência de k válido e conjuntos de IDs distintos. Provar que D5 impede ARI/NMI e que modularidade sem arestas é nula; documentar estados e motivos.
- [ ] 3.3 Reutilizar `caracterizacao.py` para relatório automático por norma, com cobertura, grupos, granularidade antes de métricas e casos rastreáveis; verificar snapshots de saída informativa e inconclusiva, campos indisponíveis e rótulo de hipótese automática, sem julgamento humano ou inferência jurídica.

- [ ] 3.4 Implementar o nulo por permutação (1.000 permutações, seed 42, tamanhos preservados, mesmo U_cmp, partição Louvain fixa) reutilizando as funções de ARI/NMI de `comparacao.py`; verificar em fixtures que tamanhos e IDs são preservados, que o nulo não é calculado nos estados D5 inconclusivos, que `P2,5`/`P50`/`P97,5`, o método de percentil fixado, a posição observada e a fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`) são emitidos sem valor-p e que o produto determinístico entra no bundle com hash idêntico entre reensaios.

## 4. Bundle determinístico e manifesto

- [ ] 4.1 Separar produtos/manifesto determinísticos dos recibos com relógio, exec-id local e caminhos; reutilizar serialização/hashes de `diretorio.py` e `contrato.py`. Verificar testes de ordem de entrada, diretórios distintos e relógios diferentes com hashes idênticos, incluindo manifesto sem hash autorreferente; documentar lista de produtos comparáveis e recibo excluído por contrato.
- [ ] 4.2 Registrar SHA do código, versões efetivas via `versoes.py`, parâmetros, ambiente numérico/BLAS/threads, hashes L0/L1/assinaturas e congelados/stopwords/léxico/saídas; verificar manifesto completo e recusa de referência divergente, sem segredo, fixando o ambiente do reensaio e documentando como reproduzi-lo.
- [ ] 4.3 Provar $0 LLM e ausência de rede no caminho analítico offline; verificar por testes com sentinelas que nenhuma chamada generativa, embedding remoto, driver da origem ou projeção GDS é alcançada, preservando testes anteriores do pacote.

## 5. Aceite integrado do marco

- [ ] 5.1 Executar dois reensaios integrados offline em processos e diretórios distintos com os mesmos pacotes de teste/configuração/ambiente fixado; entregar comparação SHA-256 de cada produto e manifesto, falhando em qualquer diferença sem tolerância, e testar detecção deliberada de divergência.
- [ ] 5.2 Somente após disponibilização autorizada de L1 D3 válido, executar o diagnóstico empírico e seu reensaio sem acesso à origem; entregar manifesto, auditoria, universos/exclusões, grafo, produtos analíticos disponíveis, recibos e prova de igualdade de hashes. Se L1 faltar, registrar bloqueio e manter esta tarefa aberta; se D5 falhar, entregar inconclusão com motivo, não métricas parciais.
- [ ] 5.3 Conferir a entrega integrada contra a spec: norma como unidade, base congelada, cobertura, histórico da Frente B datado e distinguido de resultados reexecutados, Open Question 7 respondida “não” e Open Question 3 reservada; verificar ausência de 54 perguntas, sorteio 2.7, julgamentos 2.8/2.9, resolução de D10, provisionamento descartável, alteração de congelados e publicação em quarentena.

## Workflow follow-up

- Esta sessão entrega somente os artifacts, `openspec validate stage1-normative-degradation --strict`, commits e PR documental autorizada após #467; aguardar `tests.yml` e reportar, sem merge. Não executar este checklist agora.
- Futuro Apply depende de autorização própria e mantém a governança do repositório. Planejamento completo não significa estudo executado, Frente B retomada ou artigo liberado.
