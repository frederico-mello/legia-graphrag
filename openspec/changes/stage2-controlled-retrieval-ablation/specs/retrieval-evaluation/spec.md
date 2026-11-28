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
O relatório SHALL apresentar como estimando a média por pergunta de B−A em precisão e em recall das normas anotadas, no retrato congelado e válida só para este sistema. SHALL verificar que B−A é exatamente zero, em frações exatas, nas perguntas não expostas. Na coorte primária histórica de 54 `in_scope`, SHALL apresentar contagens de melhora, empate e piora separadas por grupo exposto e não exposto, sem teste de significância.

#### Scenario: Controle procedimental violado
- **WHEN** alguma pergunta não exposta apresenta B−A diferente de zero em precisão ou recall
- **THEN** a rodada é marcada como erro de protocolo e não é interpretada como efeito
- **AND** o caso é registrado na tabela de desvios com data, motivo e responsável

#### Scenario: Síntese descritiva por grupo
- **WHEN** os pares válidos da coorte primária histórica de 54 `in_scope` são sumarizados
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

### Requirement: Coorte suplementar B-11 com regra R2_B2 e permutação exata por componente
O estudo SHALL admitir a coorte suplementar `data/raw/testes-rag-tema-11.csv` (SHA-256 `b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223`) com piloto em 6 `Tema`, regra `R2_B2` e enumeração de sinais em $C_{\text{val}}$ componentes ($7 \le C_{\text{val}} \le 11$, fail-closed se $< 7$) sob $\alpha_{\text{Bonf}} = 0{,}025$, condicionada a $H_0^{\text{inv}}$ com fallback descritivo, preservando a coorte de 54 `in_scope` e `src/retrieval/`.

#### Scenario: Congelamento e piloto estratificado da coorte suplementar B-11
- **WHEN** a coorte suplementar B-11 é carregada a partir de `data/raw/testes-rag-tema-11.csv`
- **THEN** o manifesto verifica o SHA-256 `b9acf0ea4b4403a7caaccc720eb9536c3b65f853888de93f6f20993a452ec223`, as 22 perguntas expostas ($m = 2$ por tema nos 11 temas com `|E(q)| = 1` e 22 normas distintas, excluindo `estudos` antes dos dados para preservar `src/retrieval/`) e os 8 controles não expostos (`CTRL-01..CTRL-08` com `B−A = 0` exato)
- **AND** seleciona os 6 pilotos D4 estratificados em 6 `Tema` distintos (`PES-01`, `NOR-01`, `FUN-01`, `LIC-01`, `REC-01`, `ATE-01`) sob o limiar de ≥ 2 consultas com contribuição exclusiva indireta e mudança no top-5
- **AND** aplica a regra pré-registrada `reference_not_in_catalog` às normas de 2025 (`Por 48/2025` em `CRE-02` e `Res 13/2025` em `DIR-02`, fora do piloto) sem substituição pós-dados caso ausentes no corte L1 autorizado
- **AND** preserva inalterados `data/raw/testes-rag-annotated.csv` (54 `in_scope`, 100% descritivo e sem valor-p) e todo o diretório `src/retrieval/`

#### Scenario: Regra operacional descritiva R2_B2 para H2a na coorte suplementar
- **WHEN** os pares expostos da coorte suplementar B-11 são avaliados para H2a
- **THEN** a previsão operacional `R2_B2` exige cumulativamente média de ΔP ≥ 0, `melhora ≥ piora`, saldo líquido global ∑Δ|R∩G| > 0, pelo menos 2 componentes temáticos com saldo líquido positivo em Δ|R∩G| (`C_hit+ ≥ 2`) e maioria direcional por componente (`C_hit+ > C_hit-`)
- **AND** se a média de ΔP > 0 sem satisfazer `R2_B2`, H2a é registrada como indeterminada

