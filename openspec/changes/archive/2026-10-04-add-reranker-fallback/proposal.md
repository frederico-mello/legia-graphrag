# Proposal

## Why

Respostas HTTP 503 do ZeroEntropy Zerank-2 degradam o ranking sem recuperação confiável: não há retry e `hybrid.py`/`agent.py` registram “reranking aplicado” mesmo quando a API falha. Uma política explícita de retry/backoff, cascata para um backend independente e logs que informem o resultado real torna a falha transitória recuperável e a degradação observável.

## What Changes

- Adicionar retry com backoff configurável para falhas transitórias do ZeroEntropy, preservando o provedor primário e seu contrato atual.
- Adicionar Cohere Rerank API v2 (`POST /v2/rerank` via `requests`, sem SDK novo), usando `rerank-v4.0-fast` como backend secundário em cascata após esgotar tentativas do primário.
- Usar somente a ordenação de resultados do backend secundário para reordenar chunks; não comparar nem fundir scores crus da Cohere e do ZeroEntropy.
- Tornar explícito no resultado/log qual backend aplicou o reranking ou que o reranking foi pulado, corrigindo mensagens enganosas em `hybrid.py` e `agent.py`.
- Se ambos os backends falharem ou o fallback não estiver configurado/habilitado, preservar os chunks originais e reportar que o reranking foi pulado, sem interromper a consulta.
- Registrar gate operacional: o envio de documentos ao SaaS Cohere foi aprovado; revisão de DPA, retenção e região segue obrigatória antes de habilitar em produção.

## Capabilities

### New Capabilities
- `reranker-fallback`: Retry/backoff do reranker primário, fallback Cohere em cascata, preservação do contrato de chunks e relato fiel do backend/estado do reranking.

### Modified Capabilities
- Nenhuma. A change encapsula a resiliência e observabilidade do reranking, sem alterar requisitos de busca híbrida nem pesos α/β.

## Impact

- `src/retrieval/reranker.py` e consumidores de reranking que atualmente afirmam sucesso sem confirmação, incluindo `hybrid.py` e `agent.py`.
- Configuração operacional de tentativas/backoff, credencial e modelo da Cohere, e logs/estado de saída.
- Requer validação de falhas HTTP, timeout/conexão, sucesso em cada nível da cascata, falha dupla, estado sem reranking e associação estável entre documentos e chunks.
- Dependência de quota/custo/disponibilidade SaaS secundária; revisão operacional de DPA, retenção e região antes da produção.
