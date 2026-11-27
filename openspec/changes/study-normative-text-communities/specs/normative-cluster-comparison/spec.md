# Spec Delta

## Purpose

Permitir uma comparação reproduzível e auditável entre agrupamentos textuais de normas e comunidades formadas por relações normativas documentadas, com limites de interpretação explícitos.

## ADDED Requirements

### Requirement: Regras operacionais congeladas antes do sorteio
O fluxo SHALL executar sorteio, vetorização e comparação empírica somente com as regras operacionais versionadas já congeladas e registradas, e SHALL registrar no manifesto a versão e o hash do documento de regras e do léxico de busca. A validação SHALL consumir cópias congeladas versionadas independentes do documento vivo em `openspec/changes/`, preservando a cópia da v1 quando a v2 for emitida.

#### Scenario: Archive ou edição do documento vivo não altera a referência congelada
- **WHEN** a cópia da versão congelada em vigor está íntegra e o documento vivo é editado ou movido para `openspec/changes/archive/`
- **THEN** a guarda e a verificação do léxico leem a cópia congelada em vigor, sem depender do documento vivo nem do caminho do change
- **AND** essa edição ou movimentação, por si só, não causa recusa de integridade nem autoriza sorteio ou execução empírica com v1

#### Scenario: Cópia congelada ausente ou alterada
- **WHEN** a cópia congelada não está disponível ou seu hash diverge do congelado
- **THEN** o fluxo recusa antes de reservar diretório ou produzir saída, explica o motivo e não usa o documento vivo ou arquivado como substituto

#### Scenario: Portão documental reaberto depois da v1
- **WHEN** a etapa (i) foi concluída e 0.1 está reaberta para reconferência documental sobre os mesmos bytes congelados da v1
- **THEN** a abertura não invalida a etapa (i), não altera o hash da v1 e não bloqueia a verificação do léxico na etapa (ii)
- **AND** a emissão da v2 fica bloqueada enquanto 0.1 estiver aberta, exigindo na 0.6 a conferência dos bytes finais preparados para a v2, conforme a cadeia de congelamento de `regras.md`, seção 1

#### Scenario: Regras não congeladas
- **WHEN** uma execução **empírica sobre o corpus real** tentou sortear, vetorizar ou comparar com regras ainda em rascunho, ou com parâmetros escolhidos depois de observar resultado
- **THEN** o fluxo recusa a execução e registra o bloqueio, sem produzir resultado empírico
- **AND** a vetorização e a comparação **sintéticas**, usadas como fixture de teste, não são abrangidas por este cenário: elas seguem o cenário "Vetorização com retrato sintético", e a saída sintética não é resultado do estudo
- **AND** o mesmo bloqueio vale quando o léxico de busca não está congelado, porque o congelamento do léxico é um elo próprio da cadeia de congelamento de `regras.md` (seção 1), e não acompanha o congelamento do documento de regras

#### Scenario: Vetorização com retrato sintético
- **WHEN** a vetorização ou a comparação é executada com retrato sintético, em teste de integração
- **THEN** a saída é fixture de teste, não é resultado do estudo, e não satisfaz a exigência de regras congeladas, que se refere ao fluxo empírico sobre o corpus real

#### Scenario: Regras congeladas
- **WHEN** uma execução inicia com o documento de regras, o léxico e os parâmetros já congelados
- **THEN** o manifesto registra a versão, o hash do documento de regras, o hash do léxico e os parâmetros efetivos antes de qualquer resultado
- **AND** o sorteio e a execução empírica exigem a versão 2 do documento de regras, emitida com o escopo da leitura na revisão humana já decidido e com a cadeia de congelamento de `regras.md` (seção 1) concluída, e recusam a versão anterior
- **AND** a referência à versão 2 (constante de hash e versão no bloco de congelamento) **só passa a existir depois da emissão concluída**, de modo que a guarda do sorteio pressupõe a cadeia de congelamento concluída sem precisar verificá-la, e uma emissão interrompida não libera o sorteio

#### Scenario: Mecanismo versionado sem ativação implícita
- **WHEN** o mecanismo fechado da 0.6 recebe X identificado e o documento vivo externo com hash esperado
- **THEN** verifica identidade e condições de X, registro observável da seção 12 e reconstrução exata de X sem o bloco, antes da cópia exclusiva e da conferência de hash/léxico da cópia
- **AND** não aceita destino livre ou callbacks de validação, não prova ato manual pelo hash e devolve recibo inativo; falha remove somente a própria cópia comprovada
- **AND** sem qualquer metadado ativador v2 mantém v1; metadado v2 parcial/inválido ou cópia ausente/divergente recusa sem fallback; cópia isolada não ativa
- **AND** o ramo v2 registra `emitida_em_utc` em `congelamento.regras`, além de versão/hash/commit de X/cópia; rótulos legados de método/versão dos registros identificam o derivador, não o documento ativo
- **AND** mecanismos e testes fictícios não emitem/ativam v2 real nem autorizam sorteio ou execução empírica

