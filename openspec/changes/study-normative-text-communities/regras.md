# Regras operacionais do estudo

Documento versionado que fixa os critérios operacionais do fluxo antes de qualquer sorteio, vetorização ou execução empírica. Complementa `design.md` e `specs/normative-cluster-comparison/spec.md`: onde houver conflito, este documento prevalece, porque contém os critérios testáveis.

Status: versão 1 congelada em 08/11/2026, com as decisões D1 a D5 e D7 confirmadas pela pessoa pesquisadora. A opção de D6 está escolhida, mas o provisionamento da credencial de leitura continua pendente do usuário, sem data confirmada, e é pré-condição bloqueante da primeira leitura da base. A tabela em `## 12. Decisões de produto e estado` traz o estado de cada uma.

## 1. Identidade do documento

- Versão do documento: `regras-v1`, com hash sha256 do arquivo registrado no manifesto de cada execução.
- Regras, léxico e parâmetros são congelados **antes** do primeiro sorteio e antes de qualquer execução empírica. Alteração posterior exige nova versão do documento e nova execução; não se reescreve resultado anterior.
- O que aqui está escrito não pode ser escolhido em função de resultado observado (ARI, NMI, número de comunidades). Escolha posterior aos resultados é violação do plano e deve ser registrada como tal.

## 2. Universo e pergunta

- **Universo bruto (`U_corpus`)**: todas as normas do retrato com identidade válida (seção 4) e texto utilizável (seção 6), independentemente de terem ou não relação.
- **Universo de comparação (`U_cmp`)**: subconjunto de `U_corpus` com ao menos uma aresta elegível (seção 3) depois da auditoria.
- ARI, NMI, tabela de contingência, modularidade e a comparação textual são calculados **somente** sobre `U_cmp`. Agrupamento textual sobre `U_corpus` é opcional, rotulado como exploratório, sem ARI, sem NMI e sem número de comunidades.
- Toda saída declara `|U_corpus|`, `|U_cmp|`, `arestas elegíveis` e a **cobertura** `|U_cmp| / |U_corpus|` em porcentagem, junto de ARI e NMI.
- Pergunta declarada, na forma exata usada em relatório e apresentação: "Entre as normas auditadas da UNESP ligadas por relações normativas elegíveis, até que ponto o agrupamento textual de seus textos coincide com as comunidades formadas por essas relações?".
- Limiar de viabilidade: `|U_cmp| < 30` ou arestas elegíveis `< 10` produz estado **inconclusivo**: sem ARI, sem NMI, sem comparação entre partições. O diagnóstico é registrado e a decisão humana é solicitada. O fluxo não troca a pergunta e não reporta métrica parcial como principal.

## 3. Tipos de relação elegíveis

- Elegíveis no primeiro marco: `ALTERA` e `REVOGA`, com origem e destino entre normas, direção preservada e destino resolvido conforme a seção 4.
- Não elegíveis no primeiro marco, com motivo:
  - `REGULAMENTA`: no esquema vigente (`docs/graph-schema.md:32` e `:142`, `src/semantic/regulamenta.py:15-25`) é relação Norma-Tema criada por ocorrência textual. Não existe extrator Norma-Norma de regulamentação, portanto não há aresta normativa de regulamentação a eleger. Declarar regulamentação como tipo prioritário sem extrator é inconsistente; fica fora do marco até existir especificação de extração.
  - `SUPERSEEDS`: substituição sem operação verificável. O padrão "dispõe sobre" (`src/enrich/patterns.py:77-79`) não prova relação normativa.
  - `RELATED_TO`, `APLICA_A`: sem semântica normativa definida.
  - Norma-Tema por ocorrência textual, similaridade ou órgão: associação temática, nunca vínculo normativo.
- **Autorrelação**: sempre auditada em sua totalidade e sempre **excluída** do grafo do estudo. Autorrelação não relaciona duas normas distintas e distorce modularidade, Louvain e ARI. O resultado da inspeção é registrado e a contagem é reportada; não entra como aresta.
- O filtro de elegibilidade considera **tipo e rótulo do alvo**: só entrarelationamento cujo alvo tem rótulo `Norma`. Assim, Norma-Tema nunca entra no arquivo de relações normativas.
- Inventário completo de tipos (contagem por tipo no retrato) é gravado antes do sorteio, incluindo os tipos não elegíveis, para que os estratos e denominadores sejam auditáveis.

