# Spec: retrieval-evaluation

## Purpose

Harness experimental para avaliar a qualidade (recall/precision/F1 de citações) e eficiência (latência) dos modos de retrieval do GraphRAG, com suporte a ablação de parâmetros α/β sobre um dataset anotado. Cache determinístico SHA-256 para reprodutibilidade sem custo de re-execução do LLM.

## Requirements

### Requirement: Avaliação de modos de retrieval sobre dataset anotado
O sistema SHALL executar os três modos canônicos de retrieval (vetorial puro, híbrido, grafo puro) sobre um dataset de perguntas com ground truth, produzindo resultados comparáveis e auditáveis.

#### Scenario: Três modos canônicos via variação de α/β
- **WHEN** o usuário solicita uma execução completa da avaliação
- **THEN** o sistema executa cada pergunta do dataset sob três configurações: (α=1.0, β=0.0), (α=0.6, β=0.4), (α=0.0, β=1.0)
- **AND** persiste cada saída (resposta, contextos, normas citadas, latência) em arquivo JSON individual nomeado por hash determinístico da configuração

#### Scenario: Ablação de α em 6 pontos
- **WHEN** o usuário solicita o modo ablação
- **THEN** o sistema executa cada pergunta sob α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} com β = 1 − α
- **AND** mantém fixos: modelo LLM, top_k, prompt, versão do grafo

#### Scenario: Filtragem por categoria de pergunta
- **WHEN** o dataset contém perguntas fora do domínio do grafo (notícias, site, wiki)
- **THEN** o sistema separa essas perguntas em um subconjunto "out-of-domain" reportado apenas qualitativamente
- **AND** exclui do cálculo de métricas quantitativas primárias (recall/precision/F1)

### Requirement: Métricas objetivas de qualidade por citação
O sistema SHALL calcular recall, precision e F1 das citações de normas em cada execução, comparando-as com o ground truth do dataset.

#### Scenario: Extração e normalização de citações
- **WHEN** o sistema processa a saída de uma execução (resposta + contextos)
- **THEN** ele extrai todas as citações de normas via parser regex hierárquico que reconhece `Res X/YY`, `Por Y/YY`, `Delib Z/YY` e variantes textuais
- **AND** normaliza para tupla canonical (tipo, número, ano) com ano em 4 dígitos (window 1990–2099)

#### Scenario: Comparação com ground truth
- **GIVEN** a coluna `Embasamento` do CSV parsed para um conjunto de normas esperadas
- **WHEN** o sistema calcula as métricas para uma execução
- **THEN** reporta Recall = |citadas ∩ esperadas| / |esperadas|, Precision = |citadas ∩ esperadas| / |citadas|, F1 = harmônica
- **AND** trata igualdade semântica entre `Res 9/2024`, `Resolução 9/24`, `Resolução Unesp 9/2024`

#### Scenario: Estatutos e regimentos sem número/ano
- **WHEN** a citação é "Estatuto da UNESP" ou "Regimento Geral" (sem número/ano)
- **THEN** o sistema faz match por substring no título/nome do documento
- **AND** não contabiliza citações implícitas como "a Lei X" (apenas citações canônicas)

### Requirement: Métricas secundárias de eficiência e comportamento
O sistema SHALL coletar métricas de eficiência e taxa de resposta fora-do-escopo para cada execução.

#### Scenario: Latência percentílica
- **WHEN** um conjunto de execuções é agregado por configuração (α, β)
- **THEN** o sistema reporta latência p50 e p95 em segundos
- **AND** separa latência de retrieval (sem LLM) de latência total (com geração de resposta)

#### Scenario: Detecção de out-of-scope
- **WHEN** a pergunta não tem resposta esperada no dataset (coluna `Resposta Certa` vazia ou marcada como "sem conteúdo")
- **THEN** o sistema classifica a saída como correta se o LLM responder "não há conteúdo" ou equivalente
- **AND** reporta taxa de false-positive (sistema responde quando não deveria)

### Requirement: Reprodutibilidade via cache determinístico
O sistema SHALL armazenar todas as saídas em cache determinístico para permitir reanálise sem re-execução do LLM.

#### Scenario: Hash determinístico de configuração
- **WHEN** uma execução é solicitada
- **THEN** o sistema computa hash SHA-256 sobre (pergunta_normalizada, α, β, top_k, llm_model_id, prompt_version)
- **AND** se já existir saída com esse hash, a reutiliza sem chamar o LLM

#### Scenario: Idempotência e continuação
- **WHEN** o processo de avaliação é interrompido e reiniciado
- **THEN** o sistema retoma a partir do último resultado não-cached
- **AND** não re-executa configurações já completas

### Requirement: Relatório tabular consolidado
O sistema SHALL gerar relatório tabular em CSV e visualizações a partir dos resultados.

#### Scenario: Tabela primária de comparação
- **GIVEN** as execuções completas para os 3 modos canônicos
- **WHEN** o relatório é gerado
- **THEN** produz tabela com colunas: modo, n_perguntas, recall_médio, precision_médio, F1_médio, latência_p50, latência_p95, coverage
- **AND** agrega por categoria de pergunta (norm_ref, tema, conceito, artigo) além do total

#### Scenario: Curva F1-vs-α
- **GIVEN** os resultados da ablação de 6 pontos
- **WHEN** o relatório é gerado
- **THEN** produz gráfico de linha com α no eixo X e F1 (médio ± desvio) no eixo Y
- **AND** salva em `data/eval/figures/f1_vs_alpha.png`

#### Scenario: Réplicas para variância
- **GIVEN** a variância natural do LLM
- **WHEN** o usuário solicita réplicas
- **THEN** cada configuração (pergunta, α) é executada 3× com seeds distintas
- **AND** o relatório mostra média ± desvio-padrão para todas as métricas

### Requirement: CLI para orquestração de experimentos
O sistema SHALL expor CLI para executar e analisar experimentos sem código manual.

#### Scenario: Comando completo
- **WHEN** o usuário executa `python scripts/run_evaluation.py --full`
- **THEN** o sistema roda os 3 modos canônicos + ablação de 6 pontos com 3 réplicas sobre o dataset filtrado
- **AND** ao final gera relatório consolidado em `data/eval/results/`

#### Scenario: Comando smoke test
- **WHEN** o usuário executa `python scripts/run_evaluation.py --smoke`
- **THEN** o sistema roda apenas 3 perguntas × 3 modos × 1 réplica (total 9 execuções)
- **AND** valida que o pipeline está configurado corretamente antes de runs longos

#### Scenario: Reprodutibilidade versionada
- **WHEN** o usuário executa qualquer variação
- **THEN** o sistema registra no JSON de saída: hash do commit git atual, versão do prompt, versão do schema do grafo, versão do modelo LLM

### Requirement: Graph metadata instrumentation in evaluation runner
The runner SHALL capture real graph behavior metrics from the retrieval pipeline instead of relying on string matching against `context_raw` formatting.

#### Scenario: Cypher agent metrics captured
- **WHEN** the graph mode or hybrid mode is executed
- **THEN** the runner captures from the pipeline return: list of entities detected by `identify_entity_type`, list of tools selected by the cypher agent LLM, count of norms returned by each tool, total chunks returned
- **AND** these metrics are serialized into `output.graph_metadata` in each run JSON

#### Scenario: Retrieval-level metrics captured
- **WHEN** any mode is executed via `hybrid_retrieve`
- **THEN** the runner captures: number of vector results, number of graph results, subgraph density (edges / nodes² for nodes touched), latency breakdown (vector_ms, graph_ms, merge_ms)
- **AND** these metrics are serialized into `output.graph_metadata` in each run JSON

#### Scenario: Graph metadata available for post-hoc analysis
- **GIVEN** the serialized `graph_metadata` in run JSONs
- **WHEN** the report generator processes evaluation results
- **THEN** it can compute: correlation between `tools_executed` count and F1, correlation between `subgraph_density` and F1, distribution of entity types detected
- **AND** these aggregates are included in the primary report table

### Requirement: End-to-end ablation with LLM (Curva 2)
The system SHALL support running the full query pipeline (retrieval + LLM answer generation) for 6 alpha values over the in-scope dataset, producing F1-answer metrics comparable to the existing retrieval-only ablation (Curva 1).

