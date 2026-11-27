# Design

## Context

Ver `proposal.md`. O resultado anterior e a lista das 29 falhas estão no `execution.md` da consolidação. A guarda exige raiz de prova estritamente sob `/tmp/opencode`; testes sintéticos substituem temporários por `tmp_path` externo. Além disso, testes com snapshot acessam variável externa sem skip.

## Goals / Non-Goals

**Goals:** manter todas as asserções, inclusive recusa de raízes inválidas, limpeza e erros primários; tornar fixtures independentes da existência prévia da base no CI.

**Non-Goals:** mudar produção/guarda, fabricar snapshot, desativar testes sintéticos, mudar configuração de CI ou ignorar novas falhas.

## Decisions

- Centralizar base de prova e temporário privado em fixtures de teste. Assegurar `/tmp/opencode` com `mkdir(parents=True, exist_ok=True)` antes dos testes de emissão e usar temporários exclusivos nessa base nos módulos que substituem `TemporaryDirectory`. Limpar diretórios próprios; nunca remover conteúdo preexistente da base. Não mudar globalmente o `tmp_path` de toda a suíte.
- Condicionar apenas os 11 casos dependentes de snapshot com skip por variável ausente. Snapshot informado continua sujeito às verificações reais; caminho ausente, bytes inválidos ou contrato divergente não viram skip. Preferível a gerar fixture fictícia ou retirar cobertura.
- Manter a guarda e todos os hashes inalterados. Rodar os dois casos OSError/ValueError reproduzidos e suíte completa, incluindo `-rs` para motivos dos skips; parar diante de falhas novas fora de insumo externo.
- Registrar separadamente skips históricos de contrato/ambiente que a suíte já possui, sem removê-los para ajustar artificialmente contagens. Meta 0 falhas, sem novos skips sintéticos.

## Risks / Trade-offs

- [Limpeza apagar trabalho alheio] → `TemporaryDirectory` exclusivo; base compartilhada nunca apagada recursivamente.
- [Mock desviar raiz outra vez] → fixture local fornece caminho permitido e mantém as asserções de efeitos/limpeza.
- [Skip mascarar bug] → somente variável ausente pode dispensar snapshot; demais testes ficam ativos.
- [CI sem `/tmp/opencode`] → fixture de preparação cria a base antes de qualquer API de emissão; verificar criação/limpeza com base isolada ausente, sem remover a base compartilhada real.

## Migration Plan

Aplicar somente alterações de testes neste branch, executar verificações e commitar localmente. Nenhum push/PR/merge remoto ou arquivamento nesta sessão. Reversão, se necessária: reverter apenas o commit de harness, não os merges ou congelados anteriores.