## 4. Identidade e resolução de referências

- **Identidade da norma alvo**: extraída do **cabeçalho do chunk 0** (`split = 0`), por posição no texto, e não pela ordem dos padrões de `parse_citations`. O cabeçalho é o trecho que nomeia a própria norma no início do texto.
- Se o cabeçalho não for reconhecível, a identidade é ausente: a norma é excluída de `U_corpus` e o motivo é registrado na auditoria.
- **Chave canônica**: tripla `(tipo normalizado, número normalizado, ano de 4 dígitos)`.
  - Tipo normalizado por lista fechada: `lei`, `lei_complementar`, `decreto`, `deliberacao`, `resolucao`, `portaria`, `instrucao_normativa`.
  - Número normalizado: remove separador de milhar e zeros à esquerda não significativos. `10.261` e `10261` produzem a mesma chave `10261`.
  - Ano: ausente na referência significa **não resolvida**. Nunca converter ano ausente em 2000.
- **Órgão** é registrado quando disponível, mas não participa da chave: a documentação descreve o campo como UNESP e variantes (`docs/graph-schema.md:55`), que não discriminam.
- **Colisão de chave**: se duas ou mais normas compartilham a mesma chave canônica, todas ficam como candidatas ambíguas, sem resolução, e nenhuma aresta é criada. Não se resolve "mantendo a primeira identidade" (`src/enrich/norms.py:123-130`).
- **Fallback canônico vetado**: número cru aceito como identificador (`src/enrich/norms.py:186-188`) não é usado no fluxo novo. "Lei 74" sem ano não liga a um nó de id `74`.
- **Identificadores não canônicos**: o formato `X/AAAA` aparece em `docs/graph-schema.md:52` e foi tratado como fantasma em `data/eval/graph_integrity.md`, com registro de nós fantasma em `data/eval/graph_state_post_restore.md:26`. Ids nesse formato não resolvem referência e são registrados na auditoria como padrão não canônico.
- **Extrator de referência**: o fluxo novo usa `parse_citations` (`src/evaluation/metrics.py`) para obter a chave canônica, porque é a única rotina testada com tipos canônicos, e **corrige** os defeitos da seção 5 no fluxo derivado. Reuso de código não implica correção: os defeitos (a) a (f) da seção 5 são exatamente os casos que o extrator erra.
- A concatenação de ementa, `full_text` e chunks usada em `src/enrich/norms.py:273` não é reutilizada: a origem de cada menção se perderia. A aplicação de regex é **campo a campo**, e a proveniência registra o campo e a posição.

## 5. Escopo do marco mínimo: defeitos corrigidos e não suportados

Defeitos verificados por leitura de código e por execução literal, sem tocar em dados:

### Corrigidos no fluxo derivado

| ID | Defeito | Origem | Correção no fluxo novo |
|---|---|---|---|
| (a) | Número com e sem separador de milhar não casa: `Lei 10261/1968` contra cabeçalho `LEI Nº 10.261, DE 1968` | `src/evaluation/metrics.py:89-92` | Normalização de número da seção 4 |
| (b) | Auto-identidade pela primeira citação: `cits[0]` do chunk 0 pode ser a norma citada, não o cabeçalho | `src/enrich/norms.py:115-120`, `src/evaluation/metrics.py:125-150` | Identidade por cabeçalho do chunk 0 |
| (c) | Ano ausente vira 2000 | `src/evaluation/metrics.py:71-78` e `:132` | Ano ausente deixa a referência não resolvida |
| (d) | Colisão retém a primeira identidade | `src/enrich/norms.py:123-130` | Colisão vira candidata ambígua |
| (e) | Fallback canônico liga "Lei 74" a id `74` | `src/enrich/norms.py:186-188` | Fallback vetado |
| (f) | Instrução Normativa nunca resolve: extração devolve `('Instrução Normativa', '5/2010')` e `parse_citations` não tem tipo canônico | `src/enrich/patterns.py:13`, `src/evaluation/metrics.py:24` | Registrada como não resolvida e contada; sem extrator novo no marco |

