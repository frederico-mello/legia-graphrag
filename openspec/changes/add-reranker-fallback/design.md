# Design

## Context

Consulte `proposal.md` para motivação. `src/retrieval/reranker.py` chama ZeroEntropy por HTTP com timeout de 60 segundos e retorna chunks originais quando há erro; não há retry nem informação explícita sobre o resultado. Consumidores em `src/retrieval/hybrid.py` e `src/retrieval/agent.py` registram sucesso baseado na chamada/contagem de chunks, não em confirmação de ranking aplicado. O protocolo de candidatos inclui texto e associação por índice; os chunks carregam metadados próprios que precisam sobreviver à reordenação.

## Goals / Non-Goals

**Goals:**
- Limitar o impacto de falhas transitórias do ZeroEntropy com retries e backoff limitado antes da cascata.
- Adicionar Cohere Rerank API v2 como secundário por `requests`, sem SDK novo, com `rerank-v4.0-fast` como padrão.
- Manter associação índice-documento-chunk e usar a ordem retornada pela Cohere sem comparar scores entre modelos.
- Distinguir por chamada sucesso no primário, sucesso no secundário e reranking pulado, inclusive em logs de consumidores.
- Permitir desligar/configurar a integração e estabelecer as condições operacionais de envio de dados.

**Non-Goals:**
- Substituir ZeroEntropy como primário, ajustar a fusão híbrida α/β, ou calibrar/fundir scores entre provedores.
- Adicionar SDK, persistência de resultados, telemetria nova ou política geral de retry para outros serviços.
- Fazer benchmark de relevância como parte da execução desta change; a validação de qualidade jurídica é gate de rollout.

## Decisions

1. **Sequência de provedores: retry no primário, depois fallback.** Tratar 429/5xx, timeout e erros de conexão como transitórios; erros HTTP 4xx restantes e resposta malformada não devem ser repetidos sem expectativa de recuperação, mas seguem para a cascata quando ela estiver habilitada. Limitar a três tentativas totais do primário (incluindo a primeira), com backoff exponencial e teto curto (base 0,5 s, máximo 4 s) e timeout por tentativa configuráveis. A política reduz esperas ilimitadas e permite ajuste operacional; não introduz retry para a Cohere.

2. **Cohere por HTTP direto.** Chamar `https://api.cohere.com/v2/rerank` via `requests.post`, autenticar com credencial própria e enviar `model`, `query`, `documents` e limite de resultados. Configuração independente: fallback desabilitado por padrão até rollout explícito, credencial `COHERE_API_KEY` e modelo default `rerank-v4.0-fast`. Não reutilizar credencial/configuração do ZeroEntropy. O endpoint aceita lista de documentos; limitar itens ao teto documentado/operacional de 1.000 e deixar os limites efetivos de tokens/tier para configuração e validação de carga.

3. **Usar somente ranking secundário ordenado.** Mapear os índices válidos da resposta para a lista de documentos enviada e daí para os chunks originais. Usar a sequência de resultados retornada como ordem, sem normalizar, misturar ou comparar `relevance_score` da Cohere com o score ZeroEntropy. Preservar metadados existentes e campos de ranking de compatibilidade; índices ausentes/inválidos não podem deslocar a associação dos demais documentos.

4. **Resultado por requisição, não estado compartilhado.** Representar o resultado interno com chunks mais um status/backend (`zeroentropy`, `cohere` ou `skipped`) e, para `skipped`, uma razão segura. Atualizar todos os consumidores internos para usar os chunks e registrar o backend efetivamente aplicado. Evitar atributo mutável no singleton para armazenar “último backend”, que confundiria logs sob chamadas concorrentes. Não registrar consulta/documentos, chaves ou payloads.

5. **Falha dupla degrada sem abortar.** Se o primário esgotar tentativas e o secundário estiver desabilitado/sem credencial, ou se a chamada secundária falhar/responder inválido, devolver os chunks originais e marcar `skipped`. A consulta continua como hoje. Logar tentativas/falhas necessárias para diagnóstico e um estado final consistente, sem mensagem de sucesso para ranking pulado.

6. **Gate de produção para dados.** O envio de documentos à Cohere está aprovado. Antes de ativar o fallback em produção, concluir e registrar revisão de DPA, retenção e região, além de verificar os limites/custos contratados. Enquanto esse gate não estiver fechado, manter o fallback desabilitado no ambiente de produção; não bloquear testes controlados fora de produção.

## Risks / Trade-offs

- Backoff e retries aumentam a latência quando o primário está indisponível; tentativas e timeouts limitados, configuráveis e um secundário sem retries limitam o pior caso.
- A Cohere adiciona dependência de rede, quota, custo e política SaaS; independência de fornecedor não protege contra falha geral de rede. O gate operacional e a opção de desabilitar evitam ativação não aprovada.
- A mudança do retorno interno para incluir status exige migrar todos os consumidores e atualizar seus contratos/testes. Retorno explícito por chamada evita estado global incorreto em concorrência.
- Usar a ordenação sem score secundário preserva semântica sem calibração, mas pode produzir valores de `rerank_score` com convenção diferente; consumidores devem tratar `rerank_rank`/ordem como autoridade do backend selecionado e não comparar scores entre provedores.
- `rerank-v4.0-fast` e limites da Cohere podem mudar conforme tier/documentação; mantê-los configuráveis e validar carga e qualidade jurídica antes de ampliar tráfego.