#### Scenario: Six-point alpha sweep with LLM
- **WHEN** the user requests end-to-end ablation
- **THEN** the system executes each in-scope question under α ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0} with β = 1 − α
- **AND** for each run, invokes the LLM to generate an answer from the retrieved context
- **AND** extracts citations from the LLM answer for comparison with ground truth
- **AND** persists results with mode label `"end-to-end"` or equivalent

#### Scenario: Dual F1-vs-α curves
- **GIVEN** both the retrieval-only ablation results (Curva 1) and the end-to-end ablation results (Curva 2)
- **WHEN** the report is generated
- **THEN** it produces a dual-line plot: Curva 1 (F1-retrieval vs α) and Curva 2 (F1-answer vs α) on the same axes
- **AND** the gap between curves is interpreted as "LLM aproveitamento gap" in the report discussion

#### Scenario: Consistency with existing modes
- **WHEN** the end-to-end ablation is executed
- **THEN** the α=1.0, β=0.0 run is equivalent to the `vector` mode, α=0.6, β=0.4 is equivalent to `hybrid`, and α=0.0, β=1.0 is equivalent to `graph`
- **AND** results from all 6 alphas are stored with the same JSON schema as existing evaluation runs for unified reporting

### Requirement: Comparação lado-a-lado entre backends de candidatos
O harness de avaliação SHALL ser capaz de executar o modo híbrido com cada backend de candidatos (`HYBRID_RETRIEVER_BACKEND=custom` e `graphrag`) sobre o mesmo dataset anotado, produzindo métricas F1/latência diretamente comparáveis entre os dois backends.

#### Scenario: Execução comparativa custom vs graphrag
- **GIVEN** o dataset de 54 perguntas anotadas com o cache determinístico SHA-256 existente
- **WHEN** a avaliação híbrida é executada nos dois backends
- **THEN** cada execução registra o backend usado em seu JSON de saída
- **AND** o relatório consolidado apresenta F1, recall e latência p50/p95 por backend para o mesmo conjunto de perguntas

#### Scenario: Gate de cutover do backend
- **WHEN** os resultados dos dois backends são comparados
- **THEN** o relatório sinaliza aprovação do backend `graphrag` como default somente se F1 não regredir mais de 1 ponto percentual e latência p50 não subir mais de 10% em relação ao backend `custom`
- **AND** a recomendação fica registrada nos resultados mesmo quando o gate reprova o cutover

### Requirement: Ablação pareada de expansão temática direta
A avaliação estrutural SHALL executar recuperação híbrida pareada, sem geração, no mesmo retrato: A inclui `REGULAMENTA` e a via indireta por `DISCUTE_SOBRE`; B retira apenas essa via indireta na expansão temática direta, sem alterar o grafo ou os modos de produção.

#### Scenario: Candidatos exclusivos e compartilhados
- **GIVEN** um tema com normas diretas, indiretas e compartilhadas
- **WHEN** o mesmo par é avaliado
- **THEN** B retira as duas subformas indiretas, via Norma–Artigo e via Chunk–Artigo–Norma, antes da deduplicação e do limite temático
- **AND** a via direta permanece disponível, candidatos compartilhados não são excluídos por origem e não se aplica bônus por proveniência.

#### Scenario: Roteamento e alternativas fixadas
- **WHEN** se avalia uma consulta em que o braço sem a via indireta produz resultado vazio
- **THEN** não há ativação ou substituição diferencial de rota; as entradas e saídas das rotas não tratadas são comuns e determinadas sem olhar o desempenho
- **AND** a rota semântica, quando prevista, é comum e não tem sua própria via indireta desativada; agente, geração e reranking remoto não são acionados
- **AND** sem passagem pelo ramo alvo, os braços produzem o mesmo resultado sob entradas válidas.

### Requirement: Entradas e cortes reprodutíveis
A avaliação SHALL congelar corpus, retrato, entradas, candidatos vetoriais e demais rotas, usar α=0,6 e β=0,4 como parâmetros de ambas as configurações e aplicar a mesma projeção em chunks, fusão e critérios de corte e desempate.

#### Scenario: Limite temático sem ordem no legado
- **WHEN** as listas por origem são preparadas para os braços
- **THEN** a avaliação parte dos candidatos completos antes do limite, deduplica por par Norma–Tema e aplica uma ordem estável comum, agnóstica à origem, antes do mesmo limite de 50 pares por invocação
- **AND** o manifesto distingue esse controle experimental do `LIMIT` sem ordem de produção; não aceita amostra arbitrária pré-limitada.

