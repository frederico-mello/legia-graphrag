# Plano de Remediação de Segurança — Legia GraphRAG

**Data:** 29/04/2026 | **Base:** Relatório de Auditoria de Segurança (`docs/security-audit-report.md`)

---

## Visão Geral das Fases

```mermaid
flowchart TD
    P1["🔴 Fase 1: Crítico\nCredenciais e Exposição"] --> P2["🟠 Fase 2: Transporte\nTLS e Criptografia"]
    P2 --> P3["🟡 Fase 3: Hardening\nConfiguração Segura"]
    P3 --> P4["🟡 Fase 4: Qualidade\nSanitização e Boas Práticas"]
    P4 --> P5["🔵 Fase 5: Operacional\nRate Limiting e Logging"]

    P1 --- P1A["A1: .env e rotação de secrets"]
    P1 --- P1B["A2: Gradio share=False + auth"]
    P1 --- P1C["A3: Remover os.environ global"]

    P2 --- P2A["A4: verify_certs=True OpenSearch"]
    P2 --- P2B["A5: HTTPS Ollama + remover IP"]
    P2 --- P2C["A7: neo4j+s:// padronizado"]

    P3 --- P3A["A6: Validação explícita de senhas"]
    P3 --- P3B["A8: Placeholder de API key nos testes"]

    P4 --- P4A["A9: Whitelist Cypher labels"]
    P4 --- P4B["A10: Remover opensearch.json"]
    P4 --- P4C["A12: Refatorar monolitos"]

    P5 --- P5A["A11: Rate limiting + validação input"]
```

---

## 🔴 FASE 1 — CRÍTICO: Credenciais e Exposição

### Ação 1: Remover `.env` do repositório e rotacionar credenciais

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🔴 Crítica | 1 arquivo + git history | Exposição total de infraestrutura |

**Arquivos afetados:**
- [`.env`](.env) — remover do disco e do histórico git
- [`.gitignore`](.gitignore:24) — verificar que `.env` está listado
- Criar [`.env.example`](.env.example) — template sem valores reais

**Passos:**

1. **Verificar se `.env` está rastreado pelo git:**
   ```bash
   git ls-files --error-unmatch .env 2>/dev/null && echo "TRACKED" || echo "NOT TRACKED"
   ```

2. **Se estiver TRACKED (commitado), remover do histórico:**
   ```bash
   git rm --cached .env
   git commit -m "security: remove .env from tracking"
   git filter-branch --force --index-filter \
     "git rm --cached --ignore-unmatch .env" \
     --prune-empty --tag-name-filter cat -- --all
   ```
   Alternativa mais segura: usar `git-filter-repo` ou `BFG Repo-Cleaner`.

3. **Rotacionar TODAS as credenciais expostas:**
   - Gerar nova senha Neo4j (`NEO4J_PASSWORD`)
   - Gerar nova senha OpenSearch (`OPENSEARCH_PASSWORD`)
   - Revogar e gerar nova chave OpenRouter (`OPENROUTER_API_KEY`) em https://openrouter.ai/keys

4. **Criar `.env.example` como template:**
   ```bash
   # .env.example — Template de configuração
   NEO4J_URI=neo4j+s://localhost:7687
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=sua-senha-aqui
   OPENSEARCH_URI=https://ia-opensearch.tools.unesp.br
   OPENSEARCH_USER=admin
   OPENSEARCH_PASSWORD=sua-senha-aqui
   OPENROUTER_API_KEY=sk-or-v1-sua-chave-aqui
   EMBEDDING_MODEL=BAAI/bge-m3
   EMBEDDING_DIMENSION=1024
   LLM_MODEL=qwen/qwen3.6-plus
   ```

5. **Verificar `.gitignore`:**
   A linha `24` de [`.gitignore`](.gitignore:24) já contém `.env`. Confirmar que não há exclusão posterior.

**Validação:** `grep -r "orgbira2\|giv86H15\|sk-or-v1-448a" . --include="*" 2>/dev/null` deve retornar vazio.

---

