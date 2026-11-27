"""Preparacao local do harness de emissao, inclusive em runner limpo."""

import pytest

from tests.normative_emissao_fixtures import base_de_prova


@pytest.fixture(autouse=True)
def base_dos_testes_de_emissao(request):
    if request.node.path.name.startswith("test_normative_cluster_emissao"):
        with base_de_prova():
            yield
    else:
        yield
