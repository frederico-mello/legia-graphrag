# Proposal

## Why

O estudo de Mineração de Dados precisa verificar, com evidências reproduzíveis, até que ponto agrupamentos de textos de normas da UNESP coincidem com comunidades de relações normativas. O grafo e os textos existentes não podem ser tomados como referência jurídica validada sem auditoria de identidade, cobertura e procedência.

## What Changes

- Introduzir um fluxo local, reproduzível e separado da análise de recuperação existente: retrato identificado, auditoria de dados e relações, correções delimitadas em dados derivados, agrupamento textual, comunidades e comparação interpretável.
- Usar como primeiro marco TF-IDF, k-means, Louvain, ARI, NMI e tabela de contingência nas mesmas normas, com critérios explícitos para exclusão, viabilidade e casos degenerados. Documentar versões, parâmetros e evidências sem inventar resultados.
- Preservar os dados originais e a direção, o tipo e a rastreabilidade das relações. Não tratar associação lexical Norma-Tema como ligação jurídica entre normas.
- Produzir saídas isoladas por execução para apoiar o artigo e a apresentação. Não sobrescrever os materiais do estudo anterior nem produzir conclusões antes da execução e conferência humanas.
- O recorte que deixa classificação supervisionada e regras de associação fora do mínimo ainda depende de alinhamento com a professora. Uma mudança para análise de pares também depende de decisão explícita; nenhuma é inferida automaticamente dos resultados.

## Capabilities

### New Capabilities
- `normative-cluster-comparison`: auditoria e comparação reproduzível entre agrupamentos textuais de normas e comunidades de relações normativas documentadas.

### Modified Capabilities
- Nenhuma. O fluxo novo é isolado e não altera os contratos nem o comportamento dos comandos existentes de análise e enriquecimento.

## Impact

- Código previsto: novo fluxo de análise e testes, reaproveitando bibliotecas e componentes existentes apenas quando preservarem seus contratos; integração por linha de comando, sem nova interface gráfica ou serviço.
- Dados: leitura autorizada da instância Neo4j local configurada e criação de retrato/derivados locais identificados. Proibidas mutações no grafo de origem, coleta externa e envio de textos a serviços externos sem nova autorização. Testes de integração que escrevam na instância original não são autorizados.
- Dependências já declaradas: scikit-learn, NetworkX, SciPy e pandas; versões efetivas e limitações devem ser registradas. Nenhuma nova dependência é exigida pelo plano.
- Segurança e operação: proteger credenciais, limitar consultas à leitura, não incluir segredos em artefatos, evitar sobrescritas e não publicar dados ou saídas sem autorização; verificar permissões e exposição antes de qualquer compartilhamento.
- Não há efeito em interface gráfica: o consumidor é a pessoa pesquisadora por linha de comando e por arquivos. Documentação de uso, se for autorizada, deve distinguir implementação futura de funcionalidade disponível.
- O grafo de código atual fica válido para o código já existente; a implementação planejada alterará a estrutura, portanto sua atualização e eventual guia devem ser avaliados após a execução, com autorização de documentação paralela. Nenhum deles foi atualizado nesta proposta.
- O cronograma relativo tem como caminho crítico a auditoria, a verificação humana, a disponibilidade do corpus e o congelamento até 11/11; experimento em 12-13/11 e consolidação para entrega prevista em 17/11. São datas-alvo do plano de estudo, não compromisso de execução.
