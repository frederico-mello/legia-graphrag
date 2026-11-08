# Design

## Context

A capacidade existente de análise de grafo não é o experimento: `src/graph_analysis/export.py:13` exporta vizinhanças sem direção original e descarta linhas com alvo nulo, portanto perde isolados. `src/graph_analysis/communities.py:60` projeta tipos mais amplos, e o caminho NetworkX usa conversão para não direcionado. `src/semantic/regulamenta.py:15` cria Norma-Tema por ocorrência textual. Em `src/enrich/norms.py:78`, colisões no lookup retêm a primeira identidade; `src/enrich/patterns.py:67` inclui padrões de substituição que precisam de validação semântica. Esses componentes são evidências e possíveis fontes de código reutilizável, não validação do corpus. Não alterar seus contratos de produção para corrigir o estudo.

Inspeção somente de leitura em 08/11/2026, na base local configurada: 26.485 nós Norma, IDs distintos e `full_text` preenchido; em 14.815 o texto era igual à ementa após remoção de espaços nas extremidades. Contaram-se 5 registros ALTERA, 134 REVOGA e 25 autorrelações; as relações entre normas apresentavam apenas `weight`. Após excluir autorrelações, os 114 pares não direcionados candidatos envolviam 159 nós em 45 componentes não unitários. Foram contados também 26.326 isolados no universo bruto. São observações momentâneas, sem avaliação de identidade, qualidade do texto ou validade jurídica, e não um retrato congelado nem resultados do estudo. Há risco alto de que a população defensável seja muito menor que o corpus bruto.

Procedência dessas contagens: snapshot pós-restore `data/eval/graph_state_post_restore.md:18-21`. O relatório pré-rebuild `data/eval/graph_analysis_report.md` traz números diferentes, porque mede outro estado do grafo. As contagens são regeneradas no retrato congelado e a aritmética é conferida ali (`regras.md`, seção 15).

## Goals / Non-Goals

**Goals:** criar fronteiras verificáveis entre entrada, auditoria, grafo, texto, comparação e interpretação; operar com rastreabilidade e limitações; permitir interrupção honesta caso falte evidência.

**Non-Goals:** reconstruir o grafo de produção, mudar o retrieval, gerar vínculos por similaridade, treinar classificador, minerar regras de associação, obter determinada concordância ou publicar artigo/PR automaticamente. O artigo e a apresentação dependem dos resultados e de alinhamento acadêmico, e não são produzidos por esta change.

## Decisões de produto

As decisões abaixo mudam o sentido da métrica principal e pertencem à pessoa pesquisadora. Estão registradas em `regras.md`, que é o documento versionado com os critérios operacionais e seus testes. As decisões D1 a D5 e D7 foram confirmadas pela pessoa pesquisadora em 08/11/2026 e valem como escritas aqui. D6 tem a opção escolhida, mas o provisionamento da credencial permanece pendente e sem data confirmada, e é pré-condição bloqueante da primeira leitura da base.

| ID | Decisão | Valor decidido | Estado |
|---|---|---|---|
| D1 | Universo da comparação e redação da pergunta | `U_cmp` (ligadas por relação elegível) como universo de comparação; `U_corpus` como agrupamento textual exploratório, sem ARI; cobertura reportada; pergunta conforme `regras.md`, seção 2 | DECIDIDA em 08/11/2026 |
| D2 | Tipos de relação elegíveis | `ALTERA` e `REVOGA`; `REGULAMENTA` fora do marco (só existe Norma-Tema); `SUPERSEEDS`, `RELATED_TO`, `APLICA_A` fora | DECIDIDA em 08/11/2026 |
| D3 | Representação textual | `full_text` com fallback em chunks, `min_df=1`, `max_df=1.0`, n-gramas (1,2), tokenização de 2+ caracteres, stopwords de `src/enrich/keywords.py` com hash | DECIDIDA em 08/11/2026 |
| D4 | Escopo do marco mínimo | corrigir normalização de número, auto-identidade, ano ausente, colisão, fallback canônico e Instrução Normativa; dispositivo, alcance, destino externo e órgão fora | DECIDIDA em 08/11/2026 |
| D5 | Limiares de viabilidade e degenerescência | `|U_cmp| >= 30` e arestas elegíveis `>= 10`; predicados explícitos de partição degenerada; estado inconclusivo em vez de métrica parcial | DECIDIDA em 08/11/2026 |
| D6 | Credencial de leitura da origem | usuário de banco dedicado somente leitura, com credencial separada da aplicação; provisionamento **pendente do usuário, sem data confirmada**, e pré-condição bloqueante da primeira leitura | OPCÃO ESCOLHIDA em 08/11/2026; PROVISIONAMENTO PENDENTE |
| D7 | Issue e cronograma no Project nº 35 | criar 4 issues desta change e vinculá-las ao Project nº 35 com Status e Data; autorização não cobre push nem PR do repositório | DECIDIDA em 08/11/2026 |