### Ação 2: Desabilitar `share=True` no Gradio e adicionar autenticação

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🔴 Crítica | 1 arquivo | Exposição pública da aplicação |

**Arquivo principal:** [`teste-gradio.py`](teste-gradio.py:126)

**Passos:**

1. **Remover `share=True`:**
   ```python
   # Linha 126 — ANTES
   demo.queue().launch(share=True)
   
   # Linha 126 — DEPOIS
   demo.queue().launch(share=False, server_name="127.0.0.1", server_port=7860)
   ```

2. **Adicionar autenticação básica via variáveis de ambiente:**
   ```python
   # No topo do arquivo, após imports
   GRADIO_USER = os.getenv("GRADIO_USER", "")
   GRADIO_PASSWORD = os.getenv("GRADIO_PASSWORD", "")
   
   # Na função main(), antes de demo.queue().launch():
   auth = None
   if GRADIO_USER and GRADIO_PASSWORD:
       auth = (GRADIO_USER, GRADIO_PASSWORD)
       print("🔒 Autenticação Gradio ativada")
   else:
       print("⚠️  Gradio sem autenticação — configure GRADIO_USER e GRADIO_PASSWORD")
   
   demo.queue().launch(share=False, server_name="127.0.0.1", auth=auth)
   ```

3. **Adicionar ao `.env.example`:**
   ```bash
   GRADIO_USER=admin
   GRADIO_PASSWORD=sua-senha-gradio
   ```

**Validação:** Acessar `http://127.0.0.1:7860` e verificar que pede usuário/senha.

---

### Ação 3: Remover `os.environ["OPENAI_API_KEY"]` global

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🔴 Crítica | 1 arquivo + 1 caller | Vazamento de API key para subprocessos |

**Arquivo principal:** [`legia_graphrag.py`](legia_graphrag.py:61-66) — função `setup_openrouter_env()`

**Passos:**

1. **Refatorar `setup_openrouter_env()` para não poluir `os.environ`:**
   ```python
   # REMOVER a função setup_openrouter_env() completamente
   # ou transformá-la em no-op / factory:
   
   def create_openrouter_llm(model_name: str = "qwen/qwen3.6-plus", temperature: float = 0.0):
       """Cria um LLM configurado para OpenRouter SEM poluir os.environ."""
       from neo4j_graphrag.llm import OpenAILLM
       return OpenAILLM(
           model_name=model_name,
           model_params={"temperature": temperature},
           api_key=OPENROUTER_API_KEY,
           base_url=OPENROUTER_API_URL
       )
   ```

2. **Remover chamadas a `setup_openrouter_env()`:**
   - [`legia_graphrag.py`](legia_graphrag.py:322) — dentro de `query_neo4j_graphrag()`, remover a chamada
   - [`legia_graphrag.py`](legia_graphrag.py:378) — dentro de `query_hybrid_graphrag()`, remover a chamada
   - [`test_vector_retriever.py`](test_vector_retriever.py:11) — remover `setup_openrouter_env()` e usar `create_openrouter_llm()`

3. **Substituir o uso do embedder nos testes:**
   ```python
   # test_vector_retriever.py - ANTES (linha 11-16)
   setup_openrouter_env()
   embedder = OpenAIEmbeddings(
       model='openai/text-embedding-3-small',
       api_key=os.getenv('OPENROUTER_API_KEY', 'sk-1'),
       base_url='https://openrouter.ai/api/v1'
   )
   
   # test_vector_retriever.py - DEPOIS
   from legia_graphrag import OPENROUTER_API_KEY, OPENROUTER_API_URL
   if not OPENROUTER_API_KEY:
       raise RuntimeError("OPENROUTER_API_KEY não configurada")
   embedder = OpenAIEmbeddings(
       model='openai/text-embedding-3-small',
       api_key=OPENROUTER_API_KEY,
       base_url=OPENROUTER_API_URL
   )
   ```

**Validação:** `grep -n "os.environ\[.OPENAI" *.py` deve retornar vazio.

---

## 🟠 FASE 2 — ALTA: Transporte TLS e Criptografia

