# Tasks

## 1. A — UI e pipeline de recuperação

- [x] 1.1 Normalizar os resultados de cada caminho de recuperação para `norma_tipo`, `norma_numero`, `norma_id` e `chunk_id` opcional, sem inferir a norma de um `id` ambíguo; verificar com testes por caminho que `norma_id` e `chunk_id` permanecem distintos.
- [x] 1.2 Ajustar a substituição de duplicatas em `ranking.py` para preencher campos normativos vazios do vencedor com os valores disponíveis no perdedor, sem alterar o vencedor por score; verificar com testes de score maior, campos preservados e campos já preenchidos.
- [x] 1.3 Registrar payload por turno com `turn_id`, status, evidências e filtros, usando `hybrid_score` ou o score do caminho; verificar com testes para resultados, busca concluída vazia e falha/incompleta, assegurando que falha não vira ausência de resultados.
- [x] 1.4 Limitar `trecho` a 400 caracteres com reticências quando truncado e manter integrais os identificadores normativos; verificar o limite e os campos completos com um caso acima de 400 caracteres.
- [x] 1.5 Associar payload ao estado de sessão pela chave do ID da mensagem do assistente em `metadata.id`, e limpar chatbot, painel de contexto e evidências na mesma ação; verificar em execução Gradio que turnos distintos continuam recuperáveis e a limpeza esvazia os três estados.
- [x] 1.6 Atualizar a documentação do fluxo de consulta com o contrato de evidências e os três estados; verificar que nomes, campos e semântica documentados coincidem com a spec `turn-evidence`.

## 2. B — graph_analysis e consulta de estatísticas do corpus

- [x] 2.1 Implementar a consulta Neo4j de contagens por tipo, órgão e fonte, excluindo identificadores `pag-` e `not-`, sem usar o JSON de avaliação nem o total fixo; verificar com teste de consulta/dados controlados que cada agregação exclui esses registros.
- [x] 2.2 Incluir agregação temática opcional derivada de `REGULAMENTA`; verificar que quando habilitada os resultados agrupam por tema e que o caminho básico funciona sem ela.
- [x] 2.3 Expor uma função Python de estatísticas com cache em memória de TTL e timestamp de geração, chamada durante a montagem da UI sem criar servidor HTTP; verificar primeira leitura, reutilização dentro do TTL e atualização após expiração com timestamps correspondentes, e verificar com Neo4j indisponível que a montagem da UI continua normalmente com as estatísticas em estado indisponível, sem contagem nem timestamp falso, com a falha apenas no log e sem derrubar o boot.
- [x] 2.4 Documentar as contagens disponíveis, filtros de exclusão, TTL e timestamp para consumidores da função; verificar a documentação contra a spec `corpus-statistics` e a assinatura de saída implementada.
- [x] 2.5 Verificar a integração das estatísticas na montagem da UI e a independência do fluxo offline de análise topológica; confirmar que uma solicitação entrega contagens Neo4j com timestamp e que a análise offline continua produzindo sua saída existente.