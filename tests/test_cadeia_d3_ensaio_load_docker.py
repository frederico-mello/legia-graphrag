"""Ensaio sintético A/B/C de restauração de L0 (P2) com Neo4j Enterprise nativo: tarefa `[R]`.

Não roda em `tests.yml` nem em execução local comum: sem `LEGIA_ENSAIO_ACEITE=evaluation`,
declarado por quem aceitou pessoalmente a licença de avaliação das imagens 2026.04.0 e 2026.10.1
para esta execução, o módulo é pulado **antes** de qualquer chamada ao Docker. Com o aceite,
ainda exige Docker e as duas imagens já presentes (nada é baixado). Banco sintético, contêineres
sem rede, nenhuma conexão a servidor do host. Comando e escopo: `docs/ops/cadeia-d3-runbook.md`.
"""

import os

import pytest

from tests import cadeia_d3_ensaio_load as ensaio


def _motivo():
    if os.getenv("LEGIA_ENSAIO_ACEITE") != ensaio.ACEITE:
        return "aceite explícito da licença evaluation ausente (LEGIA_ENSAIO_ACEITE)"
    # Só o daemon local, pelo mesmo adaptador do ensaio: contexto ou host remoto do operador é ignorado.
    return ensaio.motivo_sem_runtime()


_MOTIVO = _motivo()
pytestmark = pytest.mark.skipif(_MOTIVO is not None, reason=f"[R] ensaio A/B/C não executado: {_MOTIVO}")


@pytest.fixture(autouse=True)
def _sem_sobras():
    assert ensaio.remanescentes_do_ensaio() == []
    yield
    assert ensaio.remanescentes_do_ensaio() == []


def test_matriz_abc_restaura_dump_e_backup_full_no_runtime_somente_leitura():
    resultado = ensaio.executar_matriz(os.getenv("AO_SESSION_ID") or None)
    assert resultado["falhas"] == {}
    hashes, entradas = resultado["hashes"], resultado["entradas"]
    assert hashes["dump"] != hashes["backup"]  # artefatos distintos: dump e backup full
    assert entradas == {"A": hashes["dump"], "B": hashes["backup"], "C": hashes["backup"]}