### Ação 4: Habilitar `verify_certs=True` no OpenSearch

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🟠 Alta | 2 arquivos | MITM em conexão OpenSearch |

**Arquivos afetados:**
- [`migrate_opensearch_chunks.py`](migrate_opensearch_chunks.py:67-70) — classe `OpenSearchClient.__init__`
- [`migrate_opensearch_to_neo4j.py`](migrate_opensearch_to_neo4j.py:92-98) — classe `OpenSearchClient.__init__`

**Passos:**

1. **Adicionar variável de ambiente para controlar verificação SSL:**
   ```python
   # Em constants.py ou em cada arquivo:
   import os
   OPENSEARCH_VERIFY_CERTS = os.getenv("OPENSEARCH_VERIFY_CERTS", "true").lower() not in ("false", "0", "no")
   ```

2. **Alterar `migrate_opensearch_chunks.py` linha 69:**
   ```python
   # ANTES
   self.client = OpenSearch(
       [uri],
       http_auth=(user, password),
       use_ssl=True,
       verify_certs=False   # <-- REMOVER
   )
   # DEPOIS
   self.client = OpenSearch(
       [uri],
       http_auth=(user, password),
       use_ssl=True,
       verify_certs=OPENSEARCH_VERIFY_CERTS,
   )
   ```

3. **Alterar `migrate_opensearch_to_neo4j.py` linhas 95-96:**
   ```python
   # ANTES
   verify_certs=False,
   ssl_show_warn=False,
   # DEPOIS
   verify_certs=OPENSEARCH_VERIFY_CERTS,
   # ssl_show_warn=False REMOVIDO
   ```

4. **Documentar no `.env.example`:**
   ```bash
   # Desabilitar apenas em desenvolvimento local com certificado autoassinado
   OPENSEARCH_VERIFY_CERTS=true
   ```

**Validação:** Em ambiente de produção, a conexão OpenSearch deve usar TLS validado.

---

### Ação 5: Substituir IP hardcoded + HTTP por HTTPS no Ollama

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🟠 Alta | 2 arquivos | Exposição de topologia de rede + tráfego em texto plano |

**Arquivos afetados:**
- [`embedder.py`](embedder.py:39) — `OLLAMA_BASE_URL`
- [`enrich_graph.py`](enrich_graph.py:57-61) — importa `OLLAMA_BASE_URL`

**Passos:**

1. **Remover IP hardcoded e usar localhost como fallback:**
   ```python
   # embedder.py linha 39 — ANTES
   OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://200.145.2.100:11434")
   
   # embedder.py linha 39 — DEPOIS
   OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL")
   if not OLLAMA_BASE_URL:
       raise RuntimeError(
           "OLLAMA_BASE_URL não configurada. "
           "Defina no .env: OLLAMA_BASE_URL=http://localhost:11434"
       )
   ```

2. **Se o Ollama estiver em servidor remoto, usar HTTPS com proxy reverso:**
   ```bash
   # .env.example
   OLLAMA_BASE_URL=http://localhost:11434  # local (dev)
   # OLLAMA_BASE_URL=https://ollama.internal.unesp.br  # produção (com TLS)
   ```

3. **Adicionar configuração para verificar certificado do Ollama (se HTTPS):**
   ```python
   # embedder.py — adicionar após OLLAMA_BASE_URL
   OLLAMA_VERIFY_SSL = os.getenv("OLLAMA_VERIFY_SSL", "true").lower() not in ("false", "0", "no")
   ```

**Validação:** O código não contém mais o IP `200.145.2.100`.

---

### Ação 7 (reordenada): Padronizar URIs com TLS

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🟠 Alta | 3 arquivos | Senhas em texto plano na rede |

**Arquivos afetados:**
- [`migrate_opensearch_chunks.py`](migrate_opensearch_chunks.py:33) — fallback `bolt://`
- [`clear_neo4j.py`](clear_neo4j.py:17) — fallback `bolt://`
- [`migrate_opensearch_to_neo4j.py`](migrate_opensearch_to_neo4j.py:56) — fallback `http://` para OpenSearch

