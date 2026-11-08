# Tasks

Cada tarefa indica o que fica entregue e o teste que a prova. As decisões de produto D1 a D7 estão em `regras.md`, seção 12; a tarefa 0.1 é o portão que depende delas.

## 0. Portão de decisões e preparo

- [ ] 0.1 Confirmar com a pessoa pesquisadora as decisões D1 a D7 (universo e pergunta, tipos elegíveis, representação textual, escopo do marco mínimo, limiares, credencial de leitura, cronograma no Project nº 35) e registrar a resposta no documento de regras, com data e responsável. Sem as respostas, registrar cada decisão como pendente e seguir apenas o que não depende delas; não escolher por conta própria.
- [ ] 0.2 Congelar `regras.md` como versão 1: registrar o hash sha256, o hash do léxico de busca e o hash da lista de stopwords efetiva no manifesto de toda execução. Teste: rodar a validação de hash falha quando qualquer arquivo divergir do valor congelado.
- [ ] 0.3 Verificar as versões efetivas de Python, numpy, scipy, scikit-learn, networkx e pandas no ambiente do projeto e do fluxo, e registrá-las. Teste: o comando de versões não importa `src.enrich` e falha de forma legível quando uma dependência falta.
- [ ] 0.4 Criar o gerador do retrato sintético mínimo, com duas normas e uma relação, usado pelos testes de integração. Teste: o gerador é determinístico, com semente fixa, e produz retrato que passa em todas as verificações de consistência.
- [ ] 0.5 Verificar as versões do driver Neo4j instalado e a semântica do modo de acesso de leitura na versão instalada, registrando a conclusão e o que continua sendo hipótese.

## 1. Segurança, acesso e retrato

- [ ] 1.1 Obter a credencial de leitura (decisão D6) e confirmar alvo, banco e permissões. Registrar nome de host, nome de banco e versão de servidor, nunca a URI completa. Verificar que nenhum comando de teste ou análise grava no Neo4j original. Teste: sem a credencial de leitura configurada, o fluxo recusa a execução com diagnóstico explícito.
- [ ] 1.2 Implementar o módulo único de acesso à origem, com sessão e transação em modo de leitura, lista fechada de consultas de leitura e proibição de `session()` cru no pacote novo. Teste: driver falso registra o modo de cada sessão e falha quando uma sessão é aberta fora do modo de leitura; o teste de rejeição de escrita roda apenas contra instância descartável.
- [ ] 1.3 Implementar a exportação do retrato conforme o contrato de `regras.md`, seção 10, com transação de leitura única, manifesto com estado e hashes, e todas as verificações de consistência. Testar sucesso, fonte indisponível, snapshot inconsistente, diretório já existente sem sobrescrita e relação com alvo inexistente.
- [ ] 1.4 Implementar o diretório de execução fora da árvore versionada, com criação exclusiva, permissões 0700 e 0600, escrita em temporário com renomeação atômica, confinamento à raiz, recusa de symlink, varredura de credenciais e escape de CSV. Teste: diretório existente é recusado; execução interrompida deixa manifesto com estado `falhou`; saída dentro do repositório sem cobertura de ignore é recusada.
- [ ] 1.5 Registrar dependências e parâmetros efetivos sem segredos e provar que o fluxo não envia textos a terceiros. Teste: execução com rede bloqueada conclui sem chamada externa; varredura das saídas não encontra credencial nem URI com senha.

## 2. Auditoria, relações e revisão humana

- [ ] 2.1 Auditar normas por identidade, texto, versão, duplicatas, campos e chunk/ementa, aplicando a regra de identidade por cabeçalho do chunk inicial; registrar condições acumuladas, contagens e exclusões por motivo. Testar texto vazio, duplicado, igual à ementa, identidade ausente, identidade duplicada, cabeçalho não reconhecível e identificador em formato não canônico.
- [ ] 2.2 Criar registros derivados de relações e candidatos com proveniência, evidência, fonte, método, regra, revisão e motivo, aplicando o filtro por tipo e por rótulo do alvo. Testar que menção simples, Norma-Tema lexical, `SUPERSEEDS`, `RELATED_TO` e `APLICA_A` não entram no grafo normativo, e que autorrelação é auditada e excluída.
- [ ] 2.3 Aplicar no fluxo derivado a lista fechada de defeitos corrigidos de `regras.md`, seção 5, sem alterar os comandos legados nem a base original. Testar: número com e sem separador de milhar casa; auto-identidade vem do cabeçalho e não da primeira citação; ano ausente não vira ano padrão; colisão vira candidata ambígua sem aresta; número cru não resolve; Instrução Normativa fica não resolvida e contada.
- [ ] 2.4 Registrar os casos fora do marco como não suportados, com teste que demonstra a ausência de suporte, sem criar aresta nem prometer revogação integral. Testar: dispositivo e alcance não geram afirmação de revogação integral; destino externo permanece marcado como fora do corpus; órgão não desambigua.
- [ ] 2.5 Congelar o léxico de busca versionado e a regra de correspondência por par não ordenado, e executar a busca campo a campo. Testar: léxico congelado com hash registrado; par com tipo divergente conta como capturado com divergência; par ausente da extração vai para o quadro de não capturados.
- [ ] 2.6 Confirmar avaliador(es) e tamanho final da amostra **antes** de qualquer sorteio, e registrar o protocolo. Sem avaliador, o sorteio não acontece e o bloqueio é registrado sem simular revisão. Teste: execução sem avaliador registrado não produz quadro sorteado.
- [ ] 2.7 Gerar os quadros reprodutíveis: todas as autorrelações, amostras estratificadas das demais relações por tipo, documentos independentes e candidatos capturados e omitidos. Testar semente, limites, denominadores, correspondência e separação entre candidato e confirmação.
- [ ] 2.8 Obter os julgamentos humanos com campos registrados (decisão, direção, destino, alcance, evidência, avaliador, data, discrepância), mantendo divergências entre avaliadores. Teste: item sem julgamento registrado não entra em denominador de proporção.
- [ ] 2.9 Calcular indicadores de auditoria somente quando houver referência humana aplicável, com unidade, numeradores, denominadores, pesos quando necessários e método de incerteza declarado. Testar que amostra dirigida não vira taxa geral, que busca por verbos não vira gabarito de recall global e que a estimativa vale para o quadro e não para o corpus.