#### Scenario: Finalização repetível por chunk
- **WHEN** candidatos vetoriais congelados e candidatos do grafo são fundidos
- **THEN** são registrados seus insumos e os pesos efetivos, a regra de ranking é igual nos braços e empates seguem ID estável, sem preferência por origem
- **AND** o ranking é deduplicado e cortado em até cinco chunks, sem reposição ao converter em normas únicas.

### Requirement: Elegibilidade prévia com gabarito canônico versionado
A avaliação SHALL congelar o gabarito e enumerar as exclusões antes de observar saídas, usando como quadro inicial as 54 legislativas do CSV versionado de 127 registros, que incluem 14 temáticas e 5 de artigo.

#### Scenario: Referência normativa ambígua ou incompleta
- **WHEN** o `Embasamento` não fornece um conjunto não vazio de referências normativas inteiramente resolvidas a IDs canônicos inequívocos
- **THEN** o registro é excluído antes dos resultados, com versão, ID baseado na ordem original do CSV e motivo documentado
- **AND** a elegibilidade não é revista por exposição, ranking ou escore.

### Requirement: Gate de acesso e piloto de viabilidade
A avaliação no corpus real SHALL depender de autorização futura explícita e viabilidade somente leitura no mesmo retrato; a rodada completa SHALL depender adicionalmente do limiar pré-fixado do piloto.

#### Scenario: Precondições do retrato não satisfeitas
- **WHEN** autorização, acesso verificável ao mesmo retrato ou viabilidade do protocolo somente leitura não estão estabelecidos
- **THEN** não há execução empírica no corpus real; qualquer conclusão restringe-se ao mecanismo em fixture sintética offline
- **AND** evidências históricas são reportadas separadamente, sem inferência sobre a UNESP.

#### Scenario: Seleção e critério de avanço do piloto
- **WHEN** o piloto é autorizado e viável
- **THEN** seus IDs são fixados antes de rodar, escolhendo as primeiras até seis perguntas temáticas elegíveis na ordem original do CSV, sem sorteio ou seleção por desempenho
- **AND** a rodada completa só avança se ao menos duas das mesmas consultas apresentarem tanto contribuição exclusiva da via indireta após o corte temático, sem obtenção do candidato por outra fonte, quanto mudança na lista ordenada do top-5 convertido a normas únicas
- **AND** o critério é relatado como viabilidade operacional, sem inferir melhora ou significância e sem tuning ou reposição se não passar.

### Requirement: Trilha de candidatos e relatório de efeitos pareados
A avaliação SHALL registrar IDs, rota, proveniência, scores e ranking por consulta e braço, rastrear a entrada e a saída de candidatos exclusivos e reportar métricas pareadas de correspondência ao gabarito, preservando nulos e trade-offs.

#### Scenario: Trilha e exposição independentes do desempenho
- **WHEN** é gerada a trilha de um par
- **THEN** ela identifica os candidatos e respectivas origens antes e depois do limite temático, da projeção em chunks, da fusão, das deduplicações e do top-5, com motivo de saída e indicação de falha versus vazio
- **AND** a exposição é atribuída pela alcançabilidade indireta no ramo tratado antes do limite, sem olhar o ranking ou o desempenho.

#### Scenario: Síntese por consulta, grupo e braço
- **WHEN** os resultados válidos são sumarizados
- **THEN** precisão e recall são calculados sobre normas canônicas deduplicadas dentro dos cinco chunks cortados; o relatório mostra A, B, deltas B−A, melhora, empate e piora por métrica
- **AND** mostra o piloto separadamente e explicita sobreposição, denominadores e perdas no total e nos grupos por exposição e tipo, sem adicionar pares duplicados nem tratar falha como zero
- **AND** norma ausente do gabarito é distinguida de norma irrelevante, e qualquer comparação somente vetorial é reportada à parte, fora do contraste mínimo.

### Requirement: Contrato versionado de pacote congelado para o piloto estrutural
O pacote SHALL declarar sua versão, classe de dados e identidade verificável do retrato e dos insumos comuns aos dois braços. O contrato do produtor futuro SHALL exigir captura única e consistente, explicitamente autorizada em somente leitura, em um retrato imutável.