#### Scenario: Teste exato de permutação de sinais com Bonferroni exclusivo da coorte B-11
- **WHEN** os resultados da coorte suplementar B-11 são sumarizados para H2a e H2b com $7 \le C_{\text{val}} \le 11$ componentes válidos não vazios (caso nominal $C_{\text{val}} = 11$)
- **THEN** o relatório computa e declara o diagnóstico pré-registrado de acoplamento entre componentes (sem consultar métricas: fração de pares de componentes distintos com sobreposição de normas nos pools top-50 temáticos e top-5 finais em A/B, índice de Jaccard por par e inspeção descritiva de assimetria de $\bar{d}_c$)
- **AND** executa a enumeração computacionalmente exata e determinística (sem semente aleatória) das $2^{C_{\text{val}}}$ inversões de sinais ($2^{11} = 2.048$ no caso nominal) sob a distribuição de referência explícita $H_0^{\text{inv}}$ de invariância conjunta às inversões independentes de sinais, sobre $\bar{d}_c = \frac{1}{m_c} \sum_{q \in c} d_q$ exclusivamente para os 2 contrastes primários: $\Delta|R\cap G|$ em H2a e $\Delta R$ em H2b
- **AND** avalia contra $\alpha_{\text{Bonf}} = 0{,}05 / 2 = 0{,}025$ bilateral (piso $p_{\min}(C_{\text{val}}) = 2 / 2^{C_{\text{val}}}$, de $0{,}000977$ em $C_{\text{val}} = 11$ até $0{,}015625$ em $C_{\text{val}} = 7$) rotulando explicitamente todo valor-p como condicional a $H_0^{\text{inv}}$
- **AND** reporta $C_{\text{val}}$, $m_c$ por componente, ΔP por componente e os valores-p direcionais apenas de forma descritiva/complementar, mantendo a coorte primária histórica de 54 `in_scope` sem nenhum valor-p

#### Scenario: Condicionamento a H0_inv e fallback descritivo quando invariância não é justificável
- **WHEN** a coorte suplementar B-11 é interpretada sob o desenho determinístico A/B e seleção deliberada de perguntas (sem randomização que torne trocas $A \leftrightarrow B$ equiprováveis)
- **THEN** o relatório declara explicitamente que média zero ($\mathbb{E}[\bar{d}_c] = 0$) não implica simetria nem invariância conjunta, que pools de candidatos podem sobrepor-se entre componentes mesmo com $E(q)$ e $G$ disjuntos, e que a calibração da seção 8.4 (estimativas externas não verificadas; não constituem calibração estabelecida) se restringe exclusivamente ao gerador sintético simulado
- **AND** se o diagnóstico pré-registrado revelar sobreposição substancial de pools de candidatos entre componentes distintos ou assimetria estrutural incompatível com $H_0^{\text{inv}}$, os valores-p da enumeração $2^{C_{\text{val}}}$ são rebaixados a análise de sensibilidade descritiva sem declaração formal de significância, prevalecendo exclusivamente a síntese descritiva pareada e `R2_B2`

#### Scenario: Perda de perguntas, componentes parciais e piso fail-closed na coorte B-11
- **WHEN** exclusões de elegibilidade (`structural_inputs.freeze_cohort`, como `reference_not_in_catalog`), falhas de par ou fusões de componentes conexos por perguntas multitema alteram o número efetivo de componentes válidos não vazios $C_{\text{val}}$
- **THEN** componentes parciais com uma pergunta válida ($m_c = 1$) são mantidos com $\bar{d}_c = d_q$ e peso $1 / C_{\text{val}}$ sem imputação nem substituição pós-dados, componentes vazios ($m_c = 0$) são descartados sem padding e perguntas multitema válidas ($|E(q)| \ge 2$) fundem seus temas em um único componente conexo
- **AND** se $C_{\text{val}} < 7$ (onde $p_{\min} \ge 2 / 64 = 0{,}03125 > \alpha_{\text{Bonf}} = 0{,}025$), o teste de permutação não é executado, nenhum valor-p é emitido e a coorte recai em relato estritamente descritivo (mantendo `R2_B2`), registrando a inferência como indeterminada por componentes válidos insuficientes
- **AND** se $C_{\text{val}} > 11$, a interpretação inferencial é bloqueada até registro explícito de desvio na seção 7 do pré-registro