### Fora do marco, declarados como não suportados

- **Dispositivo** e escopo da revogação parcial: o extrator atual captura apenas tipo e número (`src/enrich/patterns.py:15-65`), sem ano, dispositivo ou alcance. Nenhuma aresta do estudo afirma revogação integral quando o texto indica revogação parcial.
- **Destino externo**: referência a norma fora do corpus permanece "fora do corpus", registrada, sem resolução e sem aresta.
- **Órgão como desambiguador**: não usado (seção 4).
- **Alcance da operação**: a aresta registra o que o texto sustenta; "revoga a Lei" não afirma revogação integral.

Cada item fora do marco produz um teste que **demonstra a ausência de suporte**, e não uma aresta inventada. O relatório lista esses casos como limitação.

## 6. Representação textual

- **Campo vetorizado**: `full_text`. **Fallback**: concatenação ordenada dos chunks (por `split` e por índice), marcada como origem `chunks`. Sem `full_text` e sem chunks, a norma não tem texto utilizável.
- **Texto igual à ementa** (comparação após remoção de espaços nas extremidades) é sinal de conteúdo ausente: registrado na auditoria como condição e excluído de `U_corpus` e de `U_cmp`.
- **Normalização**: minúsculas, remoção de acentos por NFKD, espaços colapsados, pontuação preservada como separador.
- **Tokenização**: `token_pattern = (?u)\b\w{2,}\b` (descarta tokens de um caractere).
- **N-gramas**: `(1, 2)`.
- **Pesos**: TF-IDF, `min_df=1`, `max_df=1.0`, `norm='l2'`, `sublinear_tf=False`, `use_idf=True`.
- **Stopwords**: lista de `src/enrich/keywords.py:18`, usada com a entrada duplicada `às` removida. A lista e o hash sha256 do arquivo de stopwords efetivo são registrados no manifesto. A alteração é declarada aqui para que o hash não esconda uma modificação silenciosa.
- **Textos duplicados** são mantidos no vetor e registrados. `KMeans` pode devolver menos grupos que o `k` pedido: o **k efetivo** é registrado por candidato, com regra de validade (seção 7).
- `KMeans(random_state=42, n_init=10)`; `k` de 2 a `min(10, n-1)`, com `n` do universo de comparação.
- **Silhouette cosseno** avaliado na mesma amostra fixa de identificadores de `U_cmp`, até 2.000, ordenada lexicograficamente e sorteada com `numpy.random.default_rng(42)`.
- Todos os parâmetros acima são **fixados antes** de qualquer sorteio e de qualquer execução empírica.

## 7. Casos degenerados, limiares e validade das métricas

- **Grafo sem arestas** (`m = 0`): modularidade é `None` (ausente não vira zero, `src/graph_analysis/communities.py:127` e `:134` chamam sem `weight`); comunidades marcadas como não avaliáveis; sem ARI e sem NMI.
- **Partição degenerada**: (i) uma única comunidade; (ii) todas as comunidades unitárias; (iii) k efetivo menor que 2 no lado textual.
- **ARI e NMI** são calculados somente quando as duas partições têm pelo menos 2 rótulos distintos e nenhuma delas é toda unitária. Caso contrário o resultado é **não informativo**, com o motivo registrado. Partições constantes (uma classe) produzem ARI e NMI artificialmente perfeitos e são classificadas como degeneradas antes do cálculo.
- O **número de grupos** de cada partição é reportado junto ao NMI, porque o NMI infla com muitas classes unitárias.
- **Coincidência com componentes**: registrada como coincidência, com o número de comunidades e o número de componentes reportados lado a lado. Quando o número de comunidades iguala o número de componentes não unitários, a coincidência é marcada como **trivial por construção** e não é tratada como rejeição automática nem como concordância substantiva.
- **Causa de granularidade declarada**: quando o número de comunidades do grafo for maior que o `k` máximo testado no lado textual, a concordância baixa entre as partições é esperada por construção, porque a granularidade estrutural não é comparável com a granularidade textual. O relatório declara essa causa junto de ARI e NMI, para que a leitura "baixa concordância" não seja tomada como achado substantivo. O limite de `k` e o número de comunidades entram no relatório como grandezas, e não só como métricas.
- **Estado inconclusivo**: quando `|U_cmp| < 30` ou arestas elegíveis `< 10` ou o caso degenerado se aplica, o fluxo registra diagnóstico, não produz métrica principal e sinaliza que a decisão é humana. O design e a spec usam a mesma regra: registrar e interromper o resultado principal, sem sucesso parcial e sem troca automática da pergunta.
- `weight=None` é passado explicitamente também ao cálculo de modularidade, para que communities e modularidade usem o mesmo grafo.