## Decisions

### 1. Fluxo separado, acesso somente leitura e retrato imutável

Um adaptador de leitura exporta os campos necessários de Norma, identificadores, metadados, textos/chunks e relações direcionadas para retrato local, com inventário e hash por arquivo. O alvo efetivo e a base são confirmados antes da leitura, e registrados no manifesto por nome de banco e versão de servidor, nunca por URI completa.

O modo de leitura é garantido em camadas, porque nenhuma camada isolada é suficiente:

1. **Privilégio de banco**: usuário dedicado somente leitura, com credencial separada da aplicação. O nome do perfil é registrado; a credencial não entra em nenhum artefato.
2. **Modo de acesso explícito**: um único módulo de acesso abre todas as sessões e transações em modo de leitura, e o pacote novo proíbe `session()` puro. Hoje `src/legia_graphrag.py:122` cria o driver singleton sem modo de acesso, e `NEO4J_DATABASE` (`.env.example:16`) não é lido por código algum, de modo que o fluxo novo lê o banco de configuração explícita e o registra.
3. **Lista fechada de consultas**: apenas consultas de leitura do fluxo, sem `CALL` de procedimento que escreva, sem `CREATE`, `MERGE`, `DELETE`, `SET` e `REMOVE`.
4. **Testes**: um driver falso registra o modo de cada sessão e prova que o caminho de escrita é inalcançável. O teste de rejeição de escrita roda apenas contra instância descartável, nunca contra a original.

A semântica exata do modo de leitura (se o servidor impõe o modo ou se ele é apenas dica de roteamento) não foi verificada no ambiente e é registrada como hipótese a confirmar na versão instalada; por isso o privilégio de banco não é dispensável. O ramo GDS de `src/graph_analysis/communities.py:60-75`, que projeta no catálogo da origem, é risco latente hoje, alcançável apenas se `choose_backend()` devolver `gds`, o que hoje não ocorre porque `_check_gds_available` não é exportada por `scripts/utils/probe_gds.py`, de onde é importada (`src/graph_analysis/__init__.py:27`); o fluxo novo não importa esse módulo e um teste prova que nenhum `gds.graph.project` é alcançável.

O fluxo analítico também aceita retrato local já identificado. Preservar permissões de arquivo apropriadas e proibir publicação automática de retratos ou segredos. O retrato, seus derivados e cada execução têm diretórios exclusivos; abortar em colisão, sem sobreposição. Usar caminhos configuráveis e não misturar com `data/eval` do estudo anterior.

Alternativa de consultar o grafo em cada execução foi rejeitada porque o estado pode mudar; mutar ou corrigir a origem foi rejeitado por risco operacional. Se não for possível extrair retrato consistente durante possíveis alterações concorrentes, registrar limitação e parar até obter cópia ou janela coerente. Sem retrato local autorizado e íntegro não há execução empírica.

### 2. Contrato do retrato e fonte da identidade

O formato do retrato, os campos, os tipos, a ordem dos chunks, os checks de consistência e a proveniência de cada campo estão em `regras.md`, seção 10. O ponto sensível é a identidade do alvo: ela vem do **cabeçalho do chunk 0 por posição**, e não da primeira citação devolvida pelo extrator (`src/enrich/norms.py:120` usa `cits[0]`, e `src/evaluation/metrics.py:125-150` devolve primeiro os padrões curtos, que podem ser a norma citada e não o cabeçalho). O efeito é uma identidade errada sem colisão, que a regra de recusar colisões não pega.

A extração do retrato é feita em transação de leitura única, para que o resultado veja um estado coerente. Se a transação única não for viável, a extração para e registra a limitação, sem aceitar retrato inconsistente como congelado.

### 3. Fronteira entre identidade, evidência e elegibilidade

