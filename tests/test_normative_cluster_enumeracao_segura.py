import json
import os
import socket

import pytest

from src.normative_cluster.diretorio import CaminhoNaoConfinado, DiretorioExecucao


@pytest.fixture
def diretorio(tmp_path):
    raiz = tmp_path / "raiz"
    diretorio = DiretorioExecucao(raiz, "exec")
    diretorio.__enter__()
    return diretorio


def test_nomes_regulares_ordenados_e_varredura(diretorio):
    diretorio.escrever("z.txt", b"normal")
    diretorio.escrever("a.txt", b"normal")
    assert diretorio.nomes() == ["a.txt", "z.txt"]
    assert diretorio.varrer_credenciais() == {}


@pytest.mark.parametrize("tipo", ["invalido", "interno", "externo", "pendente", "fifo", "socket", "diretorio"])
def test_entrada_invalida_recusada(diretorio, tmp_path, tipo, monkeypatch):
    pasta = diretorio.temporario
    entrada = pasta / ("Invalido" if tipo == "invalido" else "entrada")
    sock = None
    if tipo == "invalido":
        entrada.write_bytes(b"teste")
    elif tipo in ("interno", "externo", "pendente"):
        alvo = (pasta if tipo == "interno" else tmp_path) / "alvo"
        if tipo != "pendente":
            alvo.write_bytes(b"sentinela externa")
        entrada.symlink_to(alvo)
    elif tipo == "fifo":
        os.mkfifo(entrada)
    elif tipo == "socket":
        sock = socket.socket(socket.AF_UNIX)
        monkeypatch.chdir(pasta)
        sock.bind(entrada.name)
    else:
        entrada.mkdir()
    try:
        for operacao in (diretorio.nomes, diretorio.relatorio_varredura, diretorio.varrer_credenciais):
            with pytest.raises(CaminhoNaoConfinado):
                operacao()
    finally:
        if sock is not None:
            sock.close()


@pytest.mark.parametrize("componente", ["temporario", "ancestral"])
def test_substituicao_por_link_externo_completo_recusada(diretorio, tmp_path, componente, monkeypatch):
    temporario = diretorio.temporario
    externo = tmp_path / "externo"
    externo.mkdir(mode=0o700)
    if componente == "temporario":
        alvo = externo
        caminho = temporario
    else:
        caminho = diretorio.raiz
        alvo = externo
        (alvo / temporario.parent.name / temporario.name).mkdir(parents=True, mode=0o700)
        alvo = externo
    pasta_externa = alvo if componente == "temporario" else alvo / temporario.parent.name / temporario.name
    (pasta_externa / "sentinela.txt").write_bytes(b"externo")
    caminho.rename(caminho.with_name(caminho.name + "-original"))
    caminho.symlink_to(alvo, target_is_directory=True)
    def nao_listar(_):
        pytest.fail("diretorio externo listado")
    monkeypatch.setattr(type(temporario), "iterdir", nao_listar)
    for operacao in (diretorio.nomes, diretorio.relatorio_varredura, diretorio.varrer_credenciais):
        with pytest.raises(CaminhoNaoConfinado):
            operacao()


def test_varredura_preserva_escopos_e_nao_expoe_valores(tmp_path, capsys):
    segredo = "sintetico-exato-938472"
    diretorio = DiretorioExecucao(tmp_path / "raiz", "exec", arquivos_corpus=("corpus.jsonl",), segredos_exatos=(segredo,))
    diretorio.__enter__()
    diretorio.escrever("manifest.json", b'{"ok": true}')
    diretorio.escrever("sistema.txt", f"password: ficticio123 {segredo}".encode())
    diretorio.escrever("corpus.jsonl", (json.dumps({"texto": "password: ficticio123"}) + "\n").encode())
    relatorio = diretorio.relatorio_varredura()
    assert relatorio["arquivos"]["manifest.json"]["escopo"] == "sistema"
    assert relatorio["arquivos"]["sistema.txt"]["achados"] == ["atribuicao_de_credencial", "valor_exato_do_segredo_configurado"]
    corpus = relatorio["arquivos"]["corpus.jsonl"]
    assert corpus["escopo"] == "corpus"
    assert corpus["abortos"] == {}
    assert corpus["contagens_por_campo"]["texto"]["atribuicao_de_credencial"] == 1
    assert diretorio.varrer_credenciais() == {"sistema.txt": ["atribuicao_de_credencial", "valor_exato_do_segredo_configurado"]}
    assert segredo not in repr(relatorio)
    assert "ficticio123" not in repr(relatorio)
    assert capsys.readouterr() == ("", "")


def test_substituicao_entre_listagem_e_leitura_recusada(diretorio, tmp_path, monkeypatch):
    diretorio.escrever("entrada.txt", b"interna")
    externo = tmp_path / "externo.txt"
    externo.write_bytes(b"sentinela externa")
    original = diretorio.nomes

    def substituir():
        nomes = original()
        entrada = diretorio.temporario / "entrada.txt"
        entrada.unlink()
        entrada.symlink_to(externo)
        return nomes

    monkeypatch.setattr(diretorio, "nomes", substituir)
    with pytest.raises(CaminhoNaoConfinado):
        diretorio.relatorio_varredura()
    assert externo.read_bytes() == b"sentinela externa"
