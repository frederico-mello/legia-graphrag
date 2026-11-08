"""CLI do fluxo normativo. Subcomandos disponíveis neste lote: `versoes`."""

from __future__ import annotations

import sys
from typing import Sequence

from src.normative_cluster import versoes


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print("uso: python -m src.normative_cluster versoes [--json]", file=sys.stderr)
        return 1 if not args else 0
    if args[0] == "versoes":
        return versoes.main(args[1:])
    print(f"ERRO: subcomando desconhecido: {args[0]!r}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