**Passos:**

1. **Alterar fallback Neo4j para `neo4j+s://`:**
   ```python
   # ANTES (3 arquivos: migrate_opensearch_chunks.py, clear_neo4j.py, + demais)
   NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
   # DEPOIS
   NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j+s://localhost:7687')
   ```

2. **Alterar fallback OpenSearch para `https://`:**
   ```python
   # migrate_opensearch_to_neo4j.py linha 56 — ANTES
   OPENSEARCH_URI = os.getenv('OPENSEARCH_URI', 'http://localhost:9200')
   # DEPOIS
   OPENSEARCH_URI = os.getenv('OPENSEARCH_URI', 'https://localhost:9200')
   ```

3. **Arquivos a modificar (buscar `bolt://`):**
   - `migrate_opensearch_chunks.py:33`
   - `clear_neo4j.py:17`
   - Verificar `check_*.py` — usam `neo4j://` (já negocia TLS), OK

**Validação:** `grep -rn "bolt://" *.py` deve retornar vazio.

---

## 🟡 FASE 3 — MÉDIA: Hardening de Configuração

### Ação 6: Substituir fallbacks de senha vazia por validação explícita

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🟠 Alta | 12+ arquivos | Conexão sem autenticação |

**Arquivos afetados:** Todos os scripts que usam `os.getenv('NEO4J_PASSWORD', '')`.

**Passos:**

1. **Criar função centralizada de validação em `constants.py`:**
   ```python
   # constants.py — adicionar ao final
   import os
   import sys
   
   def require_env(var_name: str) -> str:
       """Exige que uma variável de ambiente esteja definida. Encerra se não estiver."""
       value = os.getenv(var_name)
       if not value:
           print(f"❌ ERRO: Variável de ambiente {var_name} não configurada.")
           print(f"   Defina no arquivo .env ou no ambiente do sistema.")
           sys.exit(1)
       return value
   
   def get_neo4j_password() -> str:
       """Obtém a senha do Neo4j com validação."""
       return require_env("NEO4J_PASSWORD")
   ```

2. **Substituir em TODOS os arquivos:**
   ```python
   # ANTES
   NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', '')
   
   # DEPOIS
   from constants import require_env
   NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')
   ```

3. **Lista completa de arquivos a modificar (busca por `NEO4J_PASSWORD.*''`):**
   - [`legia_graphrag.py`](legia_graphrag.py:25)
   - [`migrate_opensearch_chunks.py`](migrate_opensearch_chunks.py:35)
   - [`migrate_opensearch_to_neo4j.py`](migrate_opensearch_to_neo4j.py:54)
   - [`clear_neo4j.py`](clear_neo4j.py:19)
   - [`check_graph_status.py`](check_graph_status.py:12)
   - [`check_neo4j_data.py`](check_neo4j_data.py:16)
   - [`check_entity_properties.py`](check_entity_properties.py:16)
   - [`check_norma_properties.py`](check_norma_properties.py:12)
   - [`check_relationships.py`](check_relationships.py:16)
   - [`check_schema.py`](check_schema.py:16)
   - [`create_semantic_relationships.py`](create_semantic_relationships.py:27)
   - [`create_semantic_relationships_extended.py`](create_semantic_relationships_extended.py:46)
   - [`create_conceitos.py`](create_conceitos.py:44)

   **Nota:** [`enrich_graph.py`](enrich_graph.py:929-932) já faz validação correta — usar como referência.

**Validação:** Executar qualquer script sem `.env` deve resultar em mensagem de erro clara e `sys.exit(1)`.

---

### Ação 8: Corrigir placeholder de API key nos testes

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🟡 Média | 1 arquivo | Falso-positivo em scanners |

**Arquivo afetado:** [`test_vector_retriever.py`](test_vector_retriever.py:14)

**Passos:**

1. **Substituir o placeholder:**
   ```python
   # Linha 14 — ANTES
   api_key=os.getenv('OPENROUTER_API_KEY', 'sk-1'),
   # Linha 14 — DEPOIS
   api_key=os.getenv('OPENROUTER_API_KEY') or 'MISSING_OPENROUTER_API_KEY',
   ```

