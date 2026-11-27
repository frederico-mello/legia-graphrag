"""Vertical interna sintética: auditoria, CSV e consumidor, sem contrato público."""

import copy
import csv
import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from src.normative_cluster.auditoria import auditar_normas
from src.normative_cluster.diretorio import escrever_csv_bytes

CAMPOS = ["id_norma", "classe_id", "no_u_corpus", "condicoes", "motivos_exclusao"]
LINHAS = [
    {"id_norma": "9001", "classe_id": "numerico", "no_u_corpus": "true", "condicoes": [], "motivos_exclusao": []},
    {"id_norma": "pag-1", "classe_id": "pag-", "no_u_corpus": "false",
     "condicoes": ["cabeçalho não reconhecível"],
     "motivos_exclusao": ["identidade ausente: cabeçalho não reconhecível ou chunk 0 ausente", "prefixo de não norma (pag-)", "texto vazio"]},
]
RESUMO = {"sintetico": True, "ambiente": "sintetico", "total_entrada": 2, "u_corpus_n": 1, "excluidos_n": 1,
          "verificacoes": {"prefixos_fecham_com_total": True, "u_corpus_mais_excluidos_fecha_com_total": True}}


def _normas():
    return [
        {"id_norma": "9001", "data": "1990-05-01", "ementa": "ementa sintetica", "full_text": "corpo sintetico distinto",
         "chunks": [{"chunk_id": "9001-chunk-0000", "split": 0, "texto": "LEI Nº 1, DE 1990"}]},
        {"id_norma": "pag-1", "data": None, "ementa": "ementa", "full_text": "",
         "chunks": [{"chunk_id": "pag-1-chunk-0000", "split": 0, "texto": ""}]},
    ]


def _projetar(resultado):
    if not all(resultado.verificacoes.values()):
        raise ValueError("fechamento inválido")
    linhas = [[r["id_norma"], r["classe_id"], str(r["no_u_corpus"]).lower(),
               json.dumps(r["condicoes"], ensure_ascii=False, separators=(",", ":")),
               json.dumps(r["motivos_exclusao"], ensure_ascii=False, separators=(",", ":"))]
              for r in resultado.registros]
    return escrever_csv_bytes(CAMPOS, linhas)


def _consumir(caminho, esperadas):
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        assert leitor.fieldnames == CAMPOS
        linhas = list(leitor)
    for linha in linhas:
        for campo in ("condicoes", "motivos_exclusao"):
            linha[campo] = json.loads(linha[campo])
    assert linhas == esperadas
    return linhas


def _resumo(resultado, total):
    return {"sintetico": True, "ambiente": "sintetico", "total_entrada": total,
            "u_corpus_n": len(resultado.u_corpus),
            "excluidos_n": sum(not r["no_u_corpus"] for r in resultado.registros),
            "verificacoes": resultado.verificacoes}


def _executar(normas, caminho, consumir=_consumir, resumir=_resumo):
    resultado = auditar_normas(normas)
    conteudo = _projetar(resultado)
    with caminho.open("xb") as arquivo:
        arquivo.write(conteudo)
    linhas = consumir(caminho, LINHAS)
    return conteudo, linhas, resumir(resultado, len(normas))


def test_vertical_e_ordem_invertida(tmp_path):
    sentinel = tmp_path / "sentinela"
    sentinel.write_bytes(b"preservado")
    a = _executar(_normas(), tmp_path / "a.csv")
    b = _executar(list(reversed(_normas())), tmp_path / "b.csv")
    assert a == b
    assert a[1] == LINHAS
    assert a[2] == RESUMO
    assert sentinel.read_bytes() == b"preservado"
    assert b'"[]"' not in a[0]
    assert 'cabeçalho'.encode() in a[0]
    assert b'"[""identidade ausente:' in a[0]
    assert b'"",""prefixo de n' in a[0]


@pytest.mark.parametrize(("id_norma", "esperado"), [("=fixture", "'=fixture"), ("+fixture", "'+fixture"), ("-fixture", "'-fixture"), ("@fixture", "'@fixture")])
def test_escape_id_auditado(tmp_path, id_norma, esperado):
    norma = _normas()[0]
    norma["id_norma"] = id_norma
    resultado = auditar_normas([norma])
    assert resultado.registros[0]["motivos_exclusao"] == ["identificador em formato não canônico"]
    caminho = tmp_path / "escape.csv"
    caminho.write_bytes(_projetar(resultado))
    _consumir(caminho, [{"id_norma": esperado, "classe_id": "nao_canonico", "no_u_corpus": "false", "condicoes": [], "motivos_exclusao": ["identificador em formato não canônico"]}])


