## Context

`scripts/ingest_news.py:168` executa `open(args.input, ...)` diretamente sobre input do CLI sem validacao de path. A regra SonarCloud `pythonsecurity:S8707` sinaliza isso como vulnerabilidade porque em agentic workflows um LLM, potencialmente manipulado via prompt injection, pode passar paths com `../` para escapar do diretorio de trabalho.

O projeto ja possui `src/utils/sanitize.py`, modulo de seguranca que mitiga Cypher injection e prompt injection. A nova funcao de validacao de paths se encaixa naturalmente ali.

## Goals / Non-Goals

**Goals:**
- Impedir que `args.input` acesse arquivos fora do diretorio de trabalho (`os.getcwd()`)
- Fornecer funcao reutilizavel `resolve_safe_path()` para outros scripts no futuro
- Corrigir a vulnerabilidade reportada no SonarCloud (issue `AZ7XHwttRFrM8DGBb_Uy`)

**Non-Goals:**
- Auditar ou corrigir outros scripts alem de `ingest_news.py`
- Restringir a um diretorio de dados especifico (ex: `data/`); manter `cwd` como base
- Implementar whitelist de extensoes de arquivo

## Decisions

### 1. Diretorio base: `os.getcwd()`

**Escolha:** Usar o diretorio corrente de invocacao como base.

**Alternativa considerada:** Raiz do projeto (`PROJECT_ROOT`). Descartada porque scripts sao rodados a partir de diferentes locais e forcaria mudancas nos fluxos de trabalho existentes. `cwd` e a recomendacao da propria regra S8707 para CLIs "loosely coupled".

### 2. Local da funcao: `src/utils/sanitize.py`

**Escolha:** Adicionar `resolve_safe_path()` no modulo de sanitizacao existente.

**Alternativa considerada:** Criar `src/utils/paths.py` novo. Descartada por simplicidade: e uma funcao unica e o modulo `sanitize.py` ja tem a responsabilidade tematica de seguranca.

### 3. Comportamento em caso de violacao

**Escolha:** Levantar `ValueError` (consistente com `sanitize_query()` ja existente no mesmo modulo).

### 4. Algoritmo de validacao

Segue estritamente a ordem prescrita pela regra S8707:

```
1. transform   → os.path.join(base_dir + os.sep, filename)
2. normalize   → os.path.realpath(path)
3. sanitize    → canonical_path.startswith(base_dir_plus_sep)
4. use         → open(canonical_path)
```

Inclui trailing separator (`os.sep`) no `base_dir` para evitar **partial path traversal** (`/data/resources-secret` passaria em `startswith("/data/resources")` sem o separator).

Tratamento especial: se o path canonico for exatamente igual ao `base_dir` (sem o separator final), tambem e considerado valido (caso de `--input .`).

## Risks / Trade-offs

- **Symlinks fora do cwd:** `os.path.realpath` resolve symlinks. Um symlink dentro do cwd apontando para fora seria bloqueado. Comportamento desejado para seguranca.
- **Path absoluto como input:** `os.path.join(base, "/abs/path")` descarta `base` e retorna `/abs/path`. O check `startswith` captura isso corretamente.
- **Nao ha breaking changes:** Script continua aceitando paths relativos dentro do cwd como antes.
- **Performance:** `os.path.realpath` faz stat syscall, mas e chamado uma unica vez por execucao; o custo e negligenciavel.
