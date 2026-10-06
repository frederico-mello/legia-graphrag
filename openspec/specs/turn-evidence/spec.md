# turn-evidence Specification

## Purpose
Define evidências recuperadas e estado de conclusão de cada turno em um contrato estável, distinguindo a identidade normativa da identidade opcional do chunk e permitindo relacionar os dados à mensagem correspondente.

## Requirements

### Requirement: Resultado registra status e critérios de cada turno
O sistema SHALL registrar para cada turno um payload com `turn_id`, `status`, `evidencias` e `filtros_usados`. O status SHALL distinguir `com_evidencias`, `sem_resultados_apos_busca_concluida` e `erro_ou_consulta_nao_concluida`, sem tratar falha ou consulta incompleta como ausência de resultados.

#### Scenario: Busca concluída com evidências
- **WHEN** a consulta termina e retorna um ou mais itens recuperados
- **THEN** o payload registra `status=com_evidencias`, as evidências, o `turn_id` e os filtros usados

#### Scenario: Busca concluída sem resultados
- **WHEN** a consulta termina com zero itens recuperados
- **THEN** o payload registra `status=sem_resultados_apos_busca_concluida`, a busca realizada e os filtros usados

#### Scenario: Consulta falha ou não é concluída
- **WHEN** a execução falha ou não chega à conclusão da busca
- **THEN** o payload registra `status=erro_ou_consulta_nao_concluida` e preserva o que foi procurado e os filtros conhecidos
- **AND** o resultado não é apresentado como ausência de resultados

#### Scenario: Falha exibe a mensagem segura no chatbot
- **WHEN** o payload registra `status=erro_ou_consulta_nao_concluida` e o texto devolvido pelo passo de geração é o de ausência de resultados
- **THEN** a interface exibe a mensagem segura do payload no chatbot, antes do texto de ausência
- **AND** a troca é condicionada ao status: com `sem_resultados_apos_busca_concluida` o texto de ausência continua sendo exibido, porque ali a busca concluiu de fato sem itens

#### Scenario: Texto de score baixo mantém `com_evidencias` (decisão mantida)
- **WHEN** a busca conclui com itens, mas a média de scores fica abaixo do limiar do passo de geração e a resposta é o texto "Não encontrei informações confiáveis sobre ..."
- **THEN** o payload mantém `status=com_evidencias` e o texto é exibido sem substituição
- **AND** esse produtor permanece como está por decisão: o texto admite baixa relevância em vez de declarar ausência de resultados, então ele não é tratado como texto de ausência nem como falha

### Requirement: Adaptador de recuperação não converte falha em lista vazia
Nenhum adapter de recuperação SHALL converter exceção em lista vazia. Cada adapter SHALL registrar a exceção com log e devolver o marcador de falha `None`, distinto de `[]` (busca concluída sem itens); a fronteira que compõe as fontes SHALL consumir cada fonte isoladamente, gravando `falhou` para a fonte afetada sem interromper as demais. Uma busca concluída sem resultados SHALL continuar sendo um estado válido.

#### Contrato por adapter

| Adapter | Contrato |
|---|---|
| `hybrid._vector_search` | exceção capturada e logada no próprio adapter; devolve `None` (marcador de falha), nunca `[]` |
| `hybrid._graphrag_vector_candidates` | mesma regra; embedding vazio também devolve `None`, pois a busca nem foi executada |
| `hybrid._do_vector_search_for_hybrid` | mesma regra; falha de embedding ou de backend devolve `None` e preserva o `None` vindo do adapter chamado |
| `entities.fulltext_search_normas` | exceção capturada e logada; devolve `None` |
| `entities.fulltext_search_conceitos` | exceção capturada e logada; devolve `None` |
| `entities.search_norms_via_themes` | exceção capturada e logada; devolve `None` |
| `entities.search_by_keywords` | exceção capturada e logada; devolve `None` |
| `entities.search_chunks_fulltext` | exceção capturada e logada; devolve `None` |
| `hybrid._fulltext_index_exists` (sonda, isenta) | degrada para `False` mantendo o log; decide apenas qual retriever usar, não é resultado de busca |
| `entities._ensure_chunk_fulltext_index` (sonda, isenta) | degrada mantendo o `logger.warning`; criação de índice é preparação, não resultado de busca |

A isenção das duas sondas é válida somente enquanto elas mantiverem o log da falha.

#### Composição das fontes
`entities.semantic_fallback` SHALL consumir cada future isoladamente: a falha de uma fonte grava `resultado_por_fonte[fonte] = falhou` e as demais fontes continuam sendo combinadas. Essa captura por future é a defesa para uma exceção não prevista na composição e SHALL afetar somente o slot daquela fonte, nunca a consulta inteira.

#### Scenario: Falha do adapter vetorial sem resultados
- **WHEN** o driver levanta exceção dentro de `_vector_search` e nenhuma outra fonte retorna itens
- **THEN** a fonte `vector` fica registrada como `falhou` em `resultado_por_fonte`
- **AND** o payload registra `status=erro_ou_consulta_nao_concluida`, e não `sem_resultados_apos_busca_concluida`
- **AND** o payload traz `mensagem` segura, sem exceção, stack trace ou detalhe interno