#### Scenario: Congelamento antes dos rankings
- **WHEN** o pacote é preparado para o piloto
- **THEN** fixa a versão do conjunto de perguntas, o catálogo canônico, o gabarito, as elegibilidades e os motivos de exclusão antes de produzir rankings
- **AND** fixa exatamente os IDs das primeiras até seis perguntas temáticas elegíveis, na ordem original dos registros, sem sorteio, reposição ou tuning
- **AND** identifica, por consulta selecionada, a entrada normalizada, os parâmetros, as entidades e rotas ordenadas, a identidade do extrator e as saídas comuns a A e B.

#### Scenario: Materializações de todos os caminhos no mesmo retrato
- **WHEN** o pacote registra uma invocação de expansão temática direta
- **THEN** preserva os resultados do casamento temático do próprio Neo4j para a origem real, sem recalculá-los em Python, e o conjunto completo de pares Norma–Tema com proveniência antes de `LIMIT 50`
- **AND** cobre a via `REGULAMENTA` e as duas vias por `DISCUTE_SOBRE`, uma via Norma–Artigo e outra via Chunk–Artigo com `BELONGS_TO` para Norma, com chaves estáveis e vínculos auditáveis com chunks
- **AND** materializa, por pergunta, os candidatos vetoriais na ordem da fonte, com IDs e scores, e as demais fontes comuns previstas, vinculadas de modo verificável ao mesmo retrato, inclusive as versões do índice e do modelo vetorial.

### Requirement: Importação offline com verificação positiva de cobertura
O importador/validador SHALL verificar o pacote localmente, sem consultar a origem, e rejeitar insumos incompatíveis ou sem evidência positiva de cobertura do escopo declarado.

#### Scenario: Cobertura atestada inclusive para vazio legítimo
- **WHEN** uma consulta, invocação ou fonte declara retorno completo
- **THEN** o validador confere a cobertura esperada contra o manifesto e a evidência correspondente da origem, inclusive para uma rota sem resultados ou uma via sem pares
- **AND** distingue vazio completo de falha, fonte não prevista e materialização ausente; não transforma falha ou omissão em zero candidatos
- **AND** usa hashes como controle de integridade, nunca como prova isolada de completude ou autorização.

#### Scenario: Pacote incompleto, truncado ou inconsistente
- **WHEN** faltam evidência ou seções obrigatórias, há truncamento não previsto, hashes divergentes, versão ou identidade de código/protocolo incompatível, IDs duplicados, chaves colidentes, vínculos inválidos, confusão de classe de dados ou materialização de outro retrato
- **THEN** o importador rejeita o pacote como apto à comparação, sem repará-lo, reetiquetá-lo ou produzir rankings parciais
- **AND** reporta o motivo sem expor credenciais ou texto desnecessário.

### Requirement: Separação entre validação do pacote e avaliação real
A importação e a validação SHALL ser independentes do replay. Elas SHALL NOT conceder autorização de acesso ou execução real nem enfraquecer a recusa de entradas reais pelo comparador offline existente.

#### Scenario: Verificação do contrato sem acesso à origem
- **WHEN** o importador ou um mapeamento puro para entradas comparáveis é exercitado nesta change
- **THEN** são usados apenas insumos fictícios explícitos, sem rede ou origem, e nenhum dado real é reclassificado como fixture
- **AND** o pacote contém somente os dados indispensáveis ao protocolo, sem credenciais ou cópias de texto dispensáveis.

#### Scenario: Decisões futuras distintas
- **WHEN** se relata a viabilidade do pacote e, se realizado com autorização, o resultado do piloto
- **THEN** pacote inviável, incompleto ou piloto não executado não equivalem a piloto válido abaixo do limiar
- **AND** o limiar continua a exigir pelo menos duas consultas distintas nas quais coexistam contribuição exclusiva indireta após o corte temático de A, sem via direta no insumo nem obtenção por outra fonte, e mudança na lista ordenada de normas únicas obtidas dos até cinco chunks finais
- **AND** o resultado indica viabilidade operacional, não melhora ou significância; a rodada completa, além do limiar, exige autorização separada e o mesmo retrato.