## 8. Amostragem e revisão humana

- **Gate obrigatório**: avaliador(es) confirmado(s) e tamanho final da amostra registrados **antes** de qualquer sorteio. Sem avaliador, o sorteio não acontece e o bloqueio é registrado sem simular revisão.
- Planilha inicial: todas as autorrelações do retrato; até 30 relações por tipo elegível das demais; até 30 documentos de `U_corpus` sorteados sem condicionar a aresta ou verbo; até 30 pares candidatos capturados e até 30 não capturados, em quadros separados.
- Sorteio: `numpy.random.default_rng(42)`, identificadores ordenados lexicograficamente antes do sorteio, reposição proibida. População e denominadores são registrados antes do sorteio.
- Registro de julgamento por item: identificador do item, tipo, decisão (confirmada, duvidosa, não confirmada), direção, destino, alcance, evidência com trecho e localização, avaliador, data e discrepância.
- Com um avaliador, declarar. Com dois, manter as divergências e não resolvê-las por média.
- Os quadros têm denominadores próprios. A proporção confirmada do quadro não capturado não é recuperação do corpus.

## 9. Léxico da busca e regra de correspondência

- O léxico vive em arquivo versionado `lexico_busca.json`, com hash sha256 no manifesto, e é **congelado antes do sorteio**.
- Verbos do léxico inicial: `revoga`, `deroga`, `altera`, `modifica`, `substitui`, com as flexões geradas por regra declarada e registrada.
- Verbos apenas de busca, sem tipo de relação correspondente no esquema vigente: `regulamenta`, `acresce`, `extingue`. Eles geram candidatos de busca e nunca arestas elegíveis.


- **Aplicação**: campo a campo (ementa, `full_text` e cada chunk), nunca concatenada. Janela: o campo inteiro.
- **Chave de correspondência**: par não ordenado de identificadores, ordenado lexicograficamente, sem tipo. Se a aresta elegível tem tipo diferente do sugerido pelo verbo, o par corresponde e a divergência de tipo é registrada em coluna própria.
- **Capturado**: par presente no conjunto de arestas elegíveis. **Não capturado**: par encontrado pela busca e ausente desse conjunto. Par com tipo divergente conta como capturado com divergência.
- **Incerteza**: intervalo de Wilson de 95% para proporção simples, por quadro e por estrato. Para estratos, contam-se e reportam-se as proporções por estrato, sem inferência global. Nenhuma estimativa vale para o corpus.
- A busca é amostra de omissões, não medida de recuperação global.

## 10. Contrato do retrato

Diretório do retrato, escrito por execução, com criação exclusiva e sem sobrescrita:

- `manifest.json`: `schema_version`, `snapshot_id`, `estado` (`concluido` ou `falhou`), `data_utc`, origem (`host`, `database`, `versao_servidor`, sem URI com credencial), parâmetros, versões de ferramentas, arquivos com sha256, contagens por tipo e por condição.
- `normas.jsonl`: `id_norma`, `tipo`, `numero`, `ano`, `orgao`, `ementa`, `full_text`, `chunks` com `split`, `ordem` e `texto`, `origem` de cada campo.
- `relacoes_normativas.jsonl`: `id_origem`, `id_destino`, `tipo`, atributos preservados (`weight`), `origem` (grafo existente), sem evidência, porque o grafo atual não a carrega.
- `relacoes_tema.jsonl`: todo Norma-Tema e toda associação temática, em arquivo separado, para que a exclusão seja verificável por construção.
- **Checks de consistência** (todos obrigatórios, com resultado no manifesto):
  1. identificadores únicos de norma e **constraint UNIQUE confirmada por leitura** (`src/enrich/constraints.py:18`), sem presumir que exista;
  2. contagens de nós e de relações por tipo, conferidas contra o manifesto;
  3. hash sha256 de cada arquivo registrado e conferido na leitura;
  4. toda relação aponta para nós existentes no retrato;
  5. `relacoes_normativas.jsonl` não contém nenhum alvo com rótulo diferente de `Norma`;
  6. ids no formato não canônico `X/AAAA` listados como tal;
  7. ausência de escrita na origem: o acesso usa sessão e transação em modo de leitura e um driver falso nos testes registra o modo de cada sessão.
