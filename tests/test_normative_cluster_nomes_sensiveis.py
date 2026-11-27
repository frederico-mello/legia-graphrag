"""Recusa de nomes configurados; cadeia entregue por exit, nao locals/memoria."""

import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

import pytest

from src.normative_cluster.diretorio import (
    CaminhoNaoConfinado, DiretorioExecucao, SegredoNaSaida,
)
from src.normative_cluster.segredos import contem_valor_exato


SENTINELA = "sentinela-variavel-842731"


def abrir(tmp_path, segredo=SENTINELA):
    d = DiretorioExecucao(tmp_path / "raiz", "exec", segredos_exatos=(segredo,))
    d.__enter__()
    return d


def cadeia(erro):
    vistos = set()
    pendentes = [erro]
    while pendentes:
        atual = pendentes.pop()
        if id(atual) in vistos:
            continue
        vistos.add(id(atual))
        yield atual
        pendentes.extend(e for e in (atual.__context__, atual.__cause__) if e is not None)


def recusa(d, operacao, nome):
    with pytest.raises(SegredoNaSaida) as captura:
        operacao()
    erro = captura.value
    assert nome not in str(erro)
    assert str(d.temporario) not in str(erro)
    assert erro.__dict__ == {}
    assert not d.publicado
    assert list(d.destino.iterdir()) == []
    return erro


@pytest.mark.parametrize("nome", [SENTINELA, "prefixo-" + SENTINELA + ".txt"])
@pytest.mark.parametrize("metodo", ["nomes", "relatorio_varredura", "concluir"])
def test_recusa_antes_de_retornar_relatorio(tmp_path, nome, metodo):
    d = abrir(tmp_path)
    d.escrever("a.txt", b"normal")
    d.escrever(nome, b"password: ficticio123")
    operacao = getattr(d, metodo)
    erro = recusa(d, (lambda: operacao({})) if metodo == "concluir" else operacao, nome)
    assert SENTINELA not in repr(list(cadeia(erro)))
    assert (d.temporario / "manifest.json").exists() == (metodo == "concluir")


def test_manifesto_pode_existir_antes_recusa_concluir(tmp_path):
    d = abrir(tmp_path, "manifest.json")
    d.escrever("a.txt", b"normal")
    recusa(d, lambda: d.concluir({"estado": "concluido"}), "manifest.json")
    assert (d.temporario / "manifest.json").exists()
    antes = (d.temporario / "manifest.json").read_bytes()
    recusa(d, lambda: d.__exit__(None, None, None), "manifest.json")
    assert (d.temporario / "manifest.json").read_bytes() == antes


@pytest.mark.parametrize("modo", ["normal", "capturado", "propagado", "externo"])
@pytest.mark.parametrize("segredo_no_erro", [False, True])
@pytest.mark.parametrize("arestas", ["nenhuma", "contexto", "causa", "suprimido"])
def test_exit_corta_cadeia_sem_mutar_original(tmp_path, modo, segredo_no_erro, arestas):
    d = DiretorioExecucao(tmp_path / "raiz", "exec", segredos_exatos=(SENTINELA,))
    original = RuntimeError(SENTINELA if segredo_no_erro else "falha inocente")
    contexto = ValueError(SENTINELA + "-contexto")
    causa = LookupError(SENTINELA + "-causa")
    if arestas in ("contexto", "suprimido"):
        original.__context__ = contexto
    if arestas == "causa":
        original.__cause__ = causa
    original.__suppress_context__ = arestas == "suprimido"
    estado = (id(original), str(original), original.__context__, original.__cause__, original.__suppress_context__)

    def corpo():
        d.escrever(SENTINELA, b"normal")
        if modo == "propagado":
            raise original
        if modo == "capturado":
            try:
                raise original
            except RuntimeError:
                pass

    with pytest.raises(SegredoNaSaida) as captura:
        if modo == "externo":
            try:
                raise original
            except RuntimeError:
                with d:
                    corpo()
        else:
            with d:
                corpo()
    erro = captura.value
    assert list(cadeia(erro)) == [erro]
    # Traceback padrao nao inclui locals; a sentinela e variavel, nao literal na linha executada.
    assert SENTINELA not in "".join(traceback.format_exception(erro))
    assert estado == (id(original), str(original), original.__context__, original.__cause__, original.__suppress_context__)
    assert not d.publicado and list(d.destino.iterdir()) == []
    assert not (d.temporario / "manifest.json").exists()


def test_recusa_capturada_no_corpo_e_reencontrada_no_exit(tmp_path):
    d = DiretorioExecucao(tmp_path / "raiz", "exec", segredos_exatos=(SENTINELA,))
    with pytest.raises(SegredoNaSaida) as captura:
        with d:
            d.escrever(SENTINELA, b"normal")
            with pytest.raises(SegredoNaSaida):
                d.relatorio_varredura()
    assert list(cadeia(captura.value)) == [captura.value]
    assert not d.publicado and list(d.destino.iterdir()) == []
    assert not (d.temporario / "manifest.json").exists()


