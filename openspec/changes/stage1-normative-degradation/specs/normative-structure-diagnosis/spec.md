# Spec Delta

## Purpose

Diagnosticar a estrutura das normas no Estágio 1 do Modelo 1, preservando o universo congelado, a proveniência D3 e a reprodução offline sem chamadas generativas.

## ADDED Requirements

### Requirement: Universo normativo auditável
O sistema SHALL usar norma como unidade de análise e aplicar D11/D13 e as regras congeladas de identidade/texto para fixar U_corpus utilizável e U_cmp. O perfil pré-registrado SHALL partir das 8.764 normas numéricas congeladas. O sistema SHALL registrar listas ordenadas, exclusões e denominadores sem substituir normas por perguntas de retrieval.

#### Scenario: Formação dos universos
- **WHEN** a entrada congelada é auditada
- **THEN** os prefixos `not-`, `pag-` e `grad-` ficam fora do universo e são contados
- **AND** texto igual à ementa é excluído de U_corpus e U_cmp com motivo D13
- **AND** são preservadas a contagem base 8.764, a contagem utilizável após filtros e a cobertura U_cmp/U_corpus utilizável
- **AND** identidade inválida, colisões e texto ausente permanecem auditáveis, sem flexibilizar as regras

#### Scenario: Base incompatível
- **WHEN** os identificadores do pacote não correspondem ao universo congelado esperado
- **THEN** a execução recusa a entrada com diagnóstico, sem aceitar outro retrato silenciosamente

### Requirement: Entrada pré-registrada exclusiva pelo fluxo D3
O sistema SHALL aceitar para execução pré-registrada somente pacotes L1 com assinatura GPG válida de emissor confiável e hashes íntegros, provenientes de dump L0 → contêiner efêmero RO + fachada C2. SHALL executar a análise offline sem conexão direta ou mutação da origem.

#### Scenario: Pacote autenticado
- **WHEN** o operador fornece L1 do fluxo D3
- **THEN** a assinatura, identidade do emissor contra a confiança configurada, hashes e vínculo com L0/C2 são verificados antes da análise
- **AND** a proveniência é registrada sem credenciais

#### Scenario: Entrada não confiável
- **WHEN** falta assinatura, ela é inválida, o emissor não é confiável ou algum hash diverge
- **THEN** a análise é recusada antes de produzir resultados empíricos
- **AND** não há fallback para credencial viva, pacote sintético ou consulta à origem

### Requirement: Entrada exploratória do backup de conveniência
O sistema SHALL expor entrada explícita para o ensaio de conveniência de 18/11/2026, ancorada no SHA-256 do tar fornecido pelo pesquisador. SHALL verificar confinamento, inventário, hashes, esquema, snapshot, contagens e congelados antes de analisar a materialização local. SHALL registrar a lista ordenada, a contagem e o SHA-256 da base D11 derivada e a proveniência do backup. SHALL rotular os artefatos como exploratórios.

#### Scenario: Entrada exploratória verificada
- **WHEN** o operador fornece o retrato local e fixa o hash do seu envelope fora do pacote
- **THEN** o diagnóstico conserva os filtros e parâmetros congelados e registra o universo derivado da cópia local
- **AND** a saída declara a natureza exploratória e a ausência de atestação D3

#### Scenario: Pacote divergente ou perfil incompatível
- **WHEN** divergem a identidade do backup, o envelope, o payload, os congelados ou a referência derivada
- **THEN** a execução é recusada antes da análise
- **AND** o pacote exploratório é recusado pelo leitor pré-registrado

### Requirement: Diagnóstico automático sem modelo generativo
O sistema SHALL produzir diagnóstico de composição e esparsidade normativa, partições textuais e estruturais e caracterização automática a $0 LLM. SHALL preservar parâmetros congelados e evidência rastreável sem inferir validade jurídica, efeito causal ou qualidade de retrieval.

#### Scenario: Execução normativa
- **WHEN** uma entrada L1 válida é processada
- **THEN** a saída contém auditoria, grafo elegível, universos, exclusões, partições quando viáveis e caracterização rastreável
- **AND** nenhuma chamada a modelo generativo ou serviço de embeddings é realizada
- **AND** vínculos são rotulados como hipóteses automáticas sem julgamento humano

### Requirement: Inconclusão antes de métricas não informativas
O sistema SHALL aplicar D5 antes de calcular ARI/NMI: |U_cmp| < 30, menos de 10 arestas simples elegíveis ou partição degenerada tornam o resultado principal inconclusivo, sem ARI/NMI numéricos. Comparações SHALL exigir conjuntos idênticos de identificadores.

#### Scenario: Limiares insuficientes
- **WHEN** U_cmp tem 29 normas ou o grafo tem 9 arestas simples elegíveis
- **THEN** o resultado principal é inconclusivo com motivo e ARI/NMI ausentes ou nulos, nunca zero substituto