#### Scenario: Uma fonte semântica fora do ar não derruba a consulta
- **WHEN** uma das buscas executadas em paralelo pelo `semantic_fallback` lança exceção
- **THEN** somente aquela fonte é registrada como `falhou` e as demais seguem combinadas normalmente
- **AND** a exceção não se propaga para fora do fallback

#### Scenario: Busca concluída sem resultados continua válida
- **WHEN** a consulta conclui com todas as fontes em `ok` ou `vazio` e zero itens recuperados
- **THEN** o payload registra `status=sem_resultados_apos_busca_concluida`

### Requirement: Evidência registra o resultado por fonte
O payload SHALL conter `resultado_por_fonte`, mapa `fonte -> ok|vazio|falhou` apenas com as fontes efetivamente executadas, distinguindo busca concluída vazia de falha. O payload SHALL conter `mensagem`, com texto seguro quando o status é `erro_ou_consulta_nao_concluida` e vazia nos demais status. As contagens de itens em `metadata["sources"]` não SHALL ser usadas como registro de cobertura, porque vazio e falha ambas contam zero.

#### Scenario: Fonte falhou e fonte concluiu vazia
- **WHEN** uma fonte falha e outra conclui a busca sem itens
- **THEN** `resultado_por_fonte` registra `falhou` para a primeira e `vazio` para a segunda

#### Scenario: Fonte não executada
- **WHEN** uma fonte não é executada na consulta (por configuração ou por não ser chamada)
- **THEN** essa fonte não aparece em `resultado_por_fonte`

### Requirement: Evidência separa identidade normativa e identidade do chunk
Cada evidência SHALL conter `norma_tipo`, `norma_numero`, `norma_id`, `score` e `trecho`, e MAY conter `chunk_id`. `norma_id` SHALL identificar a norma; `chunk_id` SHALL identificar o chunk e não poderá ser usado como substituto de `norma_id`.

#### Scenario: Evidência identificada com chunk
- **WHEN** um resultado contém identificação normativa e identificação de chunk
- **THEN** a evidência expõe separadamente os campos normativos e `chunk_id`

#### Scenario: Evidência sem identificador de chunk
- **WHEN** um resultado não disponibiliza identificação de chunk
- **THEN** a evidência continua identificando a norma por `norma_id` e não inventa um `chunk_id`

#### Scenario: Identidade de chunk sobrevive à troca de fonte no ranking
- **WHEN** o ranking reclassifica a fonte de um resultado que tinha identidade de chunk (o fallback semântico em chunks, por exemplo, sai como `chunk` e entra como `graph`)
- **THEN** a evidência continua expondo `chunk_id` e `norma_id` separados, sem promover `id` ambíguo a identidade

#### Scenario: Deduplicação preserva identificação normativa disponível
- **WHEN** o vencedor da deduplicação tem o maior score e campos normativos vazios, e o perdedor os traz em campos planos ou dentro de `metadata`
- **THEN** o vencedor recebe os campos normativos que lhe faltavam, sem trocar o vencedor nem alterar nenhum score

### Requirement: Evidência mantém score de ranking e trecho limitado
O `score` de cada evidência SHALL ser o score que ranqueou o item: `hybrid_score` quando existir, senão o score do caminho de recuperação. O `trecho` SHALL ter no máximo 400 caracteres e indicar truncamento com reticências quando o conteúdo exceder esse limite; truncar o trecho não poderá truncar `norma_id` nem os demais campos de identificação.

#### Scenario: Item ranqueado por score híbrido
- **WHEN** o item possui `hybrid_score`
- **THEN** a evidência registra esse score, mesmo que outro score do caminho também esteja presente

#### Scenario: Item sem score híbrido
- **WHEN** o item não possui `hybrid_score`
- **THEN** a evidência registra o score usado pelo caminho que produziu o item

#### Scenario: Trecho excede limite
- **WHEN** o texto-fonte possui mais de 400 caracteres
- **THEN** o `trecho` tem no máximo 400 caracteres e termina com reticências
- **AND** os campos normativos permanecem integrais

### Requirement: Turno de evidências corresponde à mensagem do assistente
O sistema SHALL permitir relacionar o payload de evidências à mensagem do assistente correspondente por meio do ID da mensagem, preservando o payload de cada turno no estado da sessão.

#### Scenario: Mensagem do assistente identifica seu turno
- **WHEN** uma mensagem do assistente é associada a um turno de consulta
- **THEN** o ID da mensagem permite localizar o payload daquele `turn_id` no estado da sessão sem depender de payload arbitrário serializado na mensagem

#### Scenario: Vários turnos na mesma sessão
- **WHEN** uma sessão contém múltiplos turnos de consulta
- **THEN** as evidências e filtros de cada turno permanecem associados ao respectivo ID de mensagem, sem sobrescrever os demais turnos
