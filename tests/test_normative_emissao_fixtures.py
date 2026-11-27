"""Regressoes do harness, sem criar snapshot nem tocar producao."""

from pathlib import Path

import pytest

from tests.normative_emissao_fixtures import (
    base_de_prova,
    snapshot_externo,
    temporario_de_prova,
)


def test_base_ausente_e_temporario_sao_criados_e_limpos(tmp_path):
    base = tmp_path / "base-ausente"
    assert not base.exists()
    with temporario_de_prova(base) as privado:
        assert privado.is_relative_to(base) and privado != base
        (privado / "fixture").write_bytes(b"somente teste")
    assert not privado.exists()
    assert not base.exists()


def test_base_preexistente_e_conteudo_alheio_sao_preservados(tmp_path):
    base = tmp_path / "compartilhada"
    base.mkdir()
    sentinela = base / "sentinela"
    sentinela.write_bytes(b"preservar")
    with temporario_de_prova(base) as privado:
        assert privado.is_dir()
    assert not privado.exists()
    assert sentinela.read_bytes() == b"preservar"


def test_limpeza_nao_remove_conteudo_adicionado_na_base(tmp_path):
    base = tmp_path / "nova"
    with base_de_prova(base):
        sentinela = base / "sentinela"
        sentinela.write_bytes(b"preservar")
    assert sentinela.read_bytes() == b"preservar"


def test_temporario_padrao_respeita_raiz_de_prova():
    with temporario_de_prova() as privado:
        assert privado.is_relative_to(Path("/tmp/opencode"))
        assert privado != Path("/tmp/opencode")
    assert not privado.exists()


def test_snapshot_ausente_tem_skip_explicito(monkeypatch):
    monkeypatch.delenv("NORMATIVE_SNAPSHOT", raising=False)
    with pytest.raises(pytest.skip.Exception, match="insumo externo ausente"):
        snapshot_externo()


def test_snapshot_configurado_nao_e_fabricado_nem_skipado(tmp_path, monkeypatch):
    ausente = tmp_path / "snapshot-nao-criado"
    monkeypatch.setenv("NORMATIVE_SNAPSHOT", str(ausente))
    assert snapshot_externo() == ausente
    assert not ausente.exists()
    with pytest.raises(FileNotFoundError):
        snapshot_externo().read_bytes()
