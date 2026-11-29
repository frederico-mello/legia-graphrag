"""Recusa da cadeia D3 (design.md, decisão 7): falha fechada, com diagnóstico sem valores."""

from __future__ import annotations

import re

_CODIGO = re.compile(r"[A-Za-z0-9_.-]{1,80}")


class RecusaD3(Exception):
    """Identifica o elo e o critério. A mensagem nunca carrega conteúdo da entrada nem caminhos."""

    def __init__(self, elo: str, criterio: str, *, arquivos: tuple[str, ...] = ()):
        # Só códigos passam: um valor de entrada usado por engano como critério não chega à mensagem.
        self.elo = elo if _CODIGO.fullmatch(str(elo)) else "elo_invalido"
        self.criterio = criterio if _CODIGO.fullmatch(str(criterio)) else "criterio_invalido"
        self.arquivos = tuple(a for a in arquivos if _CODIGO.fullmatch(a))
        super().__init__(f"cadeia D3 recusada: {self.elo}/{self.criterio}")
