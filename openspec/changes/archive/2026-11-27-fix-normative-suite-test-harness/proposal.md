# Proposal

## Why

A suíte integral do branch integrado falha em 29 casos: 18 fixtures usam diretórios incompatíveis com a guarda de materialização e 11 testes exigem snapshot externo não configurado. O runner CI também não garante `/tmp/opencode` existente, impedindo validar a consolidação sem corrigir o harness.

## What Changes

- Criar infraestrutura de teste que assegure `/tmp/opencode`, isole temporários de emissão sob essa base e limpe somente o que criou.
- Ajustar os mocks/fixtures de emissão, preservando casos negativos e asserções de segurança/limpeza existentes.
- Marcar somente os testes com insumo `NORMATIVE_SNAPSHOT` como skip explícito quando a variável não existir; valor configurado inválido continua falhando.
- Rodar regressões específicas, suíte completa com motivos dos skips e comparar os quatro hashes congelados.
- Registrar resultados na consolidação; nenhuma publicação autorizada.

## Capabilities

### New Capabilities

Nenhuma: correção exclusiva de infraestrutura de testes.

### Modified Capabilities

Nenhuma: inventário consultado por `openspec list --specs`. Não há alteração de comportamento de produção ou requisito; `skip_specs: true` dispensa deltas.

## Impact

Somente testes e artefatos OpenSpec no mesmo branch/worktree. Não alterar `src/normative_cluster/emissao.py`, demais produção, hashes/bytes congelados, CI, requirements, `.planning/`, Project 35 ou issues. Nenhum pacote instalado, snapshot fabricado ou servidor provisionado. Esta correção é parte da macro-entrega de consolidação, sem novo worktree ou retomada da Frente B.