### Requirement: Entrada materializada sintética no comparador estrutural
O comparador SHALL aceitar explicitamente materializações sintéticas validadas do piloto e manter a fixture de grafo funcional, usando o mesmo núcleo de comparação A/B, ranking e escores. O importador SHALL NOT executar ranking ou replay.

#### Scenario: Casamento materializado por invocação
- **WHEN** se executa um pacote sintético admitido com uma ou mais invocações temáticas
- **THEN** o comparador usa as chaves casadas registradas por consulta, ordinal e parâmetro, inclusive temas sem pares, sem refazer casamento por regex ou gerar candidatos a partir de chaves sozinhas
- **AND** preserva agenda, candidatos comuns vetoriais pré-filtro em ordem e demais fontes previstas, pares Norma–Tema completos pré-`LIMIT 50` e proveniências de `REGULAMENTA`, Norma–Artigo e Chunk–Artigo–Norma por `DISCUTE_SOBRE`, com IDs de artigo e ponte quando aplicáveis.

#### Scenario: Vazio atestado versus falha ou omissão
- **WHEN** uma unidade prevista tem retorno completo vazio e evidência válida, ou apresenta falha, ausência de evidência ou truncamento
- **THEN** somente o primeiro caso é admitido como vazio; falha explícita mantém diagnóstico distinto de omissão ou truncamento, e nenhuma dessas recusas produz ranking ou métricas de uma fonte vazia
- **AND** uma fonte fora da agenda não é considerada vazia, ausente ou falha.

### Requirement: Cobertura executável limitada à seleção congelada do piloto
O pacote materializado SHALL preservar a coorte congelada com seu gabarito, elegibilidade, identidade e ordem originais, mas fornecer cobertura executável exatamente para os primeiros até seis IDs temáticos elegíveis em ordem.

#### Scenario: Coorte com elegíveis fora da seleção
- **WHEN** a coorte contém perguntas elegíveis além da seleção do piloto, por tipo ou posição
- **THEN** esses IDs continuam na coorte como fora da cobertura, sem serem contados como falha, vazio ou perda do piloto e sem entrar nos seus denominadores
- **AND** o comparador rejeita IDs duplicados, omitidos, extras ou fora de ordem no conjunto executável, inclusive extras que pertençam legitimamente à coorte.

#### Scenario: Pacote de piloto não autoriza rodada completa
- **WHEN** uma execução ou relatório de rodada completa é solicitado a partir de um pacote somente piloto
- **THEN** a solicitação é recusada mesmo com limiar atingido, autorização simulada ou coincidência dos IDs do piloto com todos os elegíveis
- **AND** a simulação completa existente por fixture, com cobertura apropriada, permanece sujeita ao gate precedente.

### Requirement: Projeção e identidade de conteúdo sem texto de chunk obrigatório
O comparador SHALL preservar projeção por ID estável e deduplicação por equivalência de conteúdo, aceitando descritores materializados sem texto de chunk somente com usabilidade e fingerprint de normalização explicitamente versionados.

#### Scenario: Whitespace e conteúdo repetido
- **WHEN** a projeção encontra chunks vazios ou só com whitespace e o ranking encontra chunks de IDs distintos com conteúdo equivalente
- **THEN** a usabilidade coincide com `bool(text.strip())`; a projeção por norma escolhe o primeiro chunk utilizável na ordem estável de IDs ou registra ausência de chunk, e uma referência explícita inválida não ganha substituto
- **AND** após fusão por ID, dedup usa equivalência de `' '.join(text.split())`, com domínio e codificação definidos no contrato; IDs diferentes não impedem dedup, e conteúdo distinto não é descartado só por compartilhar norma ou proveniência.

#### Scenario: Contrato legado ou evidência insuficiente
- **WHEN** o pacote apresenta digest de formato válido sem evidência confiável do perfil de conteúdo suportado, ou uma combinação incompatível de usabilidade e fingerprint
- **THEN** o pacote não é admitido para replay; não se presume que digest bruto ou descritor v1 represente a normalização requerida
- **AND** a verificação de conformidade sem texto usa vínculo com a unidade e evidência sintética mais casos de referência com texto fictício conhecido, sem alegar que hashes ou recibos demonstram normalização ou completude externa.

### Requirement: Reexecução canônica da entrada sintética congelada
O comparador SHALL selar e verificar a identidade e o conteúdo da entrada admitida e validar o resultado por reexecução pelo fluxo público a partir da entrada congelada, sem confiar em resultados ou materialização fornecidos pelo par.

