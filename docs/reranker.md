# Reranker — operação, parâmetros e gate do backend Cohere

Guia operacional do reranking em cascata implementado em
`src/retrieval/reranker.py` (change `add-reranker-fallback`).

## 1. Visão geral

Cada chamada de reranking passa por uma **interface única**:

```python
from src.retrieval.reranker import get_reranker

resultado = get_reranker().rerank(query=consulta, chunks=candidatos, top_k=10)
chunks = resultado.chunks
```

Ordem da cascata:

1. **Primário ZeroEntropy Zerank-2** (`POST {ZEROENTROPY_API_URL}/v1/models/rerank`)
   com retry/backoff limitados para falhas transitórias.
2. **Secundário Cohere Rerank API v2** (`POST https://api.cohere.com/v2/rerank`)
   apenas após falha final ou indisponibilidade do primário, e somente se o
   fallback estiver **habilitado** (`opt-in`) e com credencial.
3. Se nenhum backend responder, os **chunks originais são devolvidos** e a
   consulta continua normalmente — o reranking é reportado como `skipped`.

### Contrato de retorno (`RerankResult`)

| Campo    | Valores                                                        |
|----------|----------------------------------------------------------------|
| `chunks` | lista reordenada, ou os chunks originais quando `skipped`      |
| `backend`| `zeroentropy`, `cohere` ou `skipped`                           |
| `reason` | razão segura quando `skipped` (código puro, sem consulta/documentos/chaves) |

Códigos de `reason`: `sem_documentos`, `top_k_invalido`, `cascata_desabilitada`,
`cascata_sem_credencial`, `cascata_falhou`.

`resultado.applied` é `True` somente quando um backend válido aplicou a
ordenação. Consumidores usam `resultado.chunks`/`resultado.backend` — nunca
tratam o retorno como lista crua.

## 2. Primário ZeroEntropy — retry e backoff

| Variável de ambiente             | Default | Descrição                                            |
|----------------------------------|---------|------------------------------------------------------|
| `ZEROENTROPY_API_KEY`            | (vazio) | Credencial Bearer do ZeroEntropy                     |
| `ZEROENTROPY_API_URL`            | `https://api.zeroentropy.dev` | URL base                              |
| `ZEROENTROPY_RERANK_MODEL`       | `zerank-2` | Modelo de reranking                              |
| `ZEROENTROPY_RERANK_LATENCY`     | `fast`  | Modo de latência (`fast`/`slow`)                     |
| `ZEROENTROPY_RERANK_MAX_ATTEMPTS`| `3`     | Limite **total** de tentativas (inclui a primeira)   |
| `ZEROENTROPY_RERANK_TIMEOUT`     | `60.0`  | Timeout **por tentativa**, em segundos               |
| `ZEROENTROPY_RERANK_BACKOFF_BASE`| `0.5`   | Base do backoff exponencial, em segundos             |
| `ZEROENTROPY_RERANK_BACKOFF_MAX` | `4.0`   | Teto do backoff, em segundos                         |

A configuração do primário é **independente** da cascata: os `ZEROENTROPY_*`
não afetam a Cohere (e vice-versa).

Valores inválidos nunca interrompem a consulta: timeout não finito ou `<= 0`,
backoff negativo e `MAX_ATTEMPTS` não finito (`inf`/`nan`) caem nos defaults
seguros, e `COHERE_RERANK_MAX_DOCUMENTS` acima do teto é limitado a `1000`.
A validação vale para o ambiente **e** para argumentos explícitos em código.

### O que dispara retry

| Situação                                   | Retry? |
|--------------------------------------------|--------|
| HTTP 429                                    | sim    |
| HTTP 5xx (500, 502, 503, 504, ...)          | sim    |
| Timeout                                     | sim    |
| Erro de conexão (inclui SSL/proxy)          | sim    |
| HTTP 4xx que não seja 429                   | não    |
| Resposta JSON inválida / fora do contrato   | não    |

Backoff exponencial: `min(base × 2^(tentativa-1), teto)` → com os defaults,
espera de `0.5 s` após a 1ª falha e `1.0 s` após a 2ª (teto `4.0 s`).

Erros **não transitórios** encerram as tentativas do primário e seguem para a
cascata quando ela estiver habilitada. Não há retry na Cohere.

### Latência máxima esperada

Pior caso teórico por consulta (defaults):

```
tentativas × timeout + (tentativas − 1) × backoff_max = 3 × 60 s + 2 × 4 s = 188 s
```

