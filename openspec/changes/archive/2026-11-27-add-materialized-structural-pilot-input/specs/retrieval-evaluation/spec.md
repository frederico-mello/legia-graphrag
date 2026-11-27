# Spec Delta: retrieval-evaluation

## ADDED Requirements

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