### Requirement: Acesso à origem somente leitura
O fluxo SHALL acessar a base de origem exclusivamente por leitura, com usuário de banco de privilégio somente leitura e credencial separada da aplicação, sessão e transação em modo de leitura explícito, lista fechada de consultas de leitura, e registro de host e nome do banco sem URI com credencial.

#### Scenario: Fonte de credencial deliberada e exclusiva
- **WHEN** o chamador prepara a configuração de leitura segundo a opção 3 de D6
- **THEN** fornece ao módulo somente Mapping explícito, proveniente de uma única fonte deliberadamente selecionada: ambiente da execução OU arquivo exclusivo com caminho explicitamente informado
- **AND** ausência, ambiguidade ou configuração incompleta interrompem sem descoberta automática de `.env`/arquivo padrão, mescla, fallback ou credenciais da aplicação
- **AND** o arquivo exige controles de proteção definidos no design, seção 1; formato e controles têm implementação local sob revisão, sem validação de fonte real
- **AND** a recusa técnica de Git cobre marcadores ancestrais visíveis conforme design; vínculos externos sem marcadores exigem responsabilidade operacional, não são detectados ou certificados por flag, e erro de inspeção interrompe
- **AND** segredos não entram em Git, logs, artefatos ou manifesto, e esta política não autoriza acesso real ou demais gates

#### Scenario: Consentimento humano interativo em duas etapas
- **WHEN** o futuro caminho real recebe uma única fonte D6 deliberada, conforme contrato de design.md, seção 1
- **THEN** exige stdin/stderr TTY, com stdout separado para resultados; flag de arquivo seleciona somente a modalidade, e o caminho é informado no terminal sem eco/histórico, nunca em argv, retido sem abertura até consentimento explícito de leitura
- **AND** só depois retém a configuração validada e apresenta resumo privado sem senha, URI completa ou caminho da fonte; recusa caracteres de controle antes de exibir campos e valida URI/host/porta sem rede, explicitando routing/TLS relevantes sem alterar sua política
- **AND** exige confirmação humana de desafio único por invocação em 300 segundos monotônicos, com espera limitada e nova checagem antes da fábrica; non-TTY, pipe, EOF, resposta incorreta, expiração ou cancelamento recusam sem conexão
- **AND** não aceita `--yes`, confirmação pela IA, fallback de fonte ou reuso para outra execução; mantém a mesma configuração retida e o escopo limitado às consultas de exportação 1.3
- **AND** vincula o desafio também à versão/hash das regras ativas e ao destino efetivo prevalidado, reconferidos antes da fábrica sem reler a fonte; divergência exige nova invocação
- **AND** intervenção local não é assinatura/autenticação humana nem prova contra automação por mesmo UID/PTY; licença, protocolo, perfil e DI não autorizam acesso por si
- **AND** códigos, sanitização, fechamento e exposição residual seguem design.md; o mecanismo interno é testado apenas com fixtures/PTY e a CLI de exportação real é integrada somente ao caminho completo protegido, testado com fakes/PTY e sem autorização de execução real

#### Scenario: Caminho de escrita inalcançável
- **WHEN** o fluxo executa qualquer consulta sobre a origem
- **THEN** todas as sessões são abertas em modo de leitura, nenhuma consulta de escrita é aceita, e um driver falso de teste registra o modo de cada sessão provando que o caminho de escrita não é alcançável

#### Scenario: Credencial sem privilégio de leitura
- **WHEN** a credencial configurada não tem privilégio somente leitura ou o modo de leitura não pode ser garantido
- **THEN** o fluxo para com diagnóstico explícito e não produz retrato, sem afluir para a origem com a credencial da aplicação

#### Scenario: Segredo em saída ou registro
- **WHEN** o fluxo registra origem, erro ou saída
- **THEN** nenhuma URI com credencial, senha ou segredo é gravado, e a varredura de credenciais das saídas é executada e registrada

### Requirement: Entradas e execução rastreáveis
O fluxo SHALL consumir um retrato identificado de normas e relações e produzir, por execução, saídas sem sobrescrever entradas ou resultados anteriores.

#### Scenario: Retrato e procedência
- **WHEN** a execução começa com entradas locais ou exportadas da base autorizada
- **THEN** registra identificadores ou hashes das entradas, origem, data, versão, parâmetros, sementes e dependências efetivas
- **AND** preserva os textos e relações de origem sem gravá-los novamente no Neo4j

#### Scenario: Indisponibilidade ou saída existente
- **WHEN** a fonte autorizada não está acessível, o retrato está incompleto ou o diretório da execução já existe
- **THEN** o fluxo para com erro explícito sem substituir dados, gerar resultados empíricos fictícios ou usar outra fonte silenciosamente

