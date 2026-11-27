# Spec Delta: retrieval-evaluation

## ADDED Requirements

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
