# Design

## Context

Em `5268f0af4f58fefdbf95097cf71390e6e1910051`, `structural_pilot_bundle.py` valida e congela pacote e recibos v2; `structural_retrieval.py` e `structural_study.py` fornecem admissão, replay e relatório públicos. `docs/evaluation/structural-pilot-bundle.md` descreve o contrato do produtor e a evolução para v2. A seção histórica que descreve incompatibilidade com `91139c6` não descreve o código integrado atual. A distinção entre a base versionada e a evidência local da tarefa 3.2 consta na proposta; nenhum insumo desta change depende de arquivos da worktree 115.

## Goals / Non-Goals

**Goals:** exercitar a cadeia completa com cenários fictícios independentes e diagnosticar em qual fronteira uma entrada foi recusada. Preservar o contrato v2 e o método A/B como oráculos de admissão e comparação, respectivamente.

**Non-Goals:** criar leitor conectado, interface genérica de execução Cypher, caminho de ativação real, formato novo de pacote ou método de avaliação paralelo. O ensaio não verifica o comportamento de um servidor Neo4j nem autentica uma origem real.

## Decisions

### D1. Sessão fictícia de leitura, anterior à captura

Definir operações tipadas e parametrizadas de leitura da agenda experimental, em vez de expor execução arbitrária de consultas, escrita ou conexão. As implementações do ensaio leem respostas de fixtures no formato esperado de registros Neo4j, e uma fonte vetorial fictícia devolve candidatos e a identidade da fonte. Não instanciar driver, carregar credenciais, abrir rede, executar Cypher ou computar embeddings. Testar tanto a interface de leitura quanto o produtor diretamente, sem precisar acionar o comparador.

Um preflight local exige autorização **simulada** vinculada ao escopo (identidade e operações previstas) e evidência **simulada** de leitura bem-sucedida para a mesma sessão de captura. Permissão declarada, prova ausente ou prova de outro escopo não bastam. Preflight, escopo e prova pertencem à fronteira do ensaio e não introduzem campos no contrato fechado v2. Não usar `Access` do comparador como substituto desse controle: o gate existente não confere autoridade real e permanece independente. Recusar perfil real mesmo com preflight simulado, sem `allow-real` nem reetiquetagem.

### D2. Uma captura coerente, sem pré-seleção por candidato

Selar a versão e ordem do quadro fictício, catálogo canônico, gabarito, elegibilidades e motivos de exclusão antes do replay. Selecionar exatamente as primeiras até seis temáticas elegíveis em ordem original e manter a coorte inteira, sem novo sorteio, tuning ou reposição. Cobrir somente esses IDs na agenda de captura.

Usar uma única identidade de captura imutável para grafo, catálogo, vetor e páginas. Em cada invocação temática, identificada por consulta, ordinal e parâmetro, ler uma vez os temas casados e vincular as três vias ao mesmo resultado e retrato, incluindo chaves de temas sem pares. As respostas representam a operação esperada do Neo4j, não uma lista derivada por regex Python nem um replay do legado que retorna `DISTINCT` e `LIMIT 50` em `src/retrieval/cypher.py`. Preservar todas as linhas de proveniência antes do corte: `REGULAMENTA`, `DISCUTE_SOBRE` via Norma–Artigo e via Chunk–Artigo–Norma (`BELONGS_TO`), com chaves estáveis de artigo e chunk ponte quando aplicável. Manter as outras rotas previstas e os candidatos vetoriais comuns em ordem, com IDs e scores, na janela v2 pré-filtro (até 10, inclusive abaixo do mínimo).

Produzir os inventários mínimos de artigos e chunks vinculados às normas. Reutilizar `describe_chunk_content` para gerar usabilidade e fingerprint do perfil `structural-chunk-content/v1` a partir de texto fictício conhecido. Serializar apenas os descritores exigidos pelo v2, nunca texto de chunk. Identificar separadamente o contrato (`fixture:contract/v2`) e a revisão do comparador no `Manifest`.

