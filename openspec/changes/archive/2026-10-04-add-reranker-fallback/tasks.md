# Tasks

## 1. Retry e backoff do provedor primário

- [x] 1.1 Adicionar configuração independente para limite de tentativas, timeout e backoff limitado do ZeroEntropy, com defaults de três tentativas totais, base 0,5 s e teto de 4 s; verificar configuração por testes de unidade e ambiente sem valores explícitos.
- [x] 1.2 Implementar retry somente para HTTP 429/5xx, timeout e erro de conexão, encerrando tentativas em erros não transitórios; verificar com testes que cobrem retry, recuperação no primário, esgotamento e ausência de retry em 4xx não transitório.
- [x] 1.3 Atualizar documentação operacional do reranker com parâmetros, limites e latência máxima esperada; verificar que nomes/defaults documentados correspondem à configuração implementada.

## 2. Backend secundário Cohere

- [x] 2.1 Implementar cliente HTTP Cohere v2 via `requests` com `COHERE_API_KEY`, modelo `rerank-v4.0-fast` configurável e limite de até 1.000 documentos; verificar URL, autenticação, payload e limite com teste de contrato HTTP.
- [x] 2.2 Integrar a Cohere após falha final/indisponibilidade do primário, respeitando flag opt-in e ausência de credencial; verificar que primário saudável nunca chama Cohere e falha final chama apenas quando habilitada.
- [x] 2.3 Mapear resultados pelos índices retornados e usar sua ordem sem comparar scores crus entre fornecedores; verificar chunks reordenados, metadados preservados, resposta parcial/índices inválidos e limite `top_k` por testes.
- [x] 2.4 Devolver chunks originais e estado `skipped` diante de falha ou resposta inválida da Cohere; verificar falha dupla e falha secundária sem interrupção nem associação incorreta por testes.
- [x] 2.5 Documentar credenciais, modelo, habilitação, limites e condições de uso do backend Cohere; verificar instruções sem expor credenciais e registrar revisão de DPA, retenção e região como gate obrigatório antes da produção.

## 3. Estado explícito e logs dos consumidores

- [x] 3.1 Definir retorno por chamada com chunks, backend (`zeroentropy`, `cohere` ou `skipped`) e razão segura quando pulado; verificar estados nas rotas de sucesso primária, sucesso secundário e falha dupla por testes.
- [x] 3.2 Migrar todos os consumidores internos para o retorno explícito e ajustar `src/retrieval/hybrid.py` e `src/retrieval/agent.py` para logar o backend realmente aplicado ou reranking pulado; verificar cada caminho e garantir que nenhum log de sucesso ocorre após falha.
- [x] 3.3 Atualizar testes e documentação do contrato dos consumidores e da semântica dos logs; verificar referências de consumidores para ausência de uso do retorno antigo e logs sem consulta, documentos, payloads ou chaves.

## 4. Integração da cascata

- [x] 4.1 Executar testes integrados determinísticos para primário saudável, recuperação após retry, fallback Cohere, fallback desabilitado, credencial ausente e falha dupla; verificar ordem de chamadas, número máximo de tentativas, backend final e continuidade da consulta.
- [x] 4.2 Verificar a configuração de produção para que a Cohere permaneça opt-in até registro da revisão de DPA, retenção e região; verificar checklist operacional do rollout sem habilitar produção antes do gate.
