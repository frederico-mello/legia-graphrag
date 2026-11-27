# Spec Delta: retrieval-evaluation

## ADDED Requirements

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
