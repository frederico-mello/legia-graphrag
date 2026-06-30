## Why

`scripts/ingest_news.py` aceita `--input <path>` vindo de CLI sem validacao, abrindo o arquivo diretamente. Num cenario de agentic workflow (LLM orquestrando tools), prompt injection pode levar o script a ler arquivos arbitrarios do filesystem (`/etc/passwd`, `~/.ssh/id_rsa`, etc). O SonarCloud reporta isso como vulnerabilidade **pythonsecurity:S8707** (MAJOR / SECURITY HIGH).

## What Changes

- Adicionar funcao `resolve_safe_path()` em `src/utils/sanitize.py` para canonicalizar e confinar paths de arquivo ao diretorio de trabalho (`os.getcwd()`)
- Substituir `open(args.input, ...)` em `scripts/ingest_news.py:168` por `open(resolve_safe_path(args.input), ...)`
- Rejeitar paths que escapem do diretorio base com `ValueError`

## Capabilities

### New Capabilities

- `safe-path-resolution`: Validacao de paths de entrada via CLI contra path traversal, confinando acesso de arquivos ao diretorio de trabalho do processo.

### Modified Capabilities

<!-- Nenhuma. Nao ha specs existentes para modificar. -->

## Impact

- `src/utils/__init__.py`: exportar `resolve_safe_path`
- `src/utils/sanitize.py`: nova funcao `resolve_safe_path()`
- `scripts/ingest_news.py`: linha 168, trocar `open(args.input, ...)` por `open(resolve_safe_path(args.input), ...)`