Manter registros originais, candidatos de extração, resolução, julgamento e grafo de análise distintos. Cada relação deve carregar ID de origem/destino, tipo, trecho ou localizador, arquivo/campo e fonte, método e versão, regra de resolução, situação de revisão, inclusão e motivo. Para arestas existentes sem evidência, buscar novamente nos textos e chunks do retrato; quando não houver suporte verificável, preservar como pendente, não incluí-la por confiar no nome da aresta. Um candidato pode ser elegível com evidência e resolução conforme regras congeladas, mas isso não equivale a revisão humana. Guardar candidatos não resolvidos/ambíguos. Diferenciar norma inteira, dispositivo, operação parcial e versões consolidadas.

Os tipos elegíveis, o destino da autorrelação e as regras de identidade estão em `regras.md`, seções 3 e 4. Em resumo: `ALTERA` e `REVOGA` são elegíveis com direção e destino resolvidos; `REGULAMENTA` é Norma-Tema no esquema vigente e fica fora do marco; autorrelação é sempre auditada e sempre excluída do grafo, porque não relaciona duas normas distintas e distorce modularidade, Louvain e ARI; colisão de chave vira candidata ambígua e o fallback canônico é vetado.

A evidência recuperada pela busca é **evidência automática**: é a mesma extração e a mesma resolução usadas para gerar a aresta, portanto não é confirmação independente. Só o julgamento humano é independente, e o relatório rotula os dois separadamente.

Corrigir no processo derivado defeitos observáveis e testados de extração/resolução, na lista fechada de `regras.md`, seção 5. Não atualizar a base nem escolher uma ligação para aumentar densidade.

A representação usada no lado textual deve identificar campo e versão por norma. Comparar `full_text`, ementa e chunks para diagnosticar texto duplicado, ementa repetida, sequências ausentes ou versões alteradas. Reconstruir de chunks somente com ordenação, duplicatas e proveniência verificáveis; não prometer texto histórico. Se não existir conteúdo suficiente, excluir explicitamente ou discutir outra regra antes do congelamento, sem associar texto errado a uma norma.

### 4. Amostragem e referência humana

**Gate antes do sorteio:** avaliador(es) confirmado(s) e tamanho final da amostra registrados antes de qualquer sorteio. Sem avaliador, o sorteio não acontece e o bloqueio é registrado sem simular revisão. Esta tarefa vem antes da geração dos quadros, e não depois.

Plano inicial sujeito a confirmação de capacidade antes da seleção: todos os registros com autorrelação; das demais relações, até 30 por tipo, sorteadas sem reposição com semente 42 (revisão completa se o estrato tiver até 30); até 30 documentos sorteados de todas as normas com identidade válida, sem condicionar à presença de aresta ou verbo; e até 30 pares candidatos encontrados por busca textual e não capturados, sorteados separadamente. Registrar a população e semente antes do sorteio; para documentos, registrar também os que não foram selecionados pela busca de verbos. Os tamanhos são proposta operacional, não cálculo de poder estatístico nem garantia de precisão. Se o esforço for inviável, acordar uma revisão menor e registrar antes da amostragem, sem adaptar após ver julgamentos.

Para cada relação, anotar existência, tipo, sentido, destino, alcance e evidência; para cada documento, anotar todas as relações elegíveis encontradas sob as mesmas regras, inclusive zero. Candidatos de verbos orientam inspeção, não constituem padrão de referência. O léxico versionado, a chave de correspondência par a par e o método de incerteza estão em `regras.md`, seção 9: par não ordenado de identificadores, ordenado lexicograficamente e sem tipo, com divergência de tipo em coluna própria; intervalo de Wilson de 95% por quadro e por estrato; nenhuma extrapolação para o corpus.

Dividir os candidatos da busca em capturados e não capturados, conservando os tamanhos de ambos os quadros. Conferir todos ou uma amostra aleatória conhecida de cada quadro para estimar os totais de relações elegíveis capturadas C e não capturadas U; a recuperação estimada no quadro é C/(C+U), quando o denominador e a amostra permitirem. Registrar regras, numeradores e denominadores estimados, pesos, método e incerteza, sem confundir a fração confirmada dos não capturados com recuperação. Amostras estratificadas exigem pesos para estimativa global; dependências por documento/norma afetam a incerteza. Se houver um único avaliador, declarar; divergências entre dois avaliadores, quando disponíveis, são mantidas.

### 5. População e grafo

O universo é **fixo antes** da vetorização e não muda durante a execução: `U_corpus` e `U_cmp` são definidos em `regras.md`, seção 2, com regra de texto utilizável, de identidade válida e de aresta elegível. A lista ordenada de identificadores é gravada em arquivo e é a entrada de todas as etapas.