- **Consistência da origem**: o retrato é extraído em transação de leitura única, para que a extração veja um estado coerente. Se a transação única não for viável na instância configurada, o extração para e registra a limitação, sem aceitar retrato inconsistente como congelado.
- **Ordem dos chunks**: por `split` e, dentro do mesmo `split`, pela ordem de inserção. `NEXT_CHUNK` (`src/graph_ops_safety.py:29`) é registrado como fonte de ordenação secundária e não substitui a ordem do campo.

## 11. Saídas, diretório e proteções

- **Diretório padrão**: fora da árvore versionada do repositório: `${LEGIAG_ESTUDO_HOME:-~/legia-graphrag-estudos}/normative-cluster-comparison/<exec-id>/`. Se a pessoa pesquisadora preferir caminho dentro do repositório, o fluxo exige cobertura verificada por `git check-ignore` (hoje `.gitignore:56-59` cobre apenas arquivos gerados dentro de `data/eval/`) e um teste que falhe quando a saída não estiver ignorada.
- **Permissões**: diretórios 0700, arquivos 0600, verificadas por teste.
- **Criação exclusiva**: recusa de diretório existente, sem sobrescrita. Escrita em diretório temporário e renomeação atômica ao final. O manifesto carrega `estado`, de modo que diretório parcial de execução interrompida seja identificado e a limpeza seja decisão explícita da pessoa pesquisadora, nunca automática.
- **Confinamento**: caminhos confinados à raiz configurada, symlinks rejeitados, caminho externo recusado. `resolve_safe_path` (`src/utils/sanitize.py:116-138`) foi escopado para entrada não confiável e **não** é reutilizado para saídas.
- **Segredos**: registrar host e nome do banco, nunca a URI completa (`src/legia_graphrag.py:133` monta a URI na mensagem de erro). As saídas passam por varredura de credenciais, com teste.
- **CSV**: células iniciadas por `=`, `+`, `-` ou `@` recebem prefixo de escape, para evitar injeção de fórmula em planilha.
- **Compatibilidade com o estudo anterior**: as saídas não colidem com `data/eval/communities.csv` nem com `data/eval/` de forma geral (`openspec/specs/graph-analysis/spec.md:62`).

## 12. Decisões de produto e estado

| ID | Decisão | Valor decidido | Dono | Prazo | Estado | Quem fica bloqueado |
|---|---|---|---|---|---|---|
| D1 | Universo da comparação e redação da pergunta | `U_cmp` como universo de comparação, `U_corpus` como exploratório, cobertura reportada (seção 2) | pesquisadora | antes do sorteio | DECIDIDA em 08/11/2026 | 2.6, 2.7, 3.x |
| D2 | Tipos elegíveis | `ALTERA` e `REVOGA`; regulamentação fora do marco (seção 3) | pesquisadora | antes do sorteio | DECIDIDA em 08/11/2026 | 2.2, 2.7, 3.x |
| D3 | Representação textual | `full_text`, fallback em chunks, parâmetros fixos da seção 6 | pesquisadora | antes do sorteio | DECIDIDA em 08/11/2026 | 3.3, 3.4 |
| D4 | Escopo do marco mínimo | Corrigir (a) a (f); dispositivo, alcance, destino externo e órgão fora (seção 5) | pesquisadora | antes da implementação | DECIDIDA em 08/11/2026 | 2.3, 2.4 |
| D5 | Limiares de viabilidade e degenerescência | `|U_cmp| >= 30`, arestas `>= 10`, predicados da seção 7 | pesquisadora | antes da implementação | DECIDIDA em 08/11/2026 | 3.4 a 3.6 |
| D6 | Credencial de leitura da origem | usuário de banco dedicado somente leitura, com credencial separada da aplicação | pesquisadora e operação | antes da primeira leitura | OPÇÃO ESCOLHIDA em 08/11/2026; PROVISIONAMENTO PENDENTE, sem data confirmada | 1.1, 1.2, 1.3 e o congelamento até 11/11/2026 |
| D7 | Issue e cronograma no Project nº 35 | criar 4 issues desta change e vinculá-las ao Project nº 35 com Status e Data; a autorização não cobre push nem PR do repositório | pesquisadora | antes do Apply | DECIDIDA em 08/11/2026 | nada no código |
| D8 | Dependências e versões efetivas | registrar as versões do ambiente do projeto no manifesto (seção 10) | implementação | antes do congelamento | EM ABERTO | 0.3, 4.3 |
| D9 | Disponibilidade de avaliador(es) e tamanho da amostra | dois avaliadores, amostra inicial da seção 8 | pesquisadora | antes do sorteio | EM ABERTO | 2.6 a 2.9 |
| D10 | Alinhamento com a professora sobre o recorte | recorte sem classificação e sem regras de associação | pesquisadora | antes da entrega | EM ABERTO | 4.6 |