#### Scenario: Retrato inconsistente
- **WHEN** o retrato falha em qualquer verificação de consistência de contrato
- **THEN** o fluxo recusa o retrato, nomeia a verificação falha e não o trata como congelado

### Requirement: Contrato do retrato e consistência
O fluxo SHALL produzir o retrato em arquivos versionados de contrato declarado, com manifesto de versão, origem, data, contagens, hashes por arquivo e estado, e SHALL executar todas as verificações de consistência antes de aceitar o retrato.

#### Scenario: Verificações obrigatórias
- **WHEN** um retrato é gerado
- **THEN** são verificados identificadores únicos e a constraint de unicidade confirmada por leitura, contagens de nós e de relações por tipo, hash de cada arquivo, existência do alvo de toda relação, ausência de alvo com rótulo diferente de Norma no arquivo de relações normativas e listagem de identificadores fora do formato canônico

#### Scenario: Estado do manifesto
- **WHEN** a execução do retrato termina
- **THEN** o manifesto registra o estado como concluído ou falhou, e uma execução interrompida deixa diretório identificável, sem limpeza automática

### Requirement: Auditoria de identidade e texto
O fluxo SHALL contabilizar a identidade, a qualidade observável dos textos e os motivos de exclusão com seus denominadores.

#### Scenario: Documentos e identidades ambíguos
- **WHEN** encontra identidade duplicada, inválida ou ambígua, texto ausente ou inutilizável, ou diferenças entre campos e versões
- **THEN** registra cada condição por norma e o motivo da inclusão ou exclusão, preservando múltiplos motivos
- **AND** distingue texto completo, ementa e origem conhecida ou desconhecida do conteúdo, sem tratar campo preenchido como prova de qualidade
- **AND** registra a condição de texto igual à ementa como motivo de exclusão e publica a contagem aplicável ao universo de normas de identificador numérico, e não o total do grafo

#### Scenario: Origem da identidade
- **WHEN** deriva a identidade de uma norma
- **THEN** usa o cabeçalho do chunk inicial por posição, e não a ordem de retorno do extrator de citações, e a regra é registrada
- **AND** a gramática do cabeçalho, com janela, forma, regra do ano, exemplos e contraexemplos, está declarada nas regras, de modo que cabeçalho reconhecível e cabeçalho incompleto tenham significados distintos e testáveis
- **AND** a divergência entre o campo `data` e o ano do cabeçalho é registrada na auditoria como condição corroborante, **sem alterar a identidade e sem excluir a norma do universo de corpus**, e é contada **separadamente** da exclusão por ano ausente, que é a única exclusão por ano

#### Scenario: Referência não resolvida
- **WHEN** uma referência tem candidatos indistinguíveis por tipo, número, ano ou órgão disponível, aponta para fora do corpus, ou não tem ano
- **THEN** permanece rastreada como ambígua, não resolvida ou fora do corpus, sem escolher arbitrariamente um destino e sem converter ano ausente em ano padrão

#### Scenario: Identificadores não canônicos
- **WHEN** o `id_norma` de um nó segue formato não canônico
- **THEN** ele não resolve referência, é listado na auditoria com esse motivo e não é usado como chave de resolução
- **AND** quando esse nó é o extremo de uma relação, o registro derivado recebe o motivo `extremo_fora_do_universo`, do critério 2 de `regras.md`, seção 3, e o identificador bruto é preservado no registro
- **AND** o `id_norma` não canônico do extremo é o **critério 2**, e a **identidade de cabeçalho** do candidato, ausente, incompleta ou não canônica, é o **critério 3**, com o motivo `destino_nao_resolvido`; como o registro derivado guarda **um** código, o do primeiro critério não satisfeito, o mesmo identificador não produz os dois motivos ao mesmo tempo

### Requirement: Proveniência e elegibilidade das relações
O fluxo SHALL distinguir vínculos normativos documentados de associações temáticas e manter a procedência e o estado de revisão de cada registro considerado.

#### Scenario: Associação lexical não é vínculo normativo
- **WHEN** a entrada contém uma relação Norma-Tema criada por ocorrência textual ou uma associação por similaridade ou órgão
- **THEN** ela permanece separada e não integra o grafo principal de relações jurídicas entre normas

#### Scenario: Evidência insuficiente ou resolução duvidosa
- **WHEN** uma relação não oferece evidência recuperável que sustente operação, direção e destino, ou a resolução permanece duvidosa
- **THEN** o registro fica em fila rastreável, com fonte, método, versão, `decisao_de_uso` e motivo, fora das arestas elegíveis
- **AND** uma extração automática não é rotulada como conferida por pessoa apenas por ser determinística
- **AND** a fila rastreável é o conjunto dos registros derivados que não entram no grafo induzido, com o `motivo` do conjunto fechado de `regras.md`, seção 10, reportado por contagem na auditoria; ela não é um artefato separado