## 3. Grafo, texto e comparação

- [ ] 3.1 Fixar o universo (`U_corpus` e `U_cmp`) em arquivo com lista ordenada de identificadores, antes de qualquer vetorização, e registrar cobertura. Testar que a lista é reprodutível e que a cobertura sai no relatório.
- [ ] 3.2 Construir o grafo induzido elegível com todos os nós e isolados antes da exclusão, preservando registros originais. Testar A→B e B→A como uma aresta simples, descarte de autorrelação e recálculo após exclusões.
- [ ] 3.3 Vetorizar com os parâmetros fixados em `regras.md`, seção 6, e excluir linha de vetor zero de ambas as partições com motivo. Testar entrada reordenada, vocabulário vazio, texto igual à ementa, k efetivo menor que o pedido e nova situação de isolamento.
- [ ] 3.4 Selecionar k por silhouette cosseno na amostra fixa, com candidatos, falhas e k efetivo registrados, e desempate pelo menor k. Testar candidatos inválidos, limiar de viabilidade e ausência de dependência de ARI, NMI ou número de comunidades.
- [ ] 3.5 Detectar comunidades com parâmetros fixos e calcular grau, componentes, isolados, tamanhos, modularidade, coincidência com componentes e número de grupos de cada partição. Testar grafo sem arestas com modularidade igual a `None`, partições degeneradas, coincidência trivial por construção e coincidência não tratada como rejeição automática.
- [ ] 3.6 Calcular ARI e NMI aritmético por identificadores, contingência e rótulos, classificando como não informativo quando uma partição é constante ou toda unitária. Testar rótulos renomeados com ARI e NMI iguais a 1, exemplo cruzado com ARI igual a -0,5 e NMI igual a 0, e rejeição de conjuntos de identificadores diferentes.
- [ ] 3.7 Gerar caracterização e casos rastreáveis com termos, anos quando disponíveis e vínculos/evidências, separando hipótese de conferência. Testar resultados baixos, campos indisponíveis e ausência de explicações inventadas.

## 4. Integração e execução condicionada

- [ ] 4.1 Integrar os comandos com nomes, opções e códigos de saída documentados, e as saídas por execução conforme `design.md`. Executar duas vezes o retrato sintético e verificar conteúdo, alinhamento, isolamento das saídas e equivalência reprodutível, sem confundir resultado sintético com empírico. Teste: um código de saída diferente de zero por falha, sem sucesso parcial.
- [ ] 4.2 Executar os testes unitários e de integração pertinentes em ambiente seguro, registrar comandos e resultados reais, inclusive falhas e testes omitidos, e não executar testes que mutem a base original.
- [ ] 4.3 Preparar o retrato autorizado, concluir a auditoria e registrar por escrito regras, revisão, hashes e decisão de viabilidade antes de congelar dados até 11/11/2026 (America/Sao_Paulo). Se inviável, parar e pedir decisão sem mudar a pergunta automaticamente.
- [ ] 4.4 No retrato congelado e auditado, executar o marco mínimo quando aplicável; registrar comandos, métricas reais, população, cobertura, evidências, limitações e conferências. Se a fonte ou a revisão humana não estiverem disponíveis, marcar como bloqueado e não declarar estudo concluído.
- [ ] 4.5 Reproduzir a execução aplicável e conferir consistência dos arquivos, contagens e rótulos, com tolerância declarada para números; registrar versões, diferenças e eventuais pendências sem substituir resultados antigos.
- [ ] 4.6 Solicitar e registrar alinhamento da professora para o recorte menor antes de afirmar que cumpre a proposta acadêmica; o trabalho técnico e os resultados devem manter essa pendência visível até a resposta.
- [ ] 4.7 Após a validação, avaliar README, guia e grafo de código conforme impacto e obter autorização para qualquer documentação paralela. Não prometer que funcionalidades planejadas já existem e não sobrescrever documentos de outros estudos.

## Workflow follow-up

- Revisão independente do plano e execução pelo responsável pelo fluxo; registrar findings, validação e riscos sem presumir aprovação de publicação.
- Relatório de decisões pendentes: as decisões D1 a D7 e a disponibilidade de avaliador permanecem visíveis nos artefatos até que a pessoa pesquisadora responda.