**Validação:** `grep -rn "sk-" *.py` não deve retornar nada que se pareça com chave real.

---

## 🟡 FASE 4 — MÉDIA: Qualidade de Código e Sanitização

### Ação 9: Adicionar whitelist de labels em queries Cypher dinâmicas

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🟡 Média | 5+ arquivos | Cypher Injection futuro |

**Arquivos afetados:**
- [`hybrid_retriever.py`](hybrid_retriever.py:177) — `verify_entity_type()`
- [`migrate_opensearch_chunks.py`](migrate_opensearch_chunks.py:153-174) — `create_indexes()`
- [`migrate_opensearch_to_neo4j.py`](migrate_opensearch_to_neo4j.py:271) — `create_indexes()`
- [`enrich_graph.py`](enrich_graph.py:245-256) — `create_vector_indexes()`
- [`create_semantic_relationships_extended.py`](create_semantic_relationships_extended.py:136-142) — queries MERGE
- [`check_schema.py`](check_schema.py:81) — `f'MATCH (n:{label})'`

**Passos:**

1. **Criar constante de whitelist em `constants.py`:**
   ```python
   # constants.py — adicionar
   ALLOWED_NEO4J_LABELS = frozenset({
       "Norma", "Artigo", "Tema", "Orgao", "Chunk", "Conceito",
       "Document", "Keyword", "Documento"
   })
   
   ALLOWED_NEO4J_PROPERTIES = frozenset({
       "id_norma", "numero", "nome", "id", "content", "text",
       "embedding", "split", "norma_id", "chunk_id", "sigla",
       "categoria", "tipo", "data", "orgao", "ementa", "full_text"
   })
   
   def validate_neo4j_label(label: str) -> str:
       """Valida que um label Neo4j está na whitelist."""
       if label not in ALLOWED_NEO4J_LABELS:
           raise ValueError(f"Label Neo4j inválida: {label}")
       return label
   
   def validate_neo4j_property(prop: str) -> str:
       """Valida que uma propriedade Neo4j está na whitelist."""
       if prop not in ALLOWED_NEO4J_PROPERTIES:
           raise ValueError(f"Propriedade Neo4j inválida: {prop}")
       return prop
   ```

2. **Aplicar em [`hybrid_retriever.py`](hybrid_retriever.py:177):**
   ```python
   # ANTES
   query = f"""
   MATCH (n:{node_type})
   WHERE n.{prop_name} = $value
   RETURN n LIMIT 1
   """
   # DEPOIS
   from constants import validate_neo4j_label, validate_neo4j_property
   safe_label = validate_neo4j_label(node_type)
   safe_prop = validate_neo4j_property(prop_name)
   query = f"""
   MATCH (n:{safe_label})
   WHERE n.{safe_prop} = $value
   RETURN n LIMIT 1
   """
   ```

3. **Aplicar nos demais arquivos com o mesmo padrão.**

**Validação:** Testes unitários do `hybrid_retriever` devem passar (já existem em [`test_hybrid_retriever.py`](test_hybrid_retriever.py)).

---

### Ação 10: Remover `opensearch.json` do repositório

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🟡 Média | 1 arquivo | Dump de dados sensível |

**Arquivo afetado:** [`opensearch.json`](opensearch.json)

**Passos:**

1. **Adicionar ao `.gitignore`:**
   ```gitignore
   # Data dumps
   opensearch.json
   *.json.dump
   ```

2. **Se já estiver rastreado, remover do git:**
   ```bash
   git rm --cached opensearch.json
   git commit -m "security: remove opensearch.json data dump"
   ```

3. **Se o arquivo for necessário para testes, movê-lo para fora do repo:**
   ```bash
   mv opensearch.json ~/data/opensearch-leg20-dump.json
   ```

**Validação:** `git ls-files opensearch.json` deve retornar vazio.

---

