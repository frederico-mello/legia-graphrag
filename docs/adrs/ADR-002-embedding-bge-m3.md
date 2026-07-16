# ADR-002: Modelo de Embedding BAAI/bge-m3

- **Status**: Aceito
- **Data**: 2026-06-29
- **Contexto**: Embeddings devem ser multilíngues (PT-BR + citações latinas), sem custo de API (executar on-prem via Ollama), e suportar documentos longos (chunks de ~512 tokens).

## Decisão

Adotar **BAAI/bge-m3** (1024 dimensões) via Ollama local (`OLLAMA_EMBED_MODEL=bge-m3:latest`).

## Consequências

- **Positivas**: gratuito; multilíngue; suporta textos longos; estado-da-arte em retrieval multi-idioma (2024).
- **Negativas**: requer Ollama rodando localmente (latência ~50-200ms por embedding); velocidade depende de GPU disponível.

## Alternativas consideradas

- **OpenAI text-embedding-3-small**: caro; dependência externa; viola "LLM não pode ser fonte principal".
- **sentence-transformers/paraphrase-multilingual-mpnet-base-v2**: menor qualidade que bge-m3 em PT-BR.
- **multilingual-e5-large**: similar; menos testado em domínio jurídico.