#### Scenario: Relação documentada
- **WHEN** há evidência rastreável de alteração ou revogação entre normas com direção e destino resolvidos
- **THEN** a saída registra origem, destino, tipo, trecho ou localizador, fonte, método, versão, regra de resolução, revisão e decisão de uso
- **AND** preserva o alcance da operação, no campo `alcance`, com valor do conjunto fechado `integral`, `parcial`, `dispositivo_especifico` ou `nao_determinado`, sem converter alteração ou revogação parcial em revogação integral
- **AND** preserva as janelas sustentadoras e seus campos locais de evidência conforme o contrato de `regras.md`, seção 10; a recusa de outra janela não invalida a sustentação nem se torna motivo do registro, e seu desfecho local continua auditável nas entradas por janela da auditoria definidas nessa seção, como verifica O16

#### Scenario: Várias janelas recusadas sem sustentação
- **WHEN** nenhuma janela sustenta o par e o tipo do registro e há mais de uma entrada recusada
- **THEN** a seleção da recusa do critério 4, o preenchimento de `linha_tabela` e dos campos singulares de `evidencia` seguem a precedência e o desempate de `regras.md`, seção 10, independentemente da ordem de percurso das entradas
- **AND** o motivo global do registro continua respeitando os critérios anteriores, sem apagar o diagnóstico local, como em O05

#### Scenario: Elegibilidade por evidência recuperável
- **WHEN** uma relação existente entre normas tem tipo elegível e destino resolvido, mas não há janela de evidência que sustente a operação, a direção e o destino no texto que a regra declara como papel, que é o texto da origem na voz ativa e o texto do destino na voz passiva
- **THEN** a relação fica fora das arestas elegíveis, com o motivo registrado, e não entra por confiança no nome da aresta ou no rótulo do tipo
- **AND** o reconhecimento da evidência segue a tabela de decisão das regras: janela de sentença, forma de operação com tipo sugerido igual ao da aresta, voz pela lista e pelo padrão declarados, par de identificadores montado pela direção e recusa por cardinalidade com motivo nomeado
- **AND** a contagem de arestas elegíveis usada pelo limiar de viabilidade conta apenas as **arestas simples** do grafo induzido cujas duas extremidades estão no universo de corpus, de modo que dois registros elegíveis do mesmo par contam como uma aresta
- **AND** a extração de referências não casa tipo de norma **dentro de palavra** e **não** reconhece a forma curta `por` como referência de Portaria, de modo que `Revoga o ato, por 10/12 meses.` não produz referência extraída, não produz par e não entra na contagem de arestas elegíveis; a menção ambígua é apenas contada por (p) conforme `regras.md`, seção 5, sem estender a contagem às famílias silenciosas declaradas nessa seção

#### Scenario: Destino não resolvido ou não canônico
- **WHEN** o candidato, isto é, o nó de destino, tem identidade de cabeçalho ausente, incompleta ou não canônica, ou a sua chave canônica é ambígua por colisão
- **THEN** a relação é registrada como **não elegível**, com o motivo `destino_nao_resolvido` do critério 3, e não entra no grafo do estudo
- **AND** a referência extraída do texto que não resolve, que falta, que tem forma não suportada ou ano ausente é recusada pelo **critério 4**, pela tabela de decisão, com o motivo da linha que casa: `sem_referencia`, `referencia_nao_resolvida` ou `multiplas_referencias`, e nunca por este critério
- **AND** quando o nó extremo tem `id_norma` não numérico, o caso é do **critério 2**, com o motivo `extremo_fora_do_universo`, e não deste: o registro derivado guarda **um** código, o do primeiro critério não satisfeito

#### Scenario: Destino resolvido fora do universo de corpus
- **WHEN** o destino resolve de modo único e os seis critérios de elegibilidade são satisfeitos, mas o nó de destino foi excluído do universo de corpus por texto
- **THEN** a relação é **elegível pelos critérios**, e fica fora do grafo induzido e da contagem de arestas do limiar, com o motivo registrado
- **AND** o registro guarda a distinção entre "não elegível" e "elegível fora do grafo induzido"
- **AND** a exclusão **por identidade** não produz este caso: a **identidade de cabeçalho** incompleta, ausente ou não canônica, ou a colisão de chave, impedem a resolução única do critério 3, e o registro é **não elegível** com `destino_nao_resolvido`, conforme o índice de identidade de `regras.md`, seção 4

#### Scenario: Origem ou ambas as extremidades fora do universo de corpus
- **WHEN** a relação satisfaz os seis critérios de elegibilidade, mas a origem ou ambas as extremidades ficam fora do universo de corpus
- **THEN** o registro mantém `elegivel` verdadeiro e `decisao_de_uso` igual a `elegivel_fora_do_grafo_induzido`, com `motivo` igual a `origem_fora_do_universo_corpus` ou `ambos_fora_do_universo_corpus`, respectivamente
- **AND** preserva os motivos de exclusão por norma na auditoria e não inclui a relação no grafo induzido nem no limiar; destino excluído por identidade que impeça resolução única é não elegível, não um caso de elegível fora do grafo

