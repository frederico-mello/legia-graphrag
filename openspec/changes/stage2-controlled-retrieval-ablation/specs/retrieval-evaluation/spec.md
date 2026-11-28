# Spec Delta: retrieval-evaluation

## ADDED Requirements

### Requirement: Estudo controlado do Estágio 2 sobre o protocolo arquivado
O estudo controlado da RQ2 (MOD-02) SHALL reutilizar o harness `src/evaluation/structural_study` e os requisitos de ablação pareada já presentes nesta capability, sem reimplementar o adaptador nem alterar `src/retrieval/`, e SHALL manter sem alteração os parâmetros do protocolo arquivado da #456.

#### Scenario: Parâmetros fixados antes da execução
- **WHEN** o manifesto do Estágio 2 é preparado
- **THEN** ele registra os braços A/B, em que B desativa somente a via indireta `DISCUTE_SOBRE` no ramo `Tema` de `src/retrieval/cypher.py`
- **AND** registra α=0,6/β=0,4, k=5 chunks e ordenação comum antes do `LIMIT 50`
- **AND** registra o gabarito `data/raw/testes-rag-annotated.csv` com SHA-256 `30fb935760d703dc685ee130ed648f89ce365cc686ead0043bab86b289864019`, o quadro de 54 legislativas `in_scope` e os IDs do piloto (até 6 temáticas elegíveis na ordem do CSV)
- **AND** qualquer divergência desses valores em relação ao protocolo arquivado bloqueia a execução, salvo se registrada antes como desvio pré-registrado

#### Scenario: Sem reimplementação
- **WHEN** o estudo é executado em fixture ou, se autorizado, no retrato real
- **THEN** o ranking, o corte e o escore vêm das APIs do harness existente, e não de uma cópia ou de um caminho paralelo
- **AND** o código de produção e o grafo permanecem inalterados

### Requirement: Gate de autorização somente leitura via D3 e escopo do resultado
A execução no corpus real SHALL depender de autorização futura explícita e de leitura somente pelo fluxo D3 (`dump L0 → contêiner efêmero RO + fachada C2 → pacotes L1 assinados GPG`). Sem essa autorização, o resultado SHALL ser classificado apenas como demonstração de mecanismo em fixture sintética.

#### Scenario: Autorização ausente
- **WHEN** não há autorização explícita registrada para a rodada real ou os pacotes D3 não são verificáveis
- **THEN** nenhuma leitura de Neo4j, L0 ou L1 ocorre
- **AND** o relatório declara escopo `synthetic_offline_mechanism_only`, sem inferência sobre a UNESP

#### Scenario: Autorização presente
- **WHEN** a autorização existe e os pacotes L1 passam na verificação de assinatura, hashes e proveniência
- **THEN** ambos os braços usam o mesmo retrato, sem escrita, serviços externos ou chamadas de LLM
- **AND** o piloto e seu limiar continuam a condicionar a rodada completa

### Requirement: Pré-registro congelado antes dos resultados
O estudo SHALL manter um pré-registro datado com hipóteses, operacionalizações, previsões, resultados incompatíveis e indeterminados, rivais, estimando, controle procedimental e multiplicidade declarada. SHALL registrar o SHA-256 do pré-registro no manifesto antes de qualquer execução real e SHALL separar observações já vistas, como exploratórias, das previsões.

#### Scenario: Hash do pré-registro
- **WHEN** uma rodada real é preparada
- **THEN** o manifesto contém o SHA-256 do pré-registro vigente
- **AND** divergência entre o arquivo e o hash bloqueia a comparação

#### Scenario: Observações já vistas
- **WHEN** o relatório cita evidência histórica (O1–O4)
- **THEN** ela aparece em seção separada, rotulada como exploratória, sem ser contada como confirmação de hipótese
- **AND** a afirmação em quarentena de 99,5% de arestas inválidas não é usada