### D3. Completude verificável antes do replay

Separar pacote, registro v2 de recibos e pin de confiança. Na simulação, a evidência de origem fica ancorada em expectativas preparadas a partir da fixture integral, fora do fluxo que entrega páginas ao produtor: identidade e escopo, operação e parâmetros, janela esperada, sequência e término das páginas e referência de cobertura/conteúdo por unidade. O ensaio coteja essa evidência com as respostas observadas antes de liberar o replay. O registro atesta as unidades v2 com operação, parâmetros, janela, estado, contagem e digest das linhas; seu pin é entregue por configuração local de confiança, não calculado do recibo recebido para aprová-lo. Para via temática, a janela é sem limite, mesmo quando a fixture excede 50 pares; o corte pertence ao comparador. O oráculo fictício deve detectar, por exemplo, a última página omitida mesmo que se recalculem os hashes do pacote.

Um retorno completo sem linhas precisa da mesma prova positiva de conclusão e recibo que um retorno não vazio. Distinguir vazio atestado, falha explícita, página/unidade faltante ou truncada e operação fora da agenda. Rejeitar a captura inteira se houver perda de páginas, mistura de capturas, vínculo incompatível de índice/modelo com o retrato, preflight não satisfeito ou divergência de recibo/pin. Não preencher lacunas com listas vazias nem aceitar contagem calculada só da resposta recebida como evidência de completude.

Encaminhar pacote e recibos v2 com o pin independente a `freeze_bundle`, e a evidência selada e o `Manifest` correspondente a `Study.from_materialized`. Só após todos os controles de captura e admissão executar `run_pilot` (via `replay_materialized_pair`) e `describe`, que revalida os pares por replay canônico. Não assumir que o importador sozinho verifica paginação, autorização ou origem; não contornar sua validação por um `Prepared` fabricado, nem duplicar o ranking.

### D4. Estados do ensaio e limite de interpretação

Registrar a decisão da admissão separadamente do relatório público de piloto. Captura ou pacote recusado produz diagnóstico de etapa e motivo, sem pares, escores ou métricas; também se aplica quando a recusa impede que um pacote seja emitido. Para pacotes admitidos, usar cenários predeterminados e o limiar devolvido pelo relatório canônico. Incluir um caso válido abaixo do limiar no qual sinais em consultas diferentes não se somam e um caso que atinge o limiar, com dois IDs válidos distintos que exibem ambos os sinais. Se um par admitido falhar na execução, não converter a falha em vazio ou em piloto válido abaixo do limiar. Manter elegíveis fora da seleção como não cobertos e fora dos denominadores do piloto. Nenhum resultado inicia rodada completa.

## Risks / Trade-offs

- **Autocoerência confundida com origem:** o exercício verifica a captura contra um universo fictício conhecido. Hashes, contagens e pin não provam a verdade sobre uma origem externa ou a natureza fictícia de bytes arbitrários.
- **Fixture confundida com compatibilidade do servidor:** formato esperado de respostas não demonstra versão, semântica de casamento do Neo4j, fechamento de leitura ou isolamento. Conexão, privilégios, semântica e compatibilidade Neo4j e consistência/identidade do retrato com índice e modelo requerem verificação e autorização separadas. Não se presume sua disponibilidade, nem avaliador ou prazo.
- **Remover texto sem preservar deduplicação:** usar o helper e vetores de referência do perfil v2, inclusive equivalência por whitespace e conteúdo inutilizável, sem inventar textos no replay.
- **Limiar confundido com ganho:** o resultado é de viabilidade operacional em fixtures, sem evidência de melhora, significância ou efeito no corpus real.

## Migration Plan

Nenhuma migração ou implantação. O futuro ensaio será opt-in e local; sua remoção não exige conversão de pacotes nem alteração das rotas do comparador. V1 permanece legado de importação, sem conversão implícita para replay.