#### Scenario: Tipos elegíveis e filtro por rótulo do alvo
- **WHEN** o fluxo seleciona as arestas do grafo normativo
- **THEN** aplica a lista de tipos elegíveis registrada nas regras e exige rótulo de alvo Norma, e o inventário de contagem por tipo, incluindo os tipos não elegíveis, é gravado antes do sorteio

#### Scenario: Extremo que não é norma
- **WHEN** uma relação normativa tem origem ou destino com identificador de prefixo de notícia (`not-`), página (`pag-`) ou graduação (`grad-`)
- **THEN** a relação é registrada como não elegível, com o motivo, e o caso aparece na auditoria

#### Scenario: Autorrelação
- **WHEN** uma autorrelação é identificada
- **THEN** ela é submetida à inspeção integral, é excluída do grafo do estudo e a contagem e o resultado da inspeção são registrados

#### Scenario: Colisão de chave e fallback canônico
- **WHEN** duas ou mais normas compartilham a mesma chave canônica, ou uma referência só casa por número cru
- **THEN** a referência fica como candidata ambígua, sem aresta criada, e o uso de número cru como identificador não ocorre no fluxo

### Requirement: Auditoria humana independente da extração
O estudo SHALL produzir quadros e registros reproduzíveis para auditoria humana de relações existentes e para busca de omissões em documentos.

#### Scenario: Gate antes do sorteio
- **WHEN** o fluxo vai sortear qualquer quadro de auditoria
- **THEN** exige avaliador confirmado e tamanho final de amostra registrados antes do sorteio, e sem avaliador registrado o sorteio não é executado

#### Scenario: Avaliadora única também autora das decisões
- **WHEN** a própria pessoa pesquisadora, que definiu as decisões e os critérios, julga os itens como avaliadora única
- **THEN** os registros e o relatório declaram a ausência de separação entre autora do critério e avaliadora, sem apresentar o julgamento como validação por avaliador externo independente
- **AND** não calculam concordância entre avaliadores inexistentes nem tratam volume, consistência interna ou experiência como eliminação dessa limitação

#### Scenario: Erros suspeitos e relações existentes
- **WHEN** um retrato é selecionado para auditoria
- **THEN** todas as autorrelações são submetidas à inspeção e as demais relações são selecionadas aleatoriamente com semente e estratos por tipo definidos previamente
- **AND** população, unidade, tamanho, critérios, julgamentos, discrepâncias e denominadores são registrados; a inspeção dirigida não é apresentada como taxa geral

#### Scenario: Omissões e candidatos
- **WHEN** são procuradas relações ausentes da extração
- **THEN** há amostra de documentos selecionados independentemente de arestas ou verbos e amostra separada de candidatos encontrados por busca e não capturados
- **AND** candidatos e referências anotadas por pessoa são mantidos separados, com seus respectivos quadros, regras e incertezas
- **AND** uma busca por palavras não é tratada como gabarito de todas as relações do corpus

#### Scenario: Léxico e correspondência
- **WHEN** a busca de candidatos é executada
- **THEN** usa o léxico versionado e congelado, aplica-o campo a campo sem concatenar campos, e corresponde pares por identificadores não ordenados de forma ordenada, com divergência de tipo registrada em coluna própria
- **AND** o léxico declara as formas de cada verbo, sem geração automática de flexão, o mapa verbo para tipo sugerido, e o casamento por fronteira de palavra sobre o texto normalizado

#### Scenario: Indicadores de auditoria
- **WHEN** existe referência manual suficiente e aplicável
- **THEN** o relatório apresenta numeradores, denominadores, regras e limites para proporção de extrações confirmadas e recuperação das relações anotadas, com método de incerteza declarado por quadro e estrato
- **AND** diferenças de estratos e dependências entre relações são consideradas antes de inferir um valor para outra população

### Requirement: Universo comum e grafo de análise
O fluxo SHALL declarar o universo de cada análise, aplicar os métodos textual e estrutural às mesmas normas elegíveis, com rótulos alinhados por identificador estável, e SHALL reportar a cobertura do universo de comparação sobre o universo do corpus.

#### Scenario: Declaração do universo
- **WHEN** o fluxo inicia a análise
- **THEN** registra a lista ordenada de identificadores do universo do corpus, a lista do universo de comparação, os denominadores de cada etapa e a cobertura percentual entre os dois
- **AND** a contagem de arestas elegíveis registrada é a das **arestas simples** do grafo induzido, com as duas extremidades dentro do universo de corpus, e a aresta com extremidade fora do universo é registrada com o motivo

