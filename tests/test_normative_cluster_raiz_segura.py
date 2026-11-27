"""Fronteira privada de caminho antes de reservar saída."""

import os
import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from src.normative_cluster.diretorio import CaminhoNaoConfinado, DiretorioExecucao, SUBDIR_ESTUDO


@pytest.mark.parametrize("local", ["raiz", "subdir"])
@pytest.mark.parametrize("modo", [0o755, 0o777, 0o1700, 0o2700, 0o4700])
def test_modo_inseguro_sem_reserva(tmp_path, local, modo):
    raiz = tmp_path / "raiz"
    subdir = raiz / SUBDIR_ESTUDO
    raiz.mkdir(mode=0o700)
    subdir.mkdir(mode=0o700)
    alvo = raiz if local == "raiz" else subdir
    alvo.chmod(modo)
    with pytest.raises(CaminhoNaoConfinado):
        DiretorioExecucao(raiz, "id").__enter__()
    assert stat.S_IMODE(alvo.stat().st_mode) == modo
    assert list(subdir.iterdir()) == []


@pytest.mark.parametrize("local", ["raiz", "subdir"])
def test_uid_inseguro_sem_reserva(tmp_path, local):
    raiz = tmp_path / "raiz"
    raiz.mkdir(mode=0o700)
    subdir = raiz / SUBDIR_ESTUDO
    subdir.mkdir(mode=0o700)
    alvo = raiz if local == "raiz" else subdir
    original = os.lstat

    def lstat(path, *args, **kwargs):
        info = original(path, *args, **kwargs)
        if Path(path) == alvo:
            valores = list(info)
            valores[4] = os.geteuid() + 1
            return os.stat_result(valores)
        return info

    with patch("src.normative_cluster.diretorio.os.lstat", side_effect=lstat):
        with pytest.raises(CaminhoNaoConfinado):
            DiretorioExecucao(raiz, "id").__enter__()
    assert list(subdir.iterdir()) == []


@pytest.mark.parametrize("local", ["ancestral", "raiz", "subdir", "destino"])
def test_symlink_sem_reserva(tmp_path, local):
    externo = tmp_path / "externo"
    externo.mkdir(mode=0o700)
    sentinela = externo / "sentinela"
    sentinela.write_text("intacto")
    raiz = tmp_path / "raiz"
    if local == "ancestral":
        (tmp_path / "link").symlink_to(externo, target_is_directory=True)
        raiz = tmp_path / "link" / "raiz"
    elif local == "raiz":
        raiz.symlink_to(externo, target_is_directory=True)
    else:
        raiz.mkdir(mode=0o700)
        subdir = raiz / SUBDIR_ESTUDO
        if local == "subdir":
            subdir.symlink_to(externo, target_is_directory=True)
        else:
            subdir.mkdir(mode=0o700)
            (subdir / "id").symlink_to(externo, target_is_directory=True)
    with pytest.raises(CaminhoNaoConfinado):
        DiretorioExecucao(raiz, "id").__enter__()
    assert sentinela.read_text() == "intacto"
    assert sorted(p.name for p in externo.iterdir()) == ["sentinela"]


def test_nao_diretorio_e_travessia(tmp_path):
    arquivo = tmp_path / "arquivo"
    arquivo.write_text("intacto")
    for raiz in (arquivo / "raiz", tmp_path / "x" / ".." / "raiz"):
        with pytest.raises(CaminhoNaoConfinado):
            DiretorioExecucao(raiz, "id")
    assert arquivo.read_text() == "intacto"


def test_diretorios_existentes_privados_e_umask(tmp_path):
    raiz = tmp_path / "raiz"
    raiz.mkdir(mode=0o700)
    (raiz / SUBDIR_ESTUDO).mkdir(mode=0o700)
    anterior = os.umask(0o077)
    try:
        with DiretorioExecucao(raiz, "id") as diretorio:
            diretorio.escrever("x.txt", b"ok")
            destino = diretorio.concluir({"estado": "concluido"})
    finally:
        os.umask(anterior)
    assert stat.S_IMODE(destino.stat().st_mode) == 0o700
    assert stat.S_IMODE((destino / "x.txt").stat().st_mode) == 0o600
