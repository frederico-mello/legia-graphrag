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


class RecusaLimpezaD3(RecusaD3):
    """A tentativa terminou, mas não foi possível confirmar que a instância e o volume foram destruídos.

    É mais grave que a recusa que a antecedeu: pode haver contêiner ou volume de trabalho, com o
    conteúdo de L0 restaurado, ainda no host. `recursos` traz os nomes próprios da tentativa, para a
    remoção manual; `original` preserva a recusa que encerrou a tentativa, quando houve uma.
    """

    def __init__(self, criterio: str, *, recursos: tuple[str, ...], original: RecusaD3 | None = None):
        super().__init__("limpeza", criterio)
        self.recursos = tuple(r for r in recursos if _CODIGO.fullmatch(r))
        self.original = original if isinstance(original, RecusaD3) else None
        mensagem = f"cadeia D3 recusada: {self.elo}/{self.criterio} [recursos a remover: {', '.join(self.recursos)}]"
        if self.original is not None:
            mensagem += f" [recusa original: {self.original.elo}/{self.original.criterio}]"
        self.args = (mensagem,)