#### Scenario: Composição do corpus rotulado como norma
- **WHEN** o fluxo monta o universo do corpus
- **THEN** inclui apenas as normas com identificador numérico, exclui e conta separadamente os nós com prefixo de notícia, página e graduação, e usa o total de normas como denominador da cobertura
- **AND** registra a composição por prefixo na auditoria, com o total de nós rotulados como norma no grafo

#### Scenario: Contagem de isolamento no subgrafo normativo
- **WHEN** o fluxo conta as normas isoladas no subgrafo de relações normativas
- **THEN** mede em ambas as direções e registra as três parcelas separadamente: normas com relação normativa não autorrelativa, normas com apenas autorrelação e normas sem nenhuma relação normativa
- **AND** a auditoria exige que a soma das parcelas seja igual ao total de nós com rótulo de norma, e registra o valor de cada parcela e o total no manifesto

#### Scenario: Escopo da leitura registrado na revisão humana
- **WHEN** um avaliador registra o julgamento de um item
- **THEN** o registro inclui o escopo efetivamente lido, distinguindo documento inteiro de trecho
- **AND** o quadro de julgamento mantém essa informação mesmo sem decisão registrada sobre o escopo, para que o resultado não esconda a escolha feita na revisão

#### Scenario: Construção e exclusões
- **WHEN** o subgrafo induzido pelas normas de identidade válida e texto utilizável é construído
- **THEN** registra todos os nós e isolados antes de excluir isolados da comparação principal
- **AND** preserva a relação original direcionada e transforma pares distintos elegíveis em arestas simples não direcionadas e não ponderadas, excluindo autorrelações e consolidando duplicatas

#### Scenario: Vetor textual inutilizável
- **WHEN** uma norma não produz vetor textual utilizável
- **THEN** ela é excluída de ambas as partições com motivo registrado e o conjunto de identificadores das duas partições é idêntico

#### Scenario: Ordem de entrada alterada
- **WHEN** as mesmas normas e rótulos são apresentadas em ordem diferente
- **THEN** o alinhamento para comparação permanece correto por identificador e não pela posição original

### Requirement: Agrupamento textual reproduzível
O fluxo SHALL vetorizar com campo, normalização, tokenização, stopwords, n-gramas e pesos fixados nas regras, e SHALL selecionar a quantidade de grupos apenas com critérios textuais previamente registrados, sem usar concordância com comunidades.

#### Scenario: Parâmetros fixos
- **WHEN** a vetorização é executada
- **THEN** usa o campo declarado com o fallback declarado, a normalização, a tokenização, a lista de stopwords com hash registrado, a faixa de n-gramas e os pesos das regras congeladas

#### Scenario: Seleção de k
- **WHEN** há população suficiente para comparar candidatos
- **THEN** usa TF-IDF esparso e k-means com as configurações registradas, testa k de 2 ao menor entre 10 e a população menos um, e compara silhouette cosseno na mesma amostra fixa de até 2.000 normas do universo de comparação
- **AND** escolhe o maior valor válido e o menor k em empate, registrando candidatos, falhas, tamanhos de grupos e o k efetivo obtido por candidato

#### Scenario: Nenhum candidato avaliável
- **WHEN** nenhum k tem silhouette aplicável ou o vocabulário é vazio
- **THEN** registra o motivo e interrompe o resultado principal para decisão humana, sem escolher k por ARI, NMI ou quantidade de comunidades

### Requirement: Comunidades e viabilidade descritiva
O fluxo SHALL calcular comunidades e estatísticas do grafo elegível, declarando casos em que a comparação não é interpretável, e SHALL usar a mesma regra de degenerescência para o design e para a spec.

#### Scenario: Fragmentação e comunidades
- **WHEN** existem arestas elegíveis e população suficiente
- **THEN** registra nós, arestas, isolados antes da exclusão, distribuição de grau, componentes e tamanhos, maior componente, comunidades e tamanhos, modularidade e proporção em comunidades unitárias
- **AND** compara a partição comunitária à divisão por componentes e relata coincidência, com o número de comunidades e o número de componentes lado a lado, marcando a coincidência como trivial por construção quando os dois números coincidem

#### Scenario: Grafo sem arestas ou partição degenerada
- **WHEN** o grafo não tem arestas, a população fica abaixo do limiar de viabilidade ou uma partição é degenerada
- **THEN** registra o estado inconclusivo com o motivo específico, sem tratar o número devolvido pela biblioteca como concordância substantiva e sem converter modularidade indefinida em zero
- **AND** protege o caso sem arestas antes de calcular modularidade, de modo que a biblioteca não seja chamada em grafo degenerado e a modularidade seja registrada como ausente
- **AND** não troca automaticamente a pergunta por análise de pares e não produz saída de sucesso parcial

#### Scenario: População insuficiente
- **WHEN** o universo de comparação fica abaixo do limiar de nós ou de arestas elegíveis registrado nas regras
- **THEN** o fluxo não calcula métricas de comparação, registra o diagnóstico e sinaliza que a decisão é humana