def test_fixture_artificial_roundtrip_json_em_csv(tmp_path):
    resultado = auditar_normas(_normas())
    registros = copy.deepcopy(resultado.registros)
    registros[1]["motivos_exclusao"] = ["motivo, com vírgula", 'motivo com "aspas"', "motivo com\nquebra"]
    artificial = replace(resultado, registros=registros)
    esperado = copy.deepcopy(LINHAS)
    esperado[1]["motivos_exclusao"] = ["motivo, com vírgula", 'motivo com "aspas"', "motivo com\nquebra"]
    caminho = tmp_path / "artificial.csv"
    caminho.write_bytes(_projetar(artificial))
    assert len(_consumir(caminho, esperado)) == 2
    assert resultado.registros[1]["motivos_exclusao"] == LINHAS[1]["motivos_exclusao"]


@pytest.mark.parametrize("caso", ["ausente", "vazio", "duplicado"])
def test_id_invalido_antes_de_arquivo_e_resumo(tmp_path, caso):
    normas = _normas()
    if caso == "ausente":
        del normas[0]["id_norma"]
    elif caso == "vazio":
        normas[0]["id_norma"] = ""
    else:
        normas[1]["id_norma"] = normas[0]["id_norma"]
    leitor, resumo = Mock(), Mock()
    caminho = tmp_path / "saida.csv"
    with pytest.raises(ValueError):
        _executar(normas, caminho, leitor, resumo)
    assert not caminho.exists()
    leitor.assert_not_called()
    resumo.assert_not_called()


def test_fechamento_falso_impede_serializacao(monkeypatch):
    resultado = auditar_normas(_normas())
    ruim = replace(resultado, verificacoes={**resultado.verificacoes, "prefixos_fecham_com_total": False})
    escritor = Mock()
    monkeypatch.setattr(__import__(__name__, fromlist=["x"]), "escrever_csv_bytes", escritor)
    with pytest.raises(ValueError):
        _projetar(ruim)
    escritor.assert_not_called()


@pytest.mark.parametrize("corrupcao", ["coluna", "id", "linha"])
def test_consumidor_rejeita_csv_adulterado(tmp_path, corrupcao):
    caminho = tmp_path / "alterado.csv"
    conteudo = _projetar(auditar_normas(_normas())).decode()
    if corrupcao == "coluna":
        conteudo = conteudo.replace("id_norma,", "", 1)
    elif corrupcao == "id":
        conteudo = conteudo.replace("9001,", ",", 1)
    else:
        conteudo = "\n".join(conteudo.splitlines()[:-1]) + "\n"
    caminho.write_text(conteudo, encoding="utf-8")
    with pytest.raises(AssertionError):
        _consumir(caminho, LINHAS)


def test_arquivo_preexistente_nao_sobrescreve_nem_consume(tmp_path):
    caminho = tmp_path / "saida.csv"
    caminho.write_bytes(b"sentinela")
    leitor, resumo = Mock(), Mock()
    with pytest.raises(FileExistsError):
        _executar(_normas(), caminho, leitor, resumo)
    assert caminho.read_bytes() == b"sentinela"
    leitor.assert_not_called()
    resumo.assert_not_called()


def test_erro_escrita_nao_consume_nem_resume(tmp_path, monkeypatch):
    caminho = tmp_path / "saida.csv"
    sentinela = tmp_path / "sentinela"
    sentinela.write_bytes(b"preservado")
    leitor, resumo = Mock(), Mock()
    original = type(caminho).open

    class EscritaParcial:
        def __enter__(self):
            self.arquivo = original(caminho, "xb")
            return self

        def write(self, dados):
            self.arquivo.write(dados[:4])
            raise OSError("falha sintética na escrita")

        def __exit__(self, *args):
            self.arquivo.close()

    def falhar(self, *args, **kwargs):
        if self == caminho and args == ("xb",):
            return EscritaParcial()
        return original(self, *args, **kwargs)

    monkeypatch.setattr(type(caminho), "open", falhar)
    with pytest.raises(OSError):
        _executar(_normas(), caminho, leitor, resumo)
    assert sentinela.read_bytes() == b"preservado"
    assert caminho.read_bytes() == b"id_n"
    leitor.assert_not_called()
    resumo.assert_not_called()