#### Scenario: Alteração de materialização ou resultado
- **WHEN** o chamador fornece dados preparados arbitrariamente, altera insumos após o congelamento ou apresenta par com materialização, proveniência, score, estado ou ranking adulterado
- **THEN** dados arbitrários não substituem a validação canônica, alterações não se tornam parte do estudo congelado e pares divergentes da reexecução canônica são recusados mesmo com hashes autocoerentes
- **AND** somente resultados canônicos entram no relatório.

#### Scenario: Entrada real mesmo com autorização declarada
- **WHEN** qualquer entrada real é apresentada à importação ou ao comparador, inclusive com autorização, acesso somente leitura, retrato verificado e insumos declarados disponíveis
- **THEN** o fluxo offline recusa a entrada sem consultar origem, reetiquetar como sintética ou executar replay, ranking ou escores
- **AND** o selo do pacote, os recibos e o resultado do piloto não concedem autorização nem atestam que bytes arbitrários são fictícios.

### Requirement: Paridade semântica por braço do piloto estrutural
Para fixtures admitidas semanticamente equivalentes, as duas entradas SHALL produzir os mesmos resultados por braço e a mesma síntese do piloto, preservando o contraste localizado do protocolo estrutural.

#### Scenario: Saturação, proveniências compartilhadas e deduplicação
- **WHEN** ambas as entradas representam a mesma agenda e um conjunto de candidatos equivalente, inclusive mais de 50 pares, ambas as vias indiretas, sobreposição com outras fontes e chunks de conteúdo repetido
- **THEN** somente B remove as vias indiretas da expansão temática direta antes de deduplicar pares e aplicar o corte comum; `REGULAMENTA`, fontes comuns e agenda permanecem preservadas, sem fallback diferencial
- **AND** por braço coincidem candidatos, descartes e motivos, exposição, proveniência, pesos e scores, exclusividade, ordem e top 5, métricas e denominadores, sem exigir igualdade de hashes ou metadados específicos da fonte de entrada.

#### Scenario: Mesmo gatilho operacional do piloto
- **WHEN** se compara a síntese das duas entradas equivalentes
- **THEN** o gate coincide e exige pelo menos duas consultas distintas e válidas nas quais coexistam contribuição indireta exclusiva de A após o corte temático, sem via direta no insumo nem obtenção por outra fonte híbrida, e mudança na lista ordenada de normas únicas dos até cinco chunks finais
- **AND** não agrega sinais de consultas distintas, não indica melhora ou significância e não libera rodada completa com pacote somente piloto.

### Requirement: Produção do pacote do piloto a partir de leitura exclusivamente fictícia
O ensaio SHALL produzir pacote e recibos v2 com uma interface estritamente de leitura, exercitável somente com fixtures, sem driver conectado, rede, credenciais ou ranking no produtor ou na interface.

#### Scenario: Preflight restrito ao cenário fictício
- **WHEN** se inicia a captura com respostas fictícias no formato esperado do Neo4j e uma fonte vetorial fictícia
- **THEN** a captura só prossegue com preflight satisfeito, autorização simulada no escopo correto e prova de leitura simulada para a mesma captura
- **AND** ausência de autorização, escopo incorreto ou ausência de prova de leitura, inclusive quando a autorização simulada existe, impede a admissão e o ranking
- **AND** nenhum desses controles concede autoridade real; uma entrada de perfil real continua recusada mesmo com controles simulados satisfeitos, sem opção de habilitação ou reetiquetagem.

#### Scenario: Coorte e seleção fixadas antes de ambos os braços
- **WHEN** o produtor prepara um piloto a partir de uma coorte fictícia
- **THEN** fixa catálogo canônico, gabarito, ordem original, elegibilidades e motivos de exclusão antes de qualquer ranking
- **AND** cobre exatamente as primeiras até seis consultas temáticas elegíveis na ordem original, sem seleção por resultado ou reposição; elegíveis fora do piloto permanecem na coorte, fora dos denominadores do piloto.

