# Proposal

## Why

O estudo de Mineração de Dados precisa verificar, com evidências reproduzíveis, até que ponto agrupamentos de textos de normas da UNESP coincidem com comunidades de relações normativas. O grafo e os textos existentes não podem ser tomados como referência jurídica validada sem auditoria de identidade, cobertura e procedência.

A pergunta só tem resposta auditável se o universo de comparação for declarado, se os tipos de relação elegíveis forem fixados e se a representação textual for escolhida antes de ver resultados. Sem isso, o mesmo corpus admite leituras incompatíveis e a métrica principal muda de sentido conforme a escolha.

## What Changes

- Introduzir um fluxo local, reproduzível e separado da análise de recuperação existente: retrato identificado, auditoria de dados e relações, correções delimitadas em dados derivados, agrupamento textual, comunidades e comparação interpretável.
- Fixar as regras operacionais em documento versionado (`regras.md`), congelado antes de qualquer sorteio ou execução empírica, na cadeia de congelamento declarada em `regras.md`, seção 1: universo da comparação, tipos de relação elegíveis, regra de identidade e resolução, escopo do marco mínimo, representação textual, predicados de degenerescência, léxico de busca, contrato do retrato e proteções de saída.
- Garantir o acesso somente leitura à origem em camadas: usuário de banco com privilégio de leitura, sessão e transação em modo de leitura explícito, lista fechada de consultas e teste que prova o caminho de escrita inalcançável.
- Usar como primeiro marco TF-IDF, k-means, Louvain, ARI, NMI e tabela de contingência nas mesmas normas, com critérios explícitos para exclusão, viabilidade e casos degenerados. Documentar versões, parâmetros e evidências sem inventar resultados.
- Preservar os dados originais e a direção, o tipo e a rastreabilidade das relações. Não tratar associação lexical Norma-Tema como ligação jurídica entre normas.
- Fixar a elegibilidade das relações: tipo elegível, origem e destino que são normas, destino resolvido de modo único e **evidência textual recuperável no texto da origem na voz ativa e no texto do destino na voz passiva, conforme a tabela de decisão de `regras.md`, seção 3**. Relação sem esse suporte fica fora do grafo do estudo, registrada com o motivo, e não entra por confiança no nome da aresta.
- Produzir saídas isoladas por execução, por padrão fora da árvore versionada do repositório, para apoiar o artigo e a apresentação. Não sobrescrever os materiais do estudo anterior nem produzir conclusões antes da execução e conferência humanas.
- O recorte que deixa classificação supervisionada e regras de associação fora do mínimo ainda depende de alinhamento com a professora. Uma mudança para análise de pares também depende de decisão explícita; nenhuma é inferida automaticamente dos resultados.

## Capabilities

### New Capabilities
- `normative-cluster-comparison`: auditoria e comparação reproduzível entre agrupamentos textuais de normas e comunidades de relações normativas documentadas.

### Modified Capabilities
- Nenhuma. O fluxo novo é isolado e não altera os contratos nem o comportamento dos comandos existentes de análise e enriquecimento.

### Divergência declarada
`openspec/specs/graph-analysis/spec.md:51-53` define comunidades normativas com Louvain preferencialmente via GDS e fallback NetworkX. O estudo usa NetworkX apenas, porque a projeção GDS escreve no catálogo da instância original. O estudo não substitui o comando existente, não é comparável a ele e não reaproveita suas saídas. A divergência é declarada aqui para que não seja lida como modificação silenciosa da capacidade existente.

## Impact