### Requirement: Métricas e caracterização auditáveis
O fluxo SHALL apresentar concordância e descrição dos grupos com evidências e limitações, sem afirmar qualidade jurídica nem causalidade a partir das métricas.

#### Scenario: Comparação de partições
- **WHEN** as duas partições são avaliáveis e abrangem os mesmos identificadores
- **THEN** salva ARI, NMI com a variante declarada, tabela de contingência, rótulos e tamanhos, com o número de grupos de cada partição reportado junto ao NMI
- **AND** identifica silhouette como avaliação textual, modularidade como propriedade do grafo e NMI como não ajustada ao acaso
- **AND** declara, quando o número de comunidades exceder o k máximo testado, que a concordância baixa é esperada por construção e não é achado substantivo, reportando o número de comunidades, o número de componentes e o k efetivo

#### Scenario: Métrica não informativa
- **WHEN** uma das partições tem uma única classe, todas as classes são unitárias ou o k efetivo é menor que dois
- **THEN** classifica a métrica como não informativa com o motivo, em vez de reportar concordância aparente
- **AND** o estado do resultado principal é inconclusivo, sem métrica parcial reportada como principal e sem troca automática da pergunta

#### Scenario: Interpretação e valor ausente
- **WHEN** descreve grupos e exemplos de concordância ou divergência
- **THEN** registra identificadores, termos, anos disponíveis, relações e respectivas evidências, distinguindo hipótese de conferência humana
- **AND** reporta métricas baixas ou indisponíveis com suas razões, sem inventar explicações ou substituir ausências por zero

### Requirement: Produtos e reprodutibilidade
O fluxo SHALL disponibilizar arquivos suficientes para reexecutar e auditar os resultados do retrato congelado, com diretório de execução fora da árvore versionada por padrão, permissões restritivas, criação exclusiva e escrita atômica.

#### Scenario: Preparação sintética com auditoria opcional
- **WHEN** o usuário solicita a opção de auditoria na exportação sintética, conforme interface da seção 7 de design.md
- **THEN** o fluxo produz as duas saídas de auditoria ali definidas a partir dos mesmos registros validados e registra seus hashes e contagens no manifesto da mesma execução
- **AND** uma falha em qualquer saída solicitada impede estado concluído e mensagem de sucesso, preservando as políticas de erro, confinamento e dados sintéticos
- **AND** a exportação sem essa opção conserva seu comportamento e nenhuma fonte real ou etapa empírica é habilitada

#### Scenario: Preparação local sintética de relações
- **WHEN** o comando separado `preparar-relacoes` recebe um retrato local sintético concluído e válido conforme o contrato de design.md, seção 7
- **THEN** valida os mesmos bytes consumidos, preserva a entrada e produz JSONL integral canônico, CSV de consulta e entradas locais separadas com hashes, quantidades e fechamentos no manifesto próprio
- **AND** preserva ausência versus nulo, ordenação estável, duplicatas, vocabulários e evidências da seção 10 de regras.md, sem alterar o opt-in de identidade/texto
- **AND** recusa entrada real, inválida, divergente ou com caminho inseguro, sem consulta à origem, sucesso parcial ou liberação de v2, sorteio ou julgamento

#### Scenario: Recusa local em relação sustentada
- **WHEN** uma janela sustenta a relação e outra é recusada, como O16, ou uma janela adjacente marcada por forma partida não tem entrada candidata de tipo não nulo
- **THEN** preserva os diagnósticos locais na representação separada definida em design.md, seção 7, sem anexar a recusa à evidência ou aos motivos da relação sustentada
- **AND** janela sem entrada candidata de tipo não nulo não recebe tipo, voz, cardinalidade ou decisão da tabela fictícios e não entra nos contadores de entradas tipadas; formas apenas de busca com tipo nulo não impedem o diagnóstico

#### Scenario: Diagnóstico preliminar sintético de viabilidade
- **WHEN** `avaliar-viabilidade` conclui e valida integralmente o diagnóstico sobre retrato-base sintético local conforme design.md, seção 7
- **THEN** produz config.json, viabilidade.json e manifesto próprios, com fase anterior_vetorizacao e resultado principal nao_executado, preservando limiares e unidade de aresta simples
- **AND** retorna código 0 tanto para limiar_atendido quanto para inconclusivo, mantendo estado/motivos explícitos; automação consulta o estado e não trata código 0 como liberação do estudo
- **AND** insuficiência válida não é inconsistência; falhas de execução/contrato permanecem não zero, sem falso sucesso ou métricas parciais

#### Scenario: Ajuste único sobre corpus auditado
- **WHEN** a vetorização recebe o universo inicial fixado após auditoria
- **THEN** avalia todos os documentos de U_corpus, inclusive isolados iniciais, exclui vetores zero de ambas as partições e ajusta TF-IDF uma vez sobre os sobreviventes desse corpus
- **AND** reconstrói o grafo com os mesmos registros e seleciona as linhas por IDs de U_cmp final sem refit, retendo o IDF do corpus inicial sobrevivente; isolados não zero permanecem no corpus, não na comparação

