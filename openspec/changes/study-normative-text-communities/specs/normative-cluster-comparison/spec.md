# Spec Delta

## Purpose

Permitir uma comparação reproduzível e auditável entre agrupamentos textuais de normas e comunidades formadas por relações normativas documentadas, com limites de interpretação explícitos.

## ADDED Requirements

### Requirement: Entradas e execução rastreáveis
O fluxo SHALL consumir um retrato identificado de normas e relações e produzir, por execução, saídas sem sobrescrever entradas ou resultados anteriores.

#### Scenario: Retrato e procedência
- **WHEN** a execução começa com entradas locais ou exportadas da base autorizada
- **THEN** registra identificadores ou hashes das entradas, origem, data, versão, parâmetros, sementes e dependências efetivas
- **AND** preserva os textos e relações de origem sem gravá-los novamente no Neo4j

#### Scenario: Indisponibilidade ou saída existente
- **WHEN** a fonte autorizada não está acessível, o retrato está incompleto ou o diretório da execução já existe
- **THEN** o fluxo para com erro explícito sem substituir dados, gerar resultados empíricos fictícios ou usar outra fonte silenciosamente

### Requirement: Auditoria de identidade e texto
O fluxo SHALL contabilizar a identidade, a qualidade observável dos textos e os motivos de exclusão com seus denominadores.

#### Scenario: Documentos e identidades ambíguos
- **WHEN** encontra identidade duplicada, inválida ou ambígua, texto ausente ou inutilizável, ou diferenças entre campos e versões
- **THEN** registra cada condição por norma e o motivo da inclusão ou exclusão, preservando múltiplos motivos
- **AND** distingue texto completo, ementa e origem conhecida ou desconhecida do conteúdo, sem tratar campo preenchido como prova de qualidade

#### Scenario: Referência não resolvida
- **WHEN** uma referência tem candidatos indistinguíveis por tipo, número, ano ou órgão disponível, ou aponta para fora do corpus
- **THEN** permanece rastreada como ambígua, não resolvida ou fora do corpus, sem escolher arbitrariamente um destino

### Requirement: Proveniência e elegibilidade das relações
O fluxo SHALL distinguir vínculos normativos documentados de associações temáticas e manter a procedência e o estado de revisão de cada registro considerado.

#### Scenario: Associação lexical não é vínculo normativo
- **WHEN** a entrada contém uma relação Norma-Tema criada por ocorrência textual ou uma associação por similaridade ou órgão
- **THEN** ela permanece separada e não integra o grafo principal de relações jurídicas entre normas

#### Scenario: Evidência insuficiente ou resolução duvidosa
- **WHEN** uma relação não oferece evidência recuperável que sustente operação, direção e destino, ou a resolução permanece duvidosa
- **THEN** o registro fica em fila rastreável, com fonte, método, versão, situação e motivo, fora das arestas elegíveis
- **AND** uma extração automática não é rotulada como conferida por pessoa apenas por ser determinística

#### Scenario: Relação documentada
- **WHEN** há evidência rastreável de alteração, revogação ou regulamentação entre normas com direção e destino resolvidos
- **THEN** a saída registra origem, destino, tipo, trecho ou localizador, fonte, método, versão, regra de resolução, revisão e decisão de uso
- **AND** preserva o alcance da operação sem converter alteração ou revogação parcial em revogação integral

### Requirement: Auditoria humana independente da extração
O estudo SHALL produzir quadros e registros reproduzíveis para auditoria humana de relações existentes e para busca de omissões em documentos.

#### Scenario: Erros suspeitos e relações existentes
- **WHEN** um retrato é selecionado para auditoria
- **THEN** todas as autorrelações são submetidas à inspeção e as demais relações são selecionadas aleatoriamente com semente e estratos por tipo definidos previamente
- **AND** população, unidade, tamanho, critérios, julgamentos, discrepâncias e denominadores são registrados; a inspeção dirigida não é apresentada como taxa geral

#### Scenario: Omissões e candidatos
- **WHEN** são procuradas relações ausentes da extração
- **THEN** há amostra de documentos selecionados independentemente de arestas ou verbos e amostra separada de candidatos encontrados por busca e não capturados
- **AND** candidatos e referências anotadas por pessoa são mantidos separados, com seus respectivos quadros, regras e incertezas
- **AND** uma busca por palavras não é tratada como gabarito de todas as relações do corpus

#### Scenario: Indicadores de auditoria
- **WHEN** existe referência manual suficiente e aplicável
- **THEN** o relatório apresenta numeradores, denominadores, regras e limites para proporção de extrações confirmadas e recuperação das relações anotadas
- **AND** diferenças de estratos e dependências entre relações são consideradas antes de inferir um valor para outra população