- Código previsto: novo fluxo de análise e testes, com reaproveitamento de biblioteca e componentes existentes apenas quando preservarem seus contratos; integração por linha de comando, sem nova interface gráfica ou serviço. O fluxo novo não importa `src.enrich` nem `src.graph_analysis.communities`, porque ambos acoplam a base e alteram contratos.
- Dados: leitura autorizada da instância Neo4j local configurada, com credencial de leitura separada da aplicação, e criação de retrato/derivados locais identificados. A base local rotula 26.485 nós como `Norma`, dos quais 8.764 são normas com identificador numérico e 17.721 são notícias ou páginas; o universo do estudo usa as normas, e a composição por prefixo é auditada. Proibidas mutações no grafo de origem, coleta externa e envio de textos a serviços externos sem nova autorização. Testes de integração que escrevam na instância original não são autorizados.
- Dependências já declaradas: scikit-learn, NetworkX, SciPy e pandas; nenhuma nova dependência é exigida pelo plano. Versões efetivas medidas em 08/11/2026 no ambiente do projeto: Python 3.12.3, driver neo4j 6.1.0, scikit-learn 1.8.0, networkx 3.6.1, scipy 1.17.1, pandas 3.0.2, numpy 2.4.4; servidor Neo4j 2026.04.0 enterprise, base `neo4j`.
- Segurança e operação: proteger credenciais, limitar consultas à leitura, não incluir segredos em artefatos, evitar sobrescritas e não publicar dados ou saídas sem autorização; verificar permissões e exposição antes de qualquer compartilhamento.
- Não há efeito em interface gráfica: o consumidor é a pessoa pesquisadora por linha de comando e por arquivos. Documentação de uso, se for autorizada, deve distinguir implementação futura de funcionalidade disponível.
- O grafo de código atual fica válido para o código já existente; a implementação planejada alterará a estrutura, portanto sua atualização e eventual guia devem ser avaliados após a execução, com autorização de documentação paralela. Nenhum deles foi atualizado nesta proposta.
- Cronograma: o caminho crítico é a **cadeia de congelamento** (`regras.md`, seção 1), a auditoria, a verificação humana e a disponibilidade do corpus. As datas de 11/11/2026 (congelamento), 12-13/11/2026 (experimento) e 17/11/2026 (consolidação) são **alvos do plano de estudo, não compromisso de execução**, e dependem de a cadeia concluída e do corpus disponível; se a cadeia ou o corpus atrasarem, registrar causa, impacto e nova previsão separadamente, mantendo as datas-alvo até eventual revisão explícita, sem afrouxar o congelamento nem o critério. O alvo de 4.3 continua 11/11/2026 (America/Sao_Paulo); esta revisão não aprova prorrogação e preserva o caráter de alvo já declarado antes do congelamento da v1. Risco de prazo registrado, sem data prometida.
- Issues e cronograma: a change tem 4 issues no repositório (#452 portão de decisões, #453 acesso e retrato, #454 auditoria e revisão humana, #455 execução e validação), vinculadas ao Project v2 nº 35 `legia-graphrag` com Status e Data. A autorização para criá-las não cobre push nem PR do repositório.
- Decisões de produto: D1 a D5, D7, D9, D11 e D13 foram confirmadas pela pessoa pesquisadora em 08/11/2026; D9, D11 e D13 são confirmações diretas, obtidas depois de um primeiro "não sei". **D9 foi revista em 10/11/2026** para um único avaliador (a própria pessoa pesquisadora), com cerca de 147 itens e cerca de 147 julgamentos, sem concordância entre avaliadores (limitação declarada), porque não há dois avaliadores disponíveis; **D12 foi decidida em 10/11/2026** (escopo híbrido de leitura); a procedência verificável dessas duas confirmações está em `regras.md`, seção 12. A avaliadora única é também autora das decisões e dos critérios: o julgamento é separado da extração automática, mas não é validação por avaliador externo independente. Essa limitação permanece declarada nos registros e no relatório. D11 fixou o universo nas 8.764 normas com identificador numérico; D13 fixou a exclusão do texto igual à ementa, com a contagem aplicável de 70 normas numéricas. D6 está **provisionada e verificada** por execução em 08/11/2026: a autorização do provisionamento e do teste de escrita é confirmação da pesquisadora ao coordenador, dada **depois** dos atos, sem registro de autorização prévia documentada, e a instância e o banco exatos dos atos não são comprovados, ficando registrados apenas o servidor Neo4j 2026.04.0 enterprise e a base local `neo4j`. Nenhuma decisão foi inventada pelo planejador.