O grafo é induzido, simples, não direcionado e não ponderado, construído apenas a partir de vínculos elegíveis, preservando o registro direcionado. Registra-se o nó de toda norma de `U_corpus` e conta-se os isolados **antes** da exclusão. Uma vetorização que produza linha zero exclui a norma de ambas as partições com motivo registrado; como o vetor depende apenas do próprio texto, com `min_df=1` e `max_df=1.0` a exclusão é decidida antes do ajuste de k, sem laço de reconstrução. A versão anterior do plano mandava repetir exclusão e reconstrução até estabilidade, o que gerava um ciclo entre a construção do grafo e a vetorização; isso foi removido.

NetworkX com `louvain_communities`, `resolution=1.0`, `seed=42` e `weight=None` é a escolha inicial para o grafo local; ordenar inserção de nós e arestas e registrar versão/ambiente. `weight=None` é passado também ao cálculo de modularidade, para que comunidades e modularidade usem o mesmo grafo. GDS foi considerado, mas uma projeção na instância original e diferenças de parâmetros/estado tornam a análise menos reprodutível e mais arriscada; além disso o caminho GDS de `src/graph_analysis/communities.py:60-75` escreve no catálogo da origem. Não selecionar algoritmo ou parâmetros por maior ARI. Relatar componentes e testar se a partição comunitária coincide com eles, marcando a coincidência como trivial por construção quando o número de comunidades iguala o número de componentes não unitários.

Se não houver arestas, ou a partição só gerar uma conclusão degenerada, o fluxo registra o estado **inconclusivo**, interrompe o resultado principal e pede decisão; não muda a pergunta automaticamente e não produz sucesso parcial. Os predicados de degenerescência e os limiares estão em `regras.md`, seção 7.

### 6. Texto e comparação

Os parâmetros são fixos, não apenas registrados: campo `full_text` com fallback em chunks, normalização com remoção de acentos, tokenização `(?u)\b\w{2,}\b`, n-gramas (1,2), `TfidfVectorizer(min_df=1, max_df=1.0, norm='l2', sublinear_tf=False, use_idf=True)`, stopwords de `src/enrich/keywords.py` com a entrada duplicada removida e hash registrado, `KMeans(random_state=42, n_init=10)`, k de 2 a `min(10, n-1)`, silhouette cosseno na amostra fixa de até 2.000 identificadores de `U_cmp`, ordenados lexicograficamente e sorteados com `numpy.random.default_rng(42)`. Manter matriz esparsa. A lista de stopwords deixou de ser apenas "a avaliar": ela é usada, com o hash do arquivo efetivo no manifesto.

Textos duplicados são mantidos e registrados; `KMeans` pode devolver menos grupos que o `k` pedido, então o **k efetivo** é registrado por candidato, com regra de validade. Uma amostra com menos de 2 rótulos ou com número de rótulos igual ao de amostras não é avaliável; registrar falha por candidato. O maior valor válido vence; empate usa menor k; nenhum válido bloqueia o resultado. K-means padrão otimiza distância euclidiana aos centroides, não k-means esférico; silhouette cosseno avalia outro critério, diferença a declarar, sem afirmar equivalência.

Computar ARI e NMI aritmético, tabela de contingência, tamanhos, modularidade e silhouette com sua população e definições. ARI e NMI só são calculados quando as duas partições têm ao menos 2 rótulos e nenhuma é toda unitária; caso contrário são **não informativos**, com motivo. Partições constantes produzem ARI e NMI artificialmente perfeitos e são classificadas como degeneradas antes do cálculo. O número de grupos de cada partição é reportado junto ao NMI, porque o NMI infla com muitas classes unitárias. Uma mesma fonte textual pode produzir tanto remissões estruturais quanto vetores: há dependência entre sinais, sem garantir valor alto nem presumir inflação. Os grupos não são gabaritos jurídicos. Registrar negativos e situações degeneradas; nunca converter valor ausente em zero.

Sensibilidades são posteriores ao marco mínimo. Remover apenas remissões identificáveis, preservando o conteúdo e mesmos nós, k e resolução; registrar se o vocabulário foi reestimado. Ao comparar versões do grafo ou subconjuntos conferidos, relatar populações e interseção, e, quando viável, repetir em mesmos nós. Permutações opcionais exigem hipótese de troca, número e semente pré-fixados, sem apresentar distribuição empírica como intervalo de confiança ou prova automática. Análise de pares exige pergunta nova e alinhamento com a professora.

### 7. Contratos e saídas