#### Scenario: Materialização única por invocação com entradas comuns
- **WHEN** a agenda congelada inclui uma ou mais invocações temáticas
- **THEN** cada invocação, identificada por consulta, ordinal e parâmetro, preserva uma única leitura consistente dos temas casados, inclusive sem pares, sem recalcular o casamento
- **AND** preserva conjuntos completos pré-`LIMIT 50` para `REGULAMENTA` e para ambas as vias `DISCUTE_SOBRE`, via Norma–Artigo e Chunk–Artigo–Norma, com chaves estáveis de artigo e chunk ponte onde aplicável
- **AND** preserva as demais rotas previstas e os candidatos vetoriais comuns, com IDs, ordem e scores na janela vetorial v2 pré-filtro, todos vinculados à mesma captura.

#### Scenario: Descritores mínimos de chunks
- **WHEN** as fontes da captura referenciam normas, artigos e chunks
- **THEN** o pacote mantém apenas os vínculos e descritores exigidos pelo v2, com usabilidade e fingerprint de texto normalizado conforme o perfil v2
- **AND** o pacote não inclui texto de chunk e não substitui descritores por texto inventado no replay.

### Requirement: Admissão offline com evidência de completude por unidade
O ensaio SHALL verificar a completude por unidade antes de qualquer ranking, confrontando a captura com evidência prévia da origem fictícia e validando o pacote v2 com recibos e pin confiável separados do pacote.

#### Scenario: Respostas paginadas ou materializações comprometidas
- **WHEN** falta uma página, uma página está truncada, um conjunto temático chega pré-limitado, a captura está parcial ou incoerente, ou o retrato é incompatível com o índice ou modelo
- **THEN** a entrada é recusada antes do ranking de qualquer consulta, com diagnóstico da classe da falha
- **AND** contagem derivada das linhas recebidas ou hashes internos recalculados não substituem evidência da sequência, término e cobertura esperada por unidade no cenário fictício.

#### Scenario: Recibo ou pin divergente
- **WHEN** falta um recibo previsto ou o recibo diverge da operação, parâmetros, janela, identidade ou conteúdo esperado, ou quando o pin confiável não corresponde ao registro
- **THEN** a entrada é recusada antes de replay mesmo se o pacote for internamente coerente
- **AND** nenhuma verificação local é apresentada como prova de origem ou completude externa.

#### Scenario: Vazio completo e falha de leitura
- **WHEN** uma unidade esperada não traz linhas
- **THEN** o ensaio admite vazio somente se houver evidência de conclusão sem truncamento e recibo válido para o vazio
- **AND** falha explícita, omissão e falta de prova de completude permanecem distinguíveis e não são tratadas como vazios ou como fonte não prevista.

### Requirement: Resultados reprodutíveis do piloto pelo comparador público
O ensaio SHALL reproduzir localmente três resultados distintos a partir de origem fictícia, usando, após admissão, o mesmo comparador público A/B e o relatório canônico, sem implementar ranking, escore ou limiar alternativos.

#### Scenario: Pacote recusado
- **WHEN** o cenário fictício não satisfaz a captura ou a admissão
- **THEN** o resultado informa recusa e piloto não executado, sem pares, ranking, métricas ou classificação abaixo do limiar.

#### Scenario: Piloto válido abaixo do limiar
- **WHEN** o pacote é admitido, o piloto termina com pares válidos e menos de duas consultas distintas apresentam ambos os sinais
- **THEN** o relatório distingue piloto válido abaixo do limiar de recusa de admissão
- **AND** não soma sinais de consultas diferentes, não substitui consultas e não imputa falhas como zeros.

#### Scenario: Falha depois da admissão
- **WHEN** o pacote é admitido, mas uma falha operacional impede a comparação válida do piloto
- **THEN** o ensaio distingue execução inválida de recusa do pacote e de piloto válido abaixo do limiar.

#### Scenario: Piloto válido atinge o limiar
- **WHEN** pelo menos duas consultas válidas distintas apresentam, cada uma, contribuição exclusiva da via indireta de A após o corte temático, sem via direta no insumo nem obtenção por outra fonte híbrida, e mudança na lista ordenada de normas únicas dos até cinco chunks finais
- **THEN** o relatório identifica os IDs qualificantes e registra limiar atingido apenas como viabilidade operacional fictícia
- **AND** não infere melhora ou significância, não autoriza acesso real e não permite executar ou relatar rodada completa com o pacote somente piloto.
