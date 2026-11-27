"""Integracao somente com fixtures sinteticas; nao representa emissao real."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess

import pytest

from src.normative_cluster import emissao_sintetica as emissao
from src.normative_cluster.lexico_verificacao import LexicoDivergente
from tests.normative_emissao_fixtures import tmp_path

FIXTURES = Path(__file__).parent / "fixtures" / "emissao_sintetica"
COMMIT_FICTICIO = "a" * 40


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    def proibido(*args, **kwargs):
        pytest.fail("acesso a rede ou subprocesso proibido no ensaio")

    # Bloqueia apenas estes pontos Python; nao comprova isolamento de rede completo.
    monkeypatch.setattr(socket, "socket", proibido)
    monkeypatch.setattr(subprocess, "Popen", proibido)
    original = emissao.TemporaryDirectory
    criados = []
    aberturas = []
    abrir = os.open
    def vigiar(path, flags, *args, **kwargs):
        if Path(path).parent in criados and flags & os.O_CREAT:
            aberturas.append(Path(path))
        return abrir(path, flags, *args, **kwargs)
    monkeypatch.setattr(os, 'open', vigiar)

    def temporario(**kwargs):
        kwargs['dir'] = tmp_path
        obj = original(**kwargs)
        criados.append(Path(obj.name))
        return obj

    monkeypatch.setattr(emissao, "TemporaryDirectory", temporario)
    x = (FIXTURES / "X.md").read_bytes()
    # Adequa apenas a localizacao do quadro da fixture historica.
    x = x.removeprefix(b"## 1. Cadeia\n").replace(b"\n## 9. Lexico", b"\n## 1. Cadeia\n\n## 9. Lexico", 1)
    lexico = (FIXTURES / "lexico.json").read_bytes()
    arquivo = tmp_path / "X-sintetico.md"
    arquivo.write_bytes(x)
    return arquivo, x, lexico, criados, aberturas


def digest(dados):
    return hashlib.sha256(dados).hexdigest()


def test_integracao_lexico_real(ambiente):
    arquivo, x, lexico, criados, aberturas = ambiente
    esperado = digest(x)
    chamadas = []
    # Identidade de fixture compativel com o lexico efetivo, nao um blob Git.
    assert digest(lexico) == "54941f86ac2de3369cd9cf09ebfc30c3911b930a04c926424d798c6b6560b8c7"
    with emissao.ensaiar_emissao(arquivo, esperado, COMMIT_FICTICIO, lexico, chamadas.append) as resultado:
        copia = resultado["copia"]
        assert resultado["sintetico"] is True and resultado["ativa"] is False
        assert resultado["commit_x"] == COMMIT_FICTICIO
        assert resultado["sha256"] == esperado
        assert resultado["lexico_sha256"] == digest(lexico)
        assert copia.read_bytes() == x and chamadas == [x]
        print(f"entrada=X-sintetico sha256={esperado} lexico_sha256={digest(lexico)} saida=copia-identica sintetico=True ativa=False codigo=0")
    assert len(criados) == 1 and not copia.exists() and not criados[0].exists()
    assert arquivo.read_bytes() == x


@pytest.mark.parametrize("caso", ["identidade", "sha256_malformado", "callback", "lexico", "commit"])
def test_recusas_integradas(ambiente, caso):
    arquivo, x, lexico, criados, aberturas = ambiente
    esperado = digest(x)
    chamadas = []
    commit = COMMIT_FICTICIO
    erro_callback = ValueError("conferencia recusada")
    if caso == "identidade":
        arquivo.write_bytes(x + b"alterado")
    elif caso == "lexico":
        dados = json.loads(lexico)
        dados["verbos"][0]["tipo_sugerido"] = "ALTERA"
        lexico = json.dumps(dados).encode()
    elif caso == "commit":
        commit = "invalido"
    elif caso == "sha256_malformado":
        esperado = "g" * 64

    def conferir(dados):
        assert not aberturas and list(criados[0].iterdir()) == []
        chamadas.append(dados)
        if caso == "callback":
            raise erro_callback

    mensagens = {"identidade": "identidade de X divergente", "callback": "emissao recusada antes da criacao",
                 "lexico": "emissao recusada apos criacao", "commit": "commit X invalido",
                 "sha256_malformado": "sha256 esperado de X invalido"}
    with pytest.raises(emissao.EmissaoRecusada, match=mensagens[caso]) as erro:
        with emissao.ensaiar_emissao(arquivo, esperado, commit, lexico, conferir):
            pytest.fail("recusa nao pode produzir resultado")
    if caso == "lexico":
        assert isinstance(erro.value.__cause__, LexicoDivergente)
        assert chamadas == [x] and len(criados) == 1
    elif caso == "callback":
        assert erro.value.__cause__ is erro_callback and chamadas == [x] and len(criados) == 1
    else:
        assert not chamadas and len(criados) == 1
    assert all(not p.exists() for p in criados)
    if caso != "lexico":
        assert not aberturas


@pytest.mark.parametrize("linha", [
    b"| **0.1** | **fechada** |",
    b"| (i) | executado |",
    b"| (ii) | executado |",
    b"| D12 | DECIDIDA em fixture |",
], ids=["0.1", "i", "ii", "D12"])
@pytest.mark.parametrize("mutacao", ["ausente", "duplicada", "invalida"])
def test_estados_integrados_fail_closed(ambiente, linha, mutacao):
    arquivo, x, lexico, criados, aberturas = ambiente
    assert x.count(linha) == 1
    nova = {"ausente": b"", "duplicada": linha + b"\n" + linha,
            "invalida": linha.rsplit(b"|", 2)[0] + b"| pendente |"}[mutacao]
    x = x.replace(linha, nova)
    arquivo.write_bytes(x)
    chamadas = []
    mensagem = "estado nao satisfeito" if mutacao == "invalida" else "linha ausente ou duplicada"
    with pytest.raises(emissao.EmissaoRecusada, match=mensagem):
        with emissao.ensaiar_emissao(arquivo, digest(x), COMMIT_FICTICIO, lexico, chamadas.append):
            pytest.fail("recusa nao pode produzir resultado")
    assert not chamadas and not aberturas and len(criados) == 1 and not criados[0].exists()
