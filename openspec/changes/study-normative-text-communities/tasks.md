# Tasks

## 1. Segurança e retrato

- [ ] 1.1 Confirmar checkout, branch, alvo efetivo e permissões; executar somente leituras autorizadas e preservar dados, materiais anteriores e alterações existentes. Verificar que nenhum comando de teste ou análise grava no Neo4j original.
- [ ] 1.2 Implementar entrada por retrato local e exportação somente leitura para diretório novo, com ID/hash, origem, versões, data e verificações de consistência. Testar sucesso, fonte indisponível, retrato inconsistente e diretório já existente sem sobrescrita.
- [ ] 1.3 Registrar dependências e parâmetros efetivos sem segredos e validar proteção/caminhos das saídas; testar que falhas não são relatadas como sucesso e que o fluxo não envia textos a terceiros.

## 2. Auditoria e relações

- [ ] 2.1 Auditar normas por identidade, texto, versão, duplicatas, campos e chunk/ementa; registrar condições acumuladas, contagens e exclusões por motivo. Testar texto vazio, duplicado, igual à ementa e identidade ausente/duplicada.
- [ ] 2.2 Criar registros derivados de relações e candidatos com proveniência, evidência, fonte, método, regra, revisão e motivo; testar que menção simples e Norma-Tema lexical não entram no grafo normativo.
- [ ] 2.3 Corrigir no fluxo derivado apenas defeitos verificáveis de reconhecimento/resolução, sem alterar os comandos legados ou a base original; testar colisões por ano/órgão, referência ambígua, dispositivo, destino externo, direção e revogação parcial.
- [ ] 2.4 Gerar quadros reprodutíveis para revisar todas as autorrelações e amostras estratificadas de demais relações, documentos independentes e candidatos da busca capturados e omitidos; testar semente, limites, denominadores, correspondência e separação entre candidato e confirmação.
- [ ] 2.5 Antes do sorteio, confirmar avaliador(es) e tamanho final da amostra; registrar o protocolo e obter julgamentos, discordâncias, evidências e limitações humanas. Se não houver avaliador ou tempo, registrar o bloqueio sem simular revisão.
- [ ] 2.6 Calcular indicadores de auditoria somente quando houver referência humana aplicável, com unidade, numeradores, denominadores, pesos quando necessários e incerteza adequada; testar que amostra dirigida não vira taxa geral e que busca por verbos não vira gabarito de recall global.

## 3. Grafo, texto e comparação

- [ ] 3.1 Construir grafo induzido elegível com todos os nós e isolados antes da exclusão, preservando registros originais; testar A→B e B→A como uma aresta simples, descarte auditado de autorrelações e recálculo após exclusões.
- [ ] 3.2 Vetorizar com TF-IDF esparso e k-means conforme configuração registrada; repetir exclusão de vetor zero e reconstrução do grafo até ambos usarem os mesmos IDs. Testar entrada reordenada, vocabulário vazio e novas situações de isolamento.
- [ ] 3.3 Selecionar k por silhouette cosseno na amostra fixa, com candidatos e falhas registrados e desempate pelo menor k; testar candidatos inválidos e ausência de dependência de ARI, NMI ou número de comunidades.
- [ ] 3.4 Detectar comunidades com parâmetros fixos e calcular grau, componentes, isolados, tamanhos, modularidade e coincidência com componentes; testar grafo sem arestas, partições degeneradas e coincidência não tratada como rejeição automática.
- [ ] 3.5 Calcular ARI e NMI aritmético por IDs, contingência e rótulos, identificando casos não informativos; testar rótulos renomeados com valores 1, exemplo cruzado com ARI=-0,5 e NMI=0, além de rejeitar conjuntos de IDs diferentes.
- [ ] 3.6 Gerar caracterização e casos rastreáveis com termos, anos quando disponíveis e vínculos/evidências, separando hipótese de conferência; testar resultados baixos, campos indisponíveis e ausência de explicações inventadas.

## 4. Integração e execução condicionada

- [ ] 4.1 Integrar comandos e saídas por execução conforme `design.md`; executar duas vezes um retrato sintético pequeno e verificar conteúdo, alinhamento, isolamento das saídas e equivalência reprodutível, sem confundir resultado sintético com empírico.
- [ ] 4.2 Executar os testes unitários e de integração pertinentes em ambiente seguro, registrar comandos e resultados reais, inclusive falhas e testes omitidos; não executar testes que mutem a base original.
- [ ] 4.3 Preparar o retrato autorizado, concluir a auditoria e registrar por escrito regras, revisão, hashes e decisão de viabilidade antes de congelar dados até 11/11; se inviável, parar e pedir decisão sem mudar a pergunta automaticamente.
- [ ] 4.4 No retrato congelado e auditado, executar o marco mínimo quando aplicável; registrar comandos, métricas reais, população, evidências, limitações e conferências. Se a fonte ou a revisão humana não estiverem disponíveis, marcar como bloqueado e não declarar estudo concluído.
- [ ] 4.5 Reproduzir a execução aplicável e conferir consistência dos arquivos, contagens e rótulos; registrar versões, diferenças e eventuais pendências sem substituir resultados antigos.
- [ ] 4.6 Solicitar e registrar alinhamento da professora para o recorte menor antes de afirmar que cumpre a proposta acadêmica; o trabalho técnico e resultados devem manter essa pendência visível até a resposta.
- [ ] 4.7 Após a validação, avaliar README, guia e grafo de código conforme impacto e obter autorização para qualquer documentação paralela. Não prometer que funcionalidades planejadas já existem e não sobrescrever documentos de outros estudos.

## Workflow follow-up

- Revisão independente do plano e execução pelo responsável pelo fluxo; registrar findings, validação e riscos sem presumir aprovação de publicação.
