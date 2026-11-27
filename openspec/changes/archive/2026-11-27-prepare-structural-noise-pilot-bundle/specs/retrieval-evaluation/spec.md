# Spec Delta: retrieval-evaluation

## ADDED Requirements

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