### Ação 12 (reordenada): Refatorar arquivos monolíticos (>500 linhas)

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🔵 Baixa | 4 arquivos | Dificulta auditoria futura |

**Arquivos a refatorar:**

| Arquivo | Linhas | Sugestão de split |
|---------|--------|-------------------|
| [`migrate_opensearch_to_neo4j.py`](migrate_opensearch_to_neo4j.py) | 1007 | `migrate_opensearch/` pacote: `client.py`, `writer.py`, `pipeline.py`, `cli.py` |
| [`enrich_graph.py`](enrich_graph.py) | 997 | `enrich/` pacote: `constraints.py`, `articles.py`, `themes.py`, `keywords.py`, `embeddings.py`, `norms.py`, `cli.py` |
| [`hybrid_retriever.py`](hybrid_retriever.py) | 557 | `retrieval/` pacote: `entities.py`, `cypher.py`, `chunks.py`, `ranking.py`, `hybrid.py` |
| [`create_semantic_relationships_extended.py`](create_semantic_relationships_extended.py) | 556 | `semantic/` pacote: `discute_sobre.py`, `mentions.py`, `similar.py`, `cli.py` |

**Passos (por arquivo, em ordem de prioridade):**

1. Criar subdiretório (ex: `migrate_opensearch/`)
2. Extrair classes para módulos separados (ex: `OpenSearchClient` -> `client.py`)
3. Manter `__init__.py` com re-exports para compatibilidade
4. Atualizar imports nos callers
5. Rodar testes existentes

**Validação:** Todos os scripts devem continuar funcionando com os mesmos argumentos de CLI.

---

## 🔵 FASE 5 — BAIXA: Segurança Operacional

### Ação 11: Adicionar rate limiting e validação de input

| Campo | Abrangência | Risco |
|-------|-------------|-------|
| **Severidade:** 🔵 Baixa | 2 arquivos | Abuso de API paga e sobrecarga |

**Arquivos afetados:**
- [`legia_graphrag.py`](legia_graphrag.py:307) — `query_neo4j_graphrag()`
- [`legia_graphrag.py`](legia_graphrag.py:355) — `query_hybrid_graphrag()`
- [`teste-gradio.py`](teste-gradio.py:21-48) — funções `search_vector()` e `search_hybrid()`

**Passos:**

1. **Adicionar validação de entrada nas funções de query:**
   ```python
   # legia_graphrag.py — adicionar antes das funções de query
   MAX_QUERY_LENGTH = int(os.getenv("MAX_QUERY_LENGTH", "500"))
   FORBIDDEN_PATTERNS = [
       r'DROP\s+', r'DELETE\s+', r'REMOVE\s+', r'DETACH\s+',
       r'\\x[0-9a-fA-F]{2}', r'\\u[0-9a-fA-F]{4}',
   ]
   
   def sanitize_query(query: str) -> str:
       """Valida e sanitiza a consulta do usuário."""
       if not query or not query.strip():
           raise ValueError("Consulta vazia")
       
       if len(query) > MAX_QUERY_LENGTH:
           raise ValueError(f"Consulta excede {MAX_QUERY_LENGTH} caracteres")
       
       import re
       for pattern in FORBIDDEN_PATTERNS:
           if re.search(pattern, query, re.IGNORECASE):
               raise ValueError("Consulta contém padrões não permitidos")
       
       # Remove caracteres de controle
       import unicodedata
       sanitized = ''.join(
           ch for ch in query 
           if unicodedata.category(ch)[0] != 'C' or ch in ('\n', '\t', '\r')
       )
       return sanitized.strip()
   ```

2. **Aplicar sanitização no início de `query_neo4j_graphrag()` e `query_hybrid_graphrag()`:**
   ```python
   def query_neo4j_graphrag(pergunta: str, top_k: int = 5):
       pergunta = sanitize_query(pergunta)  # <-- adicionar
       # ... resto da função
   ```