### Requirement: Universo comum e grafo de análise
O fluxo SHALL aplicar os métodos textual e estrutural às mesmas normas elegíveis, com rótulos alinhados por identificador estável.

#### Scenario: Construção e exclusões
- **WHEN** o subgrafo induzido pelas normas de identidade válida e texto utilizável é construído
- **THEN** registra todos os nós e isolados antes de excluir isolados da comparação principal
- **AND** preserva a relação original direcionada e transforma pares distintos elegíveis em arestas simples não direcionadas e não ponderadas, excluindo autorrelações e consolidando duplicatas

#### Scenario: Vetor textual inutilizável
- **WHEN** uma norma não produz vetor textual utilizável
- **THEN** ela é excluída de ambas as partições com motivo registrado, o grafo induzido e seus isolados são recalculados e os conjuntos de identificadores das duas partições são idênticos

#### Scenario: Ordem de entrada alterada
- **WHEN** as mesmas normas e rótulos são apresentadas em ordem diferente
- **THEN** o alinhamento para comparação permanece correto por identificador e não pela posição original

### Requirement: Agrupamento textual reproduzível
O fluxo SHALL selecionar a quantidade de grupos apenas com critérios textuais previamente registrados, sem usar concordância com comunidades.

#### Scenario: Seleção de k
- **WHEN** há população suficiente para comparar candidatos
- **THEN** usa TF-IDF esparso e k-means com as configurações registradas, testa k de 2 a 10 menores que a população e compara silhouette cosseno na mesma amostra fixa de até 2.000 normas
- **AND** escolhe o maior valor válido e o menor k em empate, registrando candidatos, falhas e tamanhos de grupos

#### Scenario: Nenhum candidato avaliável
- **WHEN** nenhum k tem silhouette aplicável ou o vocabulário é vazio
- **THEN** registra o motivo e interrompe o resultado principal para decisão humana, sem escolher k por ARI, NMI ou quantidade de comunidades

### Requirement: Comunidades e viabilidade descritiva
O fluxo SHALL calcular comunidades e estatísticas do grafo elegível, declarando casos em que a comparação não é interpretável.

#### Scenario: Fragmentação e comunidades
- **WHEN** existem arestas elegíveis e população suficiente
- **THEN** registra nós, arestas, isolados antes da exclusão, distribuição de grau, componentes e tamanhos, maior componente, comunidades e tamanhos, modularidade e proporção em comunidades unitárias
- **AND** compara a partição comunitária à divisão por componentes e relata coincidência e restrição interpretativa quando ocorrer

#### Scenario: Grafo sem arestas ou partição degenerada
- **WHEN** o grafo não tem arestas, a população é insuficiente ou uma partição é degenerada
- **THEN** registra o impedimento ou a limitação específica sem tratar o número devolvido pela biblioteca como concordância substantiva
- **AND** não troca automaticamente a pergunta por análise de pares

### Requirement: Métricas e caracterização auditáveis
O fluxo SHALL apresentar concordância e descrição dos grupos com evidências e limitações, sem afirmar qualidade jurídica nem causalidade a partir das métricas.

#### Scenario: Comparação de partições
- **WHEN** as duas partições são avaliáveis e abrangem os mesmos identificadores
- **THEN** salva ARI, NMI com a variante declarada, tabela de contingência, rótulos e tamanhos
- **AND** identifica silhouette como avaliação textual, modularidade como propriedade do grafo e NMI como não ajustada ao acaso

#### Scenario: Interpretação e valor ausente
- **WHEN** descreve grupos e exemplos de concordância ou divergência
- **THEN** registra identificadores, termos, anos disponíveis, relações e respectivas evidências, distinguindo hipótese de conferência humana
- **AND** reporta métricas baixas ou indisponíveis com suas razões, sem inventar explicações ou substituir ausências por zero

### Requirement: Produtos e reprodutibilidade
O fluxo SHALL disponibilizar arquivos suficientes para reexecutar e auditar os resultados do retrato congelado.

#### Scenario: Execução completa
- **WHEN** uma execução termina com dados e partições avaliáveis
- **THEN** produz configuração, auditoria, procedência e registros manuais, viabilidade, atribuições, contingência, métricas e resumo legível em diretório exclusivo
- **AND** registra comandos, versões, regras, hashes, data e sementes sem segredos

#### Scenario: Repetição e análises opcionais
- **WHEN** a mesma entrada congelada é reexecutada com ambiente e parâmetros registrados
- **THEN** permite verificar a equivalência dos resultados e registra limitações das bibliotecas e eventuais diferenças
- **AND** identifica análises de sensibilidade separadamente, conserva populações comparáveis e não seleciona resultados mais favoráveis como principais
