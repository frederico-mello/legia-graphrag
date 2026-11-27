"""Recursos exclusivos de teste; nao alteram a guarda de emissao."""

from contextlib import contextmanager
import errno
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@contextmanager
def base_de_prova(base=Path("/tmp/opencode")):
    """Cria a base se necessario; nunca apaga conteudo compartilhado."""
    preexistente = base.exists()
    base.mkdir(parents=True, exist_ok=True)
    try:
        yield base
    finally:
        if not preexistente:
            try:
                base.rmdir()
            except OSError as erro:
                if erro.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                    raise


@contextmanager
def temporario_de_prova(base=Path("/tmp/opencode")):
    with base_de_prova(base) as raiz:
        with TemporaryDirectory(prefix="pytest-emissao-", dir=raiz) as nome:
            yield Path(nome)


@pytest.fixture
def tmp_path():
    """Override local apenas nos modulos que importam esta fixture."""
    with temporario_de_prova() as caminho:
        yield caminho


def snapshot_externo():
    if "NORMATIVE_SNAPSHOT" not in os.environ:
        pytest.skip("insumo externo ausente: NORMATIVE_SNAPSHOT nao configurado")
    return Path(os.environ["NORMATIVE_SNAPSHOT"])