A interface de comando terá operações separadas de preparação/auditoria e de execução, com nomes, opções e códigos de saída documentados, sem ativar mutações. Entradas: retrato identificado e configuração; saídas por execução: `config.yaml` ou equivalente, `auditoria.csv`, `proveniencia_relacoes.csv`, registros da auditoria humana e seleção, `viabilidade.json`, `normas_atribuidas.csv`, `contingencia.csv`, `metricas.json` e resumo. Dados indisponíveis devem aparecer com razão explícita; uma falha gera diagnóstico e não saída de sucesso parcial. Não exigir YAML se não houver dependência: JSON é alternativa equivalente.

O diretório padrão fica **fora da árvore versionada** do repositório, em `${LEGIAG_ESTUDO_HOME:-~/legia-graphrag-estudos}/normative-cluster-comparison/<exec-id>/`. Se ficar dentro do repositório, o fluxo exige cobertura verificada por `git check-ignore`, porque `.gitignore:56-59` cobre apenas arquivos gerados dentro de `data/eval/`. Permissões 0700 em diretórios e 0600 em arquivos, com teste. Criação exclusiva, escrita em diretório temporário e renomeação atômica ao final, manifesto com estado `concluido` ou `falhou` para que a limpeza de uma execução interrompida seja decisão explícita. Confinamento à raiz configurada, symlinks rejeitados. Nenhum segredo em saída: registrar host e banco, nunca a URI completa, e varrer as saídas por credenciais. Células de CSV iniciadas por `=`, `+`, `-` ou `@` são escapadas, para evitar injeção de fórmula em planilha.

As fronteiras são: adaptador somente lê e exporta; auditoria entrega registros e decisões rastreáveis; grafo e texto consomem o mesmo conjunto fixo; comparação aceita mapas ID→rótulo e rejeita conjuntos distintos; apresentação transforma somente resultados e evidências disponíveis. Isso permite testar cada parte sem acoplá-la ao Neo4j, com um teste integrado do retrato sintético ao relatório e falhas nas fronteiras. Evitar novos serviços/camadas genéricas sem necessidade.

### 8. Reuso: o que é reusado, copiado ou recusado

- **Reusado**: `parse_citations` (`src/evaluation/metrics.py`), por ser a única rotina com tipos canônicos, com as correções da seção 5 aplicadas no fluxo derivado. Reuso não implica correção: os defeitos (a) a (f) são exatamente os casos que a rotina erra.
- **Copiado**: a lógica de extração de referências, porque `src/enrich/norms.py:78` exige sessão Neo4j e sua chave não usa órgão; mudar a assinatura violaria o contrato legado. A cópia fica isolada no pacote novo, sem `import src.enrich`, que hoje falha fora do ambiente do projeto porque `src/enrich/__init__.py:8-9` importa `.cli`, que importa `neo4j` e chama `load_dotenv()` na importação (`src/embedder.py:39` faz o mesmo).
- **Recusado**: `src/graph_analysis/export.py` (perde direção e nós isolados) e `src/graph_analysis/communities.py` (ramo GDS, tipos fracos, modularidade sem `weight`). Nenhum dos dois é importado pelo fluxo novo.
- `src/enrich/keywords.py:234-239` usa parâmetros diferentes dos do estudo; a lista de stopwords é aproveitada, os parâmetros não.

### 9. Evidências metodológicas