3. **Adicionar rate limiting simples (in-memory):**
   ```python
   # rate_limiter.py — novo arquivo
   import time
   from collections import defaultdict
   
   class SimpleRateLimiter:
       def __init__(self, max_requests: int = 10, window_seconds: int = 60):
           self.max_requests = max_requests
           self.window = window_seconds
           self._requests: dict[str, list[float]] = defaultdict(list)
       
       def is_allowed(self, client_id: str) -> bool:
           now = time.time()
           window_start = now - self.window
           self._requests[client_id] = [
               t for t in self._requests[client_id] if t > window_start
           ]
           if len(self._requests[client_id]) >= self.max_requests:
               return False
           self._requests[client_id].append(now)
           return True
   
   # Instância global
   query_limiter = SimpleRateLimiter(
       max_requests=int(os.getenv("RATE_LIMIT_MAX", "10")),
       window_seconds=int(os.getenv("RATE_LIMIT_WINDOW", "60"))
   )
   ```

4. **Integrar no Gradio (teste-gradio.py):**
   ```python
   from legia_graphrag import sanitize_query  # ou de rate_limiter
   
   def search_vector(query: str, top_k: int = 5):
       try:
           query = sanitize_query(query)
       except ValueError as e:
           return f"⚠️ Consulta inválida: {e}"
       # ... resto da função
   ```

**Validação:** Enviar query com mais de 500 caracteres deve ser rejeitada. Enviar query contendo `DROP` deve ser rejeitada.

---

## 📋 Checklist de Execução

### Fase 1 — Crítico (executar IMEDIATAMENTE)
- [ ] **A1:** Verificar tracking do `.env` → remover do git → rotacionar 3 secrets → criar `.env.example`
- [ ] **A2:** `share=False` + `auth` no Gradio → adicionar `GRADIO_USER`/`GRADIO_PASSWORD` ao `.env.example`
- [ ] **A3:** Remover `setup_openrouter_env()` → refatorar `test_vector_retriever.py` → verificar `os.environ` limpo

### Fase 2 — Transporte
- [ ] **A4:** `OPENSEARCH_VERIFY_CERTS` → `verify_certs` condicional → remover `ssl_show_warn=False`
- [ ] **A5:** Remover IP `200.145.2.100` → exigir `OLLAMA_BASE_URL` sem default → documentar HTTPS
- [ ] **A7:** `bolt://` → `neo4j+s://` (3 arquivos) → `http://9200` → `https://9200`

### Fase 3 — Hardening
- [ ] **A6:** Criar `require_env()` em `constants.py` → substituir em 13 arquivos
- [ ] **A8:** Placeholder `'sk-1'` → `'MISSING_OPENROUTER_API_KEY'`

### Fase 4 — Qualidade
- [ ] **A9:** Criar `ALLOWED_NEO4J_LABELS`/`PROPERTIES` → aplicar whitelist em 5+ arquivos
- [ ] **A10:** Adicionar `opensearch.json` ao `.gitignore` → `git rm --cached`
- [ ] **A12:** Refatorar 4 monolitos em pacotes (ordem: `hybrid_retriever.py` → `create_semantic_relationships_extended.py` → `enrich_graph.py` → `migrate_opensearch_to_neo4j.py`)

### Fase 5 — Operacional
- [ ] **A11:** Criar `sanitize_query()` + `SimpleRateLimiter` → integrar no Gradio e nas funções de query

---

## ⚠️ Notas Importantes

1. **Rotação de secrets (A1) é o primeiro passo e NÃO pode ser pulado.** Se o `.env` já foi commitado, as credenciais atuais estão comprometidas independentemente das demais correções.

2. **A3 depende de A1** — a refatoração do `setup_openrouter_env()` precisa da nova chave após rotação.

3. **A6 afeta 13 arquivos** — usar busca e substituição com validação por script:
   ```bash
   grep -rn "NEO4J_PASSWORD.*''" *.py | wc -l  # deve retornar 13
   ```

4. **A12 (refatoração) é a ação mais trabalhosa** — pode ser feita incrementalmente, um monolito por vez, sem quebrar compatibilidade.

5. **Após cada fase, executar os testes existentes:**
   ```bash
   python test_hybrid_retriever.py
   python test_vector_retriever.py
   ```