### Requirement: Estimando e controle procedimental pareados
O relatório SHALL apresentar como estimando a média por pergunta de B−A em precisão e em recall das normas anotadas, no retrato congelado e válida só para este sistema. SHALL verificar que B−A é exatamente zero, em frações exatas, nas perguntas não expostas. SHALL apresentar contagens de melhora, empate e piora separadas por grupo exposto e não exposto, sem teste de significância.

#### Scenario: Controle procedimental violado
- **WHEN** alguma pergunta não exposta apresenta B−A diferente de zero em precisão ou recall
- **THEN** a rodada é marcada como erro de protocolo e não é interpretada como efeito
- **AND** o caso é registrado na tabela de desvios com data, motivo e responsável

#### Scenario: Síntese descritiva por grupo
- **WHEN** os pares válidos são sumarizados
- **THEN** o relatório mostra a média de A, de B e de B−A por métrica, no total e por grupo exposto e não exposto, com os denominadores
- **AND** mostra contagens de melhora/empate/piora por grupo, sem valor-p, intervalo inferencial ou correção post hoc

### Requirement: Robustez da interpretação do grupo exposto
O relatório SHALL decompor, para cada pergunta exposta, o ΔP em Δ|R∩G| e Δ|R∖G| (B−A), em que R são as normas canônicas recuperadas nos 5 chunks finais e G as normas anotadas. SHALL agregar as contagens de melhora, empate e piora por componente temático, pela regra de atribuição fixada no pré-registro, e SHALL declarar o número de componentes como estimativa do número efetivo de casos independentes.

#### Scenario: Decomposição do ganho de precisão
- **WHEN** o relatório apresenta ΔP para as perguntas expostas
- **THEN** cada pergunta exposta traz Δ|R∩G| e Δ|R∖G| (B−A) ao lado de ΔP
- **AND** se todo ΔP > 0 do grupo exposto vier de perguntas com Δ|R∩G| = 0 (ganho só pela saída de normas não anotadas), a H2a é registrada como indeterminada, porque “não anotada” não equivale a irrelevante

#### Scenario: Agregação por Tema exposto
- **WHEN** as contagens de melhora/empate/piora do grupo exposto são sumarizadas
- **THEN** cada pergunta exposta tem E(q), o conjunto ordenado dos IDs de `Tema` com pares de origem indireta no perfil do braço A antes do `LIMIT 50`, unido sobre todas as rotas `direct:tema` e calculado sem consultar métricas
- **AND** as perguntas cujos E(q) se intersectam formam componentes temáticos conexos, e cada pergunta entra uma única vez no seu componente
- **AND** o relatório apresenta, por métrica, as contagens e a direção de cada componente (melhora se melhora > piora, piora se piora > melhora, misto se melhora = piora > 0, empate se todas empatam), com o número de componentes, de Temas distintos e de perguntas multitema
- **AND** declara que perguntas do mesmo Tema compartilham os mesmos pares tema–artigo indiretos e que o número efetivo de casos independentes se aproxima do número de componentes temáticos
- **AND** se todas as perguntas expostas com delta ≠ 0 na métrica da hipótese estiverem em um único componente, o resultado é registrado como indeterminado para generalização dentro do corpus

#### Scenario: Pergunta multitema
- **WHEN** uma pergunta exposta tem |E(q)| ≥ 2, por um padrão que casa vários `Tema` ou por várias rotas `direct:tema`
- **THEN** seu delta é contado uma única vez, no componente que contém todos os Temas de E(q), e nunca em cada Tema nem só no último ramo executado
- **AND** na tabela descritiva por Tema ela aparece marcada como multitema em cada um de seus Temas, sem papel de decisão
- **AND** um componente com perguntas que melhoram e pioram em igual número é classificado como misto, sem que suas perguntas sejam reclassificadas

### Requirement: Registro de desvios
Todo desvio do pré-registro ou do protocolo SHALL ser registrado com data, motivo, responsável e impacto antes da interpretação do resultado afetado.

#### Scenario: Desvio após o congelamento
- **WHEN** uma exclusão, rota, parâmetro ou correção difere do pré-registrado
- **THEN** uma linha de desvio é adicionada antes de interpretar o resultado afetado
- **AND** resultados afetados por desvio não registrado não são interpretados