**Rastreabilidade (D7):** as issues da change e os itens correspondentes no Project nº 35 (`legia-graphrag`, frederico-mello) são:

| Issue | Escopo | Item no Project nº 35 | Status | Data |
|---|---|---|---|---|
| #452 | Portão de decisões e credencial de leitura | item 297802674 | Em Andamento | 2026-11-11 |
| #453 | Acesso somente leitura e retrato congelado | item 297802688 | A Fazer | 2026-11-11 |
| #454 | Auditoria de dados, relações e revisão humana | item 297802612 | A Fazer | 2026-11-11 |
| #455 | Agrupamento textual, comunidades, comparação e validação | item 297802716 | A Fazer | 2026-11-17 |

As datas são as datas-alvo do plano de estudo, não compromissos. A criação das issues não cobre push nem PR do repositório.

**Pre-condição bloqueante da leitura (D6):** o provisionamento do usuário de banco somente leitura é responsabilidade da pessoa pesquisadora, está pendente e sem data confirmada. Sem ele, a primeira leitura da base não acontece e ficam bloqueados o retrato, a auditoria, a revisão humana e o congelamento até 11/11/2026. Nenhuma etapa do fluxo afrouxa o controle de leitura para cumprir data; a alternativa registrada é trabalhar sobre retrato já existente ou exportado por outra via, se a pessoa pesquisadora autorizar.

## 13. Fora do primeiro marco

Sensibilidades e remissões removíveis, comparação de versões do grafo, permutações, análise de pares, apresentação, artigo, classificação supervisionada, regras de associação, reuso do componente `communities.py` e qualquer caminho GDS. Cada item tem entrada na spec como análise opcional, sem tarefa no primeiro marco. A apresentação consome somente resultados e evidências disponíveis, e não é produzida por esta change.

## 14. Divergência declarada com a capacidade existente

`openspec/specs/graph-analysis/spec.md:51-53` define comunidades normativas com Louvain preferencialmente via GDS e fallback NetworkX. O estudo usa NetworkX apenas, por decisão de reprodutibilidade e de risco (a projeção GDS escreve no catálogo da instância original, em `src/graph_analysis/communities.py:60-75`). O estudo não substitui o comando existente, não é comparável a ele e não reaproveita suas saídas. A divergência é declarada, não é uma modificação silenciosa da capacidade existente.

## 15. Procedência das contagens citadas

As contagens de `design.md` vêm de inspeção somente leitura de 08/11/2026 sobre a base local configurada e do snapshot pós-restore `data/eval/graph_state_post_restore.md:18-21`. O relatório pré-rebuild `data/eval/graph_analysis_report.md` traz números diferentes, porque mede outro estado do grafo. As contagens são regeneradas no retrato congelado e a aritmética é conferida ali: `26.485 - 26.326 = 159`, e `5 + 134 - 25 = 114` só vale se não houver pares não ordenados repetidos, o que a auditoria do retrato verifica e registra.