O material da disciplina `Agrupamento.ipynb`, seção Validação, demonstra k-means, silhouette e ARI; os slides `Agrupamento-P1-vr-2.pdf`, páginas 107-108, apresentam a seleção por silhouette. Nenhum dos dois arquivos está no repositório, o que os torna não auditáveis por quem reproduzir o estudo; a pendência está registrada em `regras.md`, seção 15, e a alternativa aceita é citar o trecho pertinente no relatório. Essas fontes orientam o método, mas não comprovam a validade jurídica do corpus. A documentação oficial do [scikit-learn sobre avaliação de agrupamentos](https://scikit-learn.org/stable/modules/clustering.html#clustering-performance-evaluation) diferencia ARI ajustado ao acaso de NMI não ajustada, e seu [exemplo de agrupamento textual](https://scikit-learn.org/stable/auto_examples/text/plot_document_clustering.html) ilustra instabilidade com matrizes esparsas. A [documentação de Louvain no NetworkX](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.community.louvain.louvain_communities.html) alerta para autorrelações e dependência da ordem dos nós. As fontes são fundamentos metodológicos; resultados locais permanecem por verificar.

## Risks / Trade-offs

- **Alta probabilidade, alto impacto: corpus efetivamente utilizável e evidências insuficientes.** Prevenção: diagnosticar identidade, textos e suporte das arestas antes do congelamento; revisar todos os casos suspeitos e amostras. Gatilho: ausência de evidência, população não comparável ou grafo sem arestas defensáveis. Contingência: interromper o resultado principal, entregar diagnóstico e solicitar ao pesquisador e à professora uma decisão de escopo; não criar arestas nem substituir a pergunta automaticamente. Reservar prioridade para a auditoria no caminho crítico, sem prazo de reparo inventado.
- **Alta probabilidade, alto impacto: revisão manual ou alinhamento docente atrasarem o congelamento.** Prevenção: definir amostra e responsável antes da seleção e apresentar logo o conflito com a proposta original. Gatilho: avaliador ou decisão indisponível até o congelamento. Contingência: manter evidências e código sintético, declarar bloqueio empírico/acadêmico e negociar escopo/prazo com a professora; não simular revisão. Responsável pelo alinhamento: pesquisador; avaliador ainda não confirmado.
- **Alta probabilidade, impacto alto: credencial de leitura não provisionada.** A opção de D6 está escolhida (usuário de banco dedicado somente leitura, credencial separada da aplicação), mas o provisionamento está pendente do usuário, sem data confirmada. O modo de leitura por si só não é garantia de privilégio, e sem usuário dedicado o controle fica em camadas mais frágeis. Prevenção: implementar as camadas de leitura de qualquer modo, para que a credencial seja o único item faltante quando ela existir. Gatilho: credencial não provisionada na data do congelamento de 11/11/2026. Este é um gatilho conhecido, não hipotético: o bloqueio está registrado. Contingência: manter o fluxo de auditoria sobre retrato já existente ou instância descartável, e declarar o retrato congelado como pendente, se a pessoa pesquisadora autorizar. Não afrouxar o controle de escrita para cumprir data, e não registrar D6 como resolvida.
- **Alta probabilidade, impacto médio: a comparação final ser respondida por uma fração pequena do corpus.** Com cerca de 159 nós conectados no cenário bruto e exclusões adicionais por texto igual à ementa, `U_cmp` pode ser pequeno. Prevenção: declarar o universo e a cobertura em toda saída, e aplicar os limiares de viabilidade. Gatilho: `|U_cmp| < 30`. Contingência: estado inconclusivo com diagnóstico; o agrupamento textual exploratório sobre `U_corpus` pode seguir como resultado separado e sem ARI, se a pesquisadora autorizar.
- **Probabilidade e impacto incertos: RAM e tempo com textos longos.** Prevenção: esparsidade, amostra fixa de silhouette e medir em retrato real sem converter a matriz inteira em denso. Gatilho: esgotamento de memória ou tempo incompatível com marcos. Contingência: interromper e discutir ajuste registrado, sem truncar silenciosamente ou selecionar resultado favorável.
- **Dependência entre relações e texto / partições fragmentadas:** mitigação por limites, comparação com componentes, número de grupos reportado e eventual sensibilidade. Com 45 componentes não unitários e k entre 2 e 10, concordância baixa é esperada por construção e não é achado substantivo; essa causa é nomeada nos relatórios. Risco residual: a concordância, ainda que alta, não prova validade jurídica ou independência.
- **Segurança e integridade:** leitura de serviço real e escrita de retratos podem expor dados ou credenciais. Limitar consultas, não registrar segredos, proteger diretórios e revisar antes de compartilhar. Se a origem mudar durante extração, o hash do resultado não prova consistência transacional; exigir garantia da origem ou interromper.

## Migration Plan

A mudança é aditiva e sem migração do Neo4j. Primeiro validar o fluxo com dados sintéticos; em seguida preparar e auditar uma cópia local autorizada, congelar regras/dados e só então executar o experimento. Desativar o novo comando ou deixar de usá-lo não altera o comportamento legado. Não apagar retratos nem resultados para reverter; qualquer remoção depende de autorização. A documentação paralela e a atualização do grafo de código serão decididas separadamente após a validação e mediante autorização específica.

## Open Questions

Decisões com dono, prazo e bloqueio estão em `regras.md`, seção 12. As duas que permanecem abertas e não dependem de execução:

- Confirmar a disponibilidade de avaliador(es) e o tamanho final da amostra antes da seleção; revisar todas as autorrelações continua obrigatório.
- Confirmar com a professora que o recorte sem classificação e associação é aceito para a entrega. Até lá, não declarar conformidade acadêmica.
