# Pesquisa — backends secundários de reranking

Change: `add-reranker-fallback`  
Fase: RESEARCH — shortlist para gate humano; nenhuma implementação/código alterado.

## Contexto e critérios

O `src/retrieval/reranker.py` usa `requests.post` contra ZeroEntropy (`/v1/models/rerank`), com `query`, `documents`, `top_n`, `latency` e Bearer token; a camada espera resultado indexado para aplicar scores nos chunks. O problema relatado é HTTP 503 no provedor primário. O segundo backend deve chamar um fornecedor/infra independente, devolver associação documento-score e atender principalmente textos jurídicos em português. O ambiente listado para o projeto inclui Python, requests, Neo4j e LLMs OpenRouter/Ollama. Retry/backoff do primário está no escopo separado desta change; não deve ser confundido com a seleção do secundário.

**Critério recomendado de seleção:** integração explícita com `requests`/HTTP simples; suporte multilíngue/português; independência do ZeroEntropy; custos/limites configuráveis; opção controlável caso a rede/credenciais secundárias falhem. Scores dos modelos têm escalas diferentes: usar ordenação/índice retornado pelo secundário, não comparar diretamente scores entre backends nem fundi-los sem calibração.

## Shortlist

| Candidato | Versão/modelo, licença e maturidade | Encaixe e tradeoffs |
|---|---|---|
| **Cohere Rerank API** | `rerank-v4.0-fast` ou `rerank-v4.0-pro` (API v2); `rerank-v3.5` também documentado. Serviço proprietário/hosted API; licença de pesos não aplicável (pesos não publicados como pacote self-hosted). API de produto madura, documentação e endpoint versionado. | `POST https://api.cohere.com/v2/rerank`, JSON com `model`, `query`, `documents`; sem SDK novo, pode integrar via `requests`. Doc recomenda não enviar mais de 1.000 documentos por chamada. Modelo v3.5 multilíngue; v4 API oferece opções fast/pro. Boa separação de fornecedor em relação ao ZeroEntropy e formato quase igual ao fluxo atual. Requer credencial, saída à internet, política de dados e monitoramento de quota/preço; outro serviço externo não protege contra falha geral de rede. Limites efetivos e preço dependem do tier/contrato. |
| **Jina AI Reranker API** | Endpoint `https://api.jina.ai/v1/rerank`; `jina-reranker-v3.5` é o modelo textual atual na página consultada; API hosted. O modelo v2 (jun/2024) permanece disponível segundo Jina; pesos v3/v2 têm licenciamento distinto/NC indicado para v3 na página, então não presumir uso comercial local sem revisão. API comercialmente contratável; ver termos vigentes. | API de rerank dedicada com autenticação por token; fácil adaptação em Python requests. Jina anuncia modelos multilíngues; v3.5 é listwise, 0.6B e contexto 131K, enquanto o limite efetivo da chamada deve ser confirmado/configurado. Página publica limite por tier (por exemplo, free 100 RPM/100k TPM; tiers acima maiores), sujeito a alterações. Pro: fornecedor alternativo, linguagem/multimodalidade/estruturados na família. Contra: formato/semântica de lista, token limits, custo/quota e possível licença não comercial para pesos se futuramente optar por self-host. |
| **BAAI `bge-reranker-v2-m3` self-hosted** | Modelo cross-encoder multilíngue do BAAI, 278M parâmetros conforme materiais oficiais/derivados, model card Apache-2.0; projeto FlagEmbedding está ativo e maduro (repositório com releases, documentação de inferência). | Executar localmente ou expor um endpoint interno; converter entrada em pares query-document e retornar índices/scores. Pode ser acessado via HTTP pelo padrão `requests` se servido (ex. serviço Python interno), ou chamado direto por lib Python. Independência de API externa e maior controle de dados; Apache-2.0 permite uso comercial conforme condições da licença. Tradeoff importante: memória/CPU/GPU, download/atualização do modelo, latência concorrente e custo operacional; executar no mesmo host pode competir com aplicação. O repo não indica atualmente uma stack de inferência de reranker instalada, logo não é substituto plug-and-play sem infraestrutura adicional. |

## Recomendação

**RECOMENDADO para primeiro secundário: Cohere `rerank-v4.0-fast`**. A solução hosted é o caminho de menor carga operacional e o contrato HTTP documentado (query + documents → resultados ordenados com relevância) encaixa na fronteira que hoje já usa `requests`; mantém falha primária ZeroEntropy independente do provedor secundário. Selecionar `fast` conservadoramente como caminho de contingência de disponibilidade/latência; validar qualidade com corpus jurídico em português antes de promover para tráfego geral. `rerank-v4.0-pro` fica como alternativa se avaliação demonstrar qualidade adicional que justifique latência/custo.

**Alternativa de resiliência máxima:** `BAAI/bge-reranker-v2-m3` atrás de serviço interno, se a equipe aceitar operar e dimensionar inferência; reduz dependência de terceiros e mantém dados dentro da infraestrutura. Jina é outra opção hosted válida, mas a lista de limites por tier e o comportamento de lista longa precisam ser alinhados com a carga real.

### Gate humano / decisões ainda necessárias

1. Aprovar Cohere v4.0-fast como secundário, ou preferir self-hosted BGE (mais infraestrutura, menos dependência externa)?
2. Aprovar envio de documentos jurídicos potencialmente sensíveis a um segundo fornecedor SaaS; revisar retenção, região, DPA/termos e preço contratual antes de produção.
3. Fixar modelos/tier e limites de documentos/tokens após benchmark em queries representativas em português; não transportar scores crus entre ZeroEntropy e fallback.

## Fontes

Fontes consultadas via MCP Parallel Web Search; prioridade a documentação/model cards primários. Preços, disponibilidade e limites podem mudar; confirmar no onboarding/contrato antes de codificar.

- Cohere — Rerank API v2, schema/endpoint/model IDs: https://docs.cohere.com/reference/rerank
- Cohere — overview de Rerank: https://docs.cohere.com/docs/rerank-overview
- Jina — Reranker API, modelos e contexto: https://jina.ai/reranker/
- Jina — limites por tier da API: https://jina.ai/api-dashboard/rate-limit
- BAAI — model card `bge-reranker-v2-m3`, Apache-2.0 e instruções Transformers/Sentence Transformers: https://huggingface.co/BAAI/bge-reranker-v2-m3
- BAAI — repositório FlagEmbedding (reranker inference e manutenção do toolkit): https://github.com/FlagOpen/FlagEmbedding