#### Scenario: Universo final posterior aos vetores zero
- **WHEN** a etapa de vetorização excluir normas com vetor zero
- **THEN** refixa o universo final, recalcula o grafo e reavalia a viabilidade antes de agrupamentos/comparação conforme regras existentes
- **AND** diagnóstico preliminar sintético não autoriza dados reais, v2, sorteio, julgamento humano ou quaisquer gates pendentes

#### Scenario: Preparação sintética pós-zero esparsa
- **WHEN** preparar-vetores conclui integralmente a cadeia local sobre retrato-base sintético conforme design.md, seção7
- **THEN** persiste os universos inicial/pós-zero, exclusões, vocabulário, duas matrizes CSRJSON, grafo, diagnóstico, configuração e stopwords efetivas com manifesto e verificações independentes
- **AND** preserva o ajuste único em sobreviventes U_corpus, IDF retido e slice por IDs, sem densificar/refit ou executar agrupamentos/comparação
- **AND** permite ordenar índices somente em cópia CSR de transporte, sem mutar original, cast, arredondamento, soma de duplicatas ou remoção silenciosa de zeros; roundtrip exato refere-se aos arrays transportados e os valores por coordenada permanecem iguais aos da API
- **AND** ausência de matriz aprendida é representada por convenção0×0 sem ajuste; comparação vazia após ajuste preserva0×V e vocabulário
- **AND** código0 indica produto completo inclusive inconclusivo; consumidor exige estado/alinhamento/hashes antes de agrupamentos, sem liberar gates empíricos

#### Scenario: Leitura interna de preparação persistida sem refit
- **WHEN** o leitor interno recebe uma preparação sintética concluída de preparar-vetores no contrato de design.md, seção7
- **THEN** valida os mesmos bytes retidos dos dez produtos e manifesto, schemas, quantidades, CSR, IDs, grafo, stopwords e viabilidade, sem refazer TF-IDF ou escrever produtos
- **AND** preparação inconclusiva coerente é válida, mas não libera K, comunidades ou comparação; inconsistência é recusada sem sanitizar registros
- **AND** distingue verificações recalculáveis de histórico sem textos-base, mantendo anos/textos/evidências não reconferidos como indisponíveis e sem alegar completude acadêmica ou julgamento humano

#### Scenario: Comparação sintética persistida completa ou inconclusiva
- **WHEN** comparar-agrupamentos entrega e valida integralmente os seis produtos e manifesto definidos em design.md, seção7
- **THEN** retorna código0 inclusive para resultado principal inconclusivo, com estado e motivo obrigatórios, sem código10 ou inferência de estudo concluído
- **AND** consome a preparação persistida sem refit, executa somente as etapas permitidas por viabilidade/seleção/comunidades e representa etapas não chamadas como null e CSV inaplicável somente com cabeçalho
- **AND** não fabrica métricas, não intersecta IDs divergentes e distingue comparação informativa, números diagnósticos e estado principal; automação consulta os estados antes de consumir resultados
- **AND** a caracterização é automática limitada sem textos/anos originais reconferidos, preserva hipóteses/AV pendente e não libera gates científicos ou acadêmicos

#### Scenario: Diretório e permissões
- **WHEN** o fluxo cria o diretório de execução
- **THEN** usa o diretório padrão fora da árvore versionada, cria diretórios com permissão 0700 e arquivos com 0600, recusa diretório existente e recusa caminho fora da raiz configurada ou symlink
- **AND** quando o diretório fica dentro do repositório, exige cobertura verificada por ignore, com teste que falha quando a saída não estiver ignorada

#### Scenario: Execução completa
- **WHEN** uma execução termina com dados e partições avaliáveis
- **THEN** produz configuração, auditoria, procedência e registros manuais, viabilidade, atribuições, contingência, métricas e resumo legível em diretório exclusivo
- **AND** registra comandos, versões, regras, hashes, data e sementes sem segredos, com o gerador de aleatoriedade e a ordenação declarados

#### Scenario: Repetição e análises opcionais
- **WHEN** a mesma entrada congelada é reexecutada com ambiente e parâmetros registrados
- **THEN** permite verificar a equivalência dos resultados por identificadores e rótulos, com tolerância declarada para números, e registra limitações das bibliotecas e eventuais diferenças
- **AND** identifica análises de sensibilidade separadamente, conserva populações comparáveis e não seleciona resultados mais favoráveis como principais

#### Scenario: CSV com texto
- **WHEN** o fluxo grava arquivos CSV com trechos de texto
- **THEN** escapa células iniciadas por caractere de início de fórmula, para impedir injeção de fórmula na leitura por planilha