#### Scenario: Degenerescência
- **WHEN** uma partição é vazia, constante ou inteiramente unitária, ou não existe k avaliável
- **THEN** nenhum ARI/NMI é produzido e o resultado principal é inconclusivo
- **AND** grafo sem arestas tem modularidade nula, não zero

#### Scenario: Comparação válida
- **WHEN** os limiares são satisfeitos e ambas as partições são informativas no mesmo U_cmp
- **THEN** ARI e NMI são acompanhados de cobertura, número de grupos e advertência de granularidade
- **AND** conjuntos diferentes são recusados, não alinhados por posição

### Requirement: Nulo por permutação com tamanhos preservados
Quando D5 é satisfeito, o sistema SHALL calcular um nulo por permutação de rótulos (1.000 permutações, seed 42, mesmo U_cmp, tamanhos preservados). SHALL emitir de forma determinística `P2,5`, `P50` (mediana) e `P97,5` de ARI e NMI, o método de percentil fixado, a posição observada e a fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`), sem valor-p, no bundle com hash.

#### Scenario: Nulo calculado em comparação válida
- **WHEN** D5 é satisfeito e ambas as partições são informativas no mesmo U_cmp
- **THEN** os rótulos da partição textual são permutados 1.000 vezes, com gerador determinístico de seed 42, sobre os IDs de U_cmp em ordem estável, mantendo fixa a partição de comunidades e os tamanhos dos grupos
- **AND** cada permutação usa as mesmas funções de ARI e NMI da comparação observada
- **AND** o produto registra de forma determinística os valores nulos, `P2,5`, `P50` (mediana) e `P97,5` de ARI e NMI, o método de percentil fixado, a posição dos valores observados e a fração de comunidades Louvain de tamanho 2 (`frac_comunidades_tam2`), sem valor-p

#### Scenario: Estado D5 inconclusivo
- **WHEN** o resultado principal é inconclusivo pelo D5 (limiares insuficientes ou partição degenerada)
- **THEN** o nulo por permutação não é calculado e o produto registra sua ausência com o mesmo motivo D5, nunca valores substitutos

#### Scenario: Reprodutibilidade do nulo
- **WHEN** a mesma entrada validada, configuração e ambiente fixado são reprocessados
- **THEN** o produto do nulo tem SHA-256 idêntico entre os reensaios e consta do manifesto com seed, número de permutações, gerador e versão

### Requirement: Concordância entre extratores, descritiva
O sistema SHALL reportar `concordancia_extratores = (i) / ((i) + (iii))` entre os registros de `relacoes.derivar_registros` e as arestas `ALTERA`/`REVOGA` do grafo induzido **só de forma descritiva**, sem limiar nem regra de decisão, e SHALL declarar a fonte comum dos dois extratores como ameaça à validade.

#### Scenario: Concordância reportada sem decisão
- **WHEN** as contagens (i), (ii) e (iii) da H1.1 são produzidas
- **THEN** o produto registra `concordancia_extratores` com numerador (i, derivado e presente) e denominador ((i) + (iii), em que (iii) é presente e não derivado), ou a marca de indefinida quando (i) + (iii) = 0
- **AND** nenhum valor de `concordancia_extratores` é usado para favorecer a esparsidade real em relação ao artefato de extração: sem revisão humana, esse contraste fica indeterminado
- **AND** o relatório declara a fonte comum como ameaça à validade: as arestas do grafo (`src/enrich/patterns.py`) e o extrator do estudo (`src/normative_cluster/detectores.py`) são ambos regex sobre o mesmo texto, de modo que a razão mede concordância entre extratores, e não recall, e erros correlacionados a inflam

### Requirement: Reensaio com identidade de bytes
O sistema SHALL produzir os mesmos hashes de todas as saídas determinísticas em duas execuções sobre a mesma entrada validada, configuração e ambiente fixado. SHALL emitir manifesto com versões, parâmetros, hashes de entradas, congelados e saídas; metadados variáveis de auditoria SHALL ficar separados dos produtos determinísticos.

#### Scenario: Dois reensaios independentes
- **WHEN** a mesma entrada validada é processada duas vezes em diretórios distintos no ambiente fixado
- **THEN** cada produto e o manifesto determinístico têm SHA-256 idêntico, sem tolerância numérica ou equivalência apenas de rótulos
- **AND** o manifesto registra regras ativas v2, referência histórica v1, stopwords, léxico, versão do código e dependências
- **AND** datas de execução e caminhos locais não alteram esses bytes

#### Scenario: Divergência ou congelado alterado
- **WHEN** um hash de saída diverge entre reensaios ou um congelado difere da referência
- **THEN** o aceite de reprodutibilidade falha com diagnóstico, sem reescrever congelados ou mascarar divergências

### Requirement: Fronteira científica do Estágio 1
O sistema SHALL manter fora deste estágio as 54 perguntas in_scope, ablação de retrieval por tema, sorteio 2.7, julgamentos 2.8/2.9 e publicação em quarentena. SHALL registrar a decisão de 27/11/2026 e não tratar conclusão técnica como autorização de publicação ou retomada integral da Frente B.

#### Scenario: Entrega do diagnóstico
- **WHEN** o relatório do Estágio 1 é emitido
- **THEN** declara que #456 não é este estágio (Open Question 7: não) e reserva as 54 perguntas à avaliação de retrieval em estágio não especificado (Open Question 3)
- **AND** não sorteia, não simula julgamentos, não decide D10 e não publica o artigo

### Requirement: Vetorização mascarada contra circularidade
Quando D5 é satisfeito, o sistema SHALL refazer TF-IDF + k-means com os parâmetros congelados sobre texto mascarado, sem as janelas de menção de alteração ou revogação identificadas pelo detector do estudo, aceitas ou não, nem os resíduos de âncora HTML/link associados. SHALL comparar essa partição com a mesma partição de comunidades no mesmo U_cmp, com nulo próprio (1.000 permutações, seed 42, tamanhos preservados), sem valor-p, no bundle com hash.

#### Scenario: Comparação mascarada
- **WHEN** D5 é satisfeito e a análise sem máscara produziu ARI e NMI
- **THEN** as janelas de menção de alteração/revogação são removidas de todos os documentos de U_corpus antes de um novo fit
- **AND** a comparação usa o mesmo U_cmp e a mesma partição de comunidades da análise sem máscara
- **AND** o produto registra ARI e NMI mascarados, `P2,5`, `P50` e `P97,5` do nulo mascarado e a definição da máscara, sem valor-p

#### Scenario: Máscara inviabiliza a comparação
- **WHEN** D5 deixa de ser satisfeito após a máscara ou uma norma de U_cmp fica com vetor zero
- **THEN** o produto mascarado registra estado indeterminado com o motivo, sem valores substitutos
- **AND** os produtos da análise sem máscara permanecem inalterados

### Requirement: Nulo estratificado por tipo e década
Quando D5 é satisfeito, o sistema SHALL calcular um nulo por permutação estratificado, permutando os rótulos textuais apenas dentro de estratos tipo da norma × década, com tipo e ano da identidade do cabeçalho auditada, 1.000 permutações e seed 42, mantendo fixos os estratos unitários. SHALL emitir os percentis de ARI e NMI e a fração de normas de U_cmp em estratos de tamanho ≥ 2, sem valor-p, no bundle com hash.

#### Scenario: Nulo estratificado calculado
- **WHEN** D5 é satisfeito e ambas as partições são informativas no mesmo U_cmp
- **THEN** cada permutação troca rótulos textuais somente entre normas do mesmo estrato, com a partição de comunidades fixa
- **AND** o produto registra `P2,5`, `P50` e `P97,5` de ARI e NMI, a posição dos valores observados e a fração de normas em estratos de tamanho ≥ 2

#### Scenario: Estratos quase degenerados
- **WHEN** menos de 50% das normas de U_cmp estão em estratos de tamanho ≥ 2
- **THEN** o produto registra estado indeterminado e declara a fração

### Requirement: Evidência bilateral e consistência temporal, descritivas
O sistema SHALL classificar a evidência dos pares derivados e ausentes do grafo em bilateral, só ativa ou só passiva, e SHALL reportar as contagens, `frac_bilateral` e a comparação de `bilateral_ausente` com (i) + (iii). SHALL reportar a contagem de violações de consistência temporal nas arestas e nos pares bilaterais, sem limiar, e SHALL declarar que os dois textos passam pela mesma família de regex.

#### Scenario: Classificação da evidência
- **WHEN** as contagens (i), (ii) e (iii) da H1.1 são produzidas
- **THEN** um par ausente é bilateral somente quando há voz ativa no texto da norma alteradora/revogadora e anotação passiva no texto da alterada/revogada, em documentos distintos, para o mesmo par dirigido e tipo
- **AND** as contagens fecham em (ii) e os pares ausentes não são acrescentados ao grafo
- **AND** o produto declara que a evidência bilateral reduz, mas não elimina, a fonte comum dos extratores

#### Scenario: Consistência temporal
- **WHEN** as arestas do grafo e os pares bilaterais têm ano de cabeçalho nos dois extremos
- **THEN** o produto conta os casos em que a alteradora/revogadora é anterior à alterada/revogada
- **AND** a contagem é descritiva, sem limiar nem papel de decisão