Com backoffs reais dos defaults (0,5 s + 1,0 s) o pior caso é ≈ `181,5 s`, e a
maioria das falhas rápidas custa só a soma dos backoffs (~`1,5 s`) mais o tempo
dos timeouts. Reduza `ZEROENTROPY_RERANK_TIMEOUT`/`MAX_ATTEMPTS` para limitar
o pior caso em produção.

## 3. Secundário Cohere — credenciais, modelo e limites

| Variável de ambiente            | Default                            | Descrição                                            |
|---------------------------------|------------------------------------|------------------------------------------------------|
| `RERANK_FALLBACK_ENABLED`       | `false` (**opt-in**)               | Habilita a cascata Cohere                            |
| `COHERE_API_KEY`                | (vazio)                            | Credencial da Cohere (Bearer)                        |
| `COHERE_RERANK_URL`             | `https://api.cohere.com/v2/rerank` | Endpoint v2                                          |
| `COHERE_RERANK_MODEL`           | `rerank-v4.0-fast`                 | Modelo padrão                                        |
| `COHERE_RERANK_TIMEOUT`         | `30.0`                             | Timeout do único POST, em segundos                   |
| `COHERE_RERANK_MAX_DOCUMENTS`   | `1000`                             | Teto de documentos por chamada (doc. Cohere: 1.000)  |

Regras de uso:

- Credencial **própria**: nunca reutiliza `ZEROENTROPY_API_KEY`.
- Chamada única, **sem retry**; a falha do secundário vira `skipped`.
- Apenas consulta e textos candidatos são enviados — nada de metadados
  internos, chaves ou payloads de outras camadas.
- Ordenação vem **somente** dos índices retornados pela Cohere; os scores
  `relevance_score` da Cohere **não são comparados nem fundidos** com os do
  ZeroEntropy. Consumidores devem tratar `rerank_rank`/ordem como autoridade.
- Documentos excedentes ao limite são cortados preservando a associação
  documento → chunk; índices ausentes, inválidos ou duplicados não deslocam a
  associação dos demais.

### Gate operacional antes da produção

O envio de documentos ao SaaS Cohere está aprovado em princípio, mas o
fallback **permanece desabilitado em produção** até o gate abaixo ser
concluído e registrado:

- [ ] Revisão de **DPA** (Data Processing Agreement) e termos vigentes.
- [ ] Revisão de **retenção** de dados (logs, temporização, opt-out).
- [ ] Revisão de **região** de processamento e requisitos de residência.
- [ ] Limites e custos contratados verificados (tier, RPM/TPM, preço por 1k docs).
- [ ] Benchmark de qualidade jurídico em português antes de ampliar tráfego.

Checklist de rollout:

1. Confirmar `RERANK_FALLBACK_ENABLED` **ausente ou `false`** em produção.
2. Concluir e registrar o gate (DPA/retenção/região/custos).
3. Definir `COHERE_API_KEY` apenas no ambiente de teste/staging.
4. Validar com falha simulada do primário (503) e conferir o log
   `reranking aplicado pelo backend cohere`.
5. Habilitar `RERANK_FALLBACK_ENABLED=true` em produção somente após 1–4.

Nunca coloque chaves em arquivos versionizados: use `.env` (gitignored) ou o
gerenciador de segredos do ambiente.

## 4. Semântica dos logs

| Situação                                                | Nível   | Mensagem                                             |
|---------------------------------------------------------|---------|------------------------------------------------------|
| Primário aplicou a ordenação                            | `INFO`  | `reranking aplicado pelo backend zeroentropy em N chunks` |
| Cohere aplicou a ordenação                              | `INFO`  | `reranking aplicado pelo backend cohere em N chunks` |
| Reranking pulado por falta de configuração              | `DEBUG` | `reranking pulado (<razão>); N chunks na ordem original` |
| Reranking pulado após falha de backend                  | `WARNING` | idem, com a razão segura                           |
| Tentativa transitória repetida                          | `WARNING` | `tentativa i/N falhou (<código>); próxima tentativa em Xs` |

Os logs de reranking **não** contêm consulta, documentos, payloads nem chaves —
apenas códigos de erro, contagens e o backend aplicado. Nenhuma mensagem de
`aplicado` é emitida quando o ranking falhou ou foi pulado.

## 5. Testes

```bash
python -m pytest tests/test_reranker_fallback.py -v
python -m pytest tests/ -q
```

`tests/test_reranker_fallback.py` cobre: defaults de configuração em ambiente
sem valores explícitos, retry/backoff, contrato HTTP da Cohere, limite de
1.000 documentos, ordem da cascata, mapeamento por índice, falha dupla,
estados `zeroentropy`/`cohere`/`skipped`, logs dos consumidores e o gate de
produção.