@pytest.mark.parametrize("tipo", ["invalido", "fifo"])
def test_precedencia_na_mesma_entrada(tmp_path, tipo):
    d = abrir(tmp_path)
    nome = SENTINELA + ("..txt" if tipo == "invalido" else "")
    if tipo == "fifo":
        os.mkfifo(d.temporario / nome)
    else:
        (d.temporario / nome).write_bytes(b"normal")
    with pytest.raises(CaminhoNaoConfinado):
        d.nomes()


@pytest.mark.parametrize("tipo", [OSError, TypeError, SegredoNaSaida])
def test_exit_nao_transforma_falhas_independentes(tmp_path, monkeypatch, tipo):
    d = abrir(tmp_path)
    erro = tipo("falha independente")
    def falhar():
        raise erro
    monkeypatch.setattr(d, "nomes", falhar)
    with pytest.raises(tipo) as captura:
        d.__exit__(None, None, None)
    assert captura.value is erro


@pytest.mark.parametrize("segredo", ["", "inexistente-452", None])
def test_inocente_preserva_formato_ordenacao_publicacao(tmp_path, segredo):
    d = DiretorioExecucao(tmp_path / "raiz", "exec", segredos_exatos=(segredo,))
    with d:
        d.escrever("z.txt", b"normal")
        d.escrever("a.txt", b"normal")
        assert d.nomes() == ["a.txt", "z.txt"]
        relatorio = d.relatorio_varredura()
        assert list(relatorio["arquivos"]) == ["a.txt", "z.txt"]
        assert all(v == {"escopo": "sistema", "achados": []} for v in relatorio["arquivos"].values())
        destino = d.concluir({"estado": "concluido"})
    assert d.publicado
    assert json.loads((destino / "manifest.json").read_bytes()) == {"estado": "concluido"}


def test_exit_preserva_propagacao_normal(tmp_path):
    d = DiretorioExecucao(tmp_path / "raiz", "exec", segredos_exatos=(SENTINELA,))
    original = RuntimeError("inocente")
    with pytest.raises(RuntimeError) as captura:
        with d:
            d.escrever("a.txt", b"normal")
            raise original
    assert captura.value is original


@pytest.mark.parametrize("valor", ['aspas"barra\\', "substring-583", ""])
def test_scanner_cru_escapado_substring_vazio(valor):
    for texto in ("prefixo" + valor + "sufixo", json.dumps({"valor": valor})):
        assert contem_valor_exato(texto, (valor,)) == bool(valor)


# CLI real e exportacao verdadeira: so injeta entrada e segredo antes da varredura.
CLI_PROBE = '''
import sys
from src.normative_cluster import __main__ as cli
from src.normative_cluster.diretorio import DiretorioExecucao
segredo, nome, raiz = sys.argv[1:]
scan = DiretorioExecucao.relatorio_varredura
exportar = cli.exportar_retrato
instancias = []
def injetar(d):
    if not instancias:
        instancias.append(d)
        d.escrever(nome, b"normal")
    return scan(d)
def executar(*args, **kwargs):
    return exportar(*args, **kwargs, segredos_exatos=(segredo,))
DiretorioExecucao.relatorio_varredura = injetar
cli.exportar_retrato = executar
codigo = cli.main(["exportar", "--fonte", "sintetica", "--exec-id", "exec", "--raiz", raiz, "--json"])
d = instancias[0]
if codigo == 7:
    assert not d.publicado
    assert list(d.destino.iterdir()) == []
    assert not (d.temporario / "manifest.json").exists()
raise SystemExit(codigo)
'''


def test_pares_api_cli_bytes_invariantes(tmp_path):
    diagnosticos, saidas = [], []
    for indice, segredo in enumerate(("segredo", SENTINELA)):
        pasta = tmp_path / str(indice)
        d = abrir(pasta, segredo)
        nome = "prefixo-" + segredo + ".txt"
        d.escrever(nome, b"normal")
        erro = recusa(d, d.nomes, nome)
        diagnosticos.append((type(erro), str(erro)))
        resultado = subprocess.run(
            [sys.executable, "-c", CLI_PROBE, segredo, nome, str(pasta / "cli")],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, check=False,
        )
        assert resultado.returncode == 7
        assert resultado.stdout == b""
        assert nome.encode() not in resultado.stderr
        assert SENTINELA.encode() not in resultado.stderr
        saidas.append((resultado.returncode, resultado.stdout, resultado.stderr))
    assert diagnosticos[0] == diagnosticos[1]
    assert saidas[0] == saidas[1]


def test_cli_inocente_exporta_realmente(tmp_path):
    resultado = subprocess.run(
        [sys.executable, "-c", CLI_PROBE, SENTINELA, "inocente.txt", str(tmp_path / "cli")],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, check=True,
    )
    assert resultado.returncode == 0 and resultado.stderr == b""
    assert json.loads(resultado.stdout)["estado"] == "concluido"
