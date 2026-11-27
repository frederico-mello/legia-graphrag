"""Contrato 0.6 em fixtures exclusivas, sem emissao real."""
import json
import logging
import os
from pathlib import Path
import subprocess

import pytest

from src.normative_cluster import emissao_sintetica as emissao
from src.normative_cluster.diretorio import sha256_bytes
from tests.normative_emissao_fixtures import tmp_path

X = """| Elo | Estado |
|---|---|
| **0.1** | **fechada** |
| (i) | executado |
| (ii) | executado |
| (iii) | pendente |
| fim | bloqueado |

## 1. Cadeia

## 9. Lexico
| `lema` | formas | tipo |
| `regulamenta` | `regulamenta` | `nulo` |

## 12. Decisoes
| ID | Estado |
|---|---|
| D12 | DECIDIDA em fixture |
""".encode()
LEXICO = json.dumps({"versao": 1, "data": "fixture", "verbos": [
    {"lema": "regulamenta", "formas": ["regulamenta"], "tipo_sugerido": None}
]}).encode()
COMMIT = "a" * 40


def preparar(tmp_path, dados=X):
    arquivo = tmp_path / "X.md"
    arquivo.write_bytes(dados)
    return arquivo


def executar(arquivo, digest=None, conferencia=lambda dados: None, lexico=LEXICO):
    return emissao.ensaiar_emissao(arquivo, digest or sha256_bytes(arquivo.read_bytes()), COMMIT, lexico, conferencia)


def test_vertical_sem_git(tmp_path, monkeypatch):
    arquivo = preparar(tmp_path)
    def proibido(*args, **kwargs):
        pytest.fail("runtime tentou iniciar processo")
    monkeypatch.setattr(subprocess, "Popen", proibido)
    monkeypatch.setenv("PATH", "")
    chamadas = []
    with executar(arquivo, conferencia=lambda dados: chamadas.append(dados)) as resultado:
        copia = resultado["copia"]
        assert copia.read_bytes() == X
        assert chamadas == [X]
        assert resultado["sha256"] == sha256_bytes(X)
        assert resultado["lexico_sha256"] == sha256_bytes(LEXICO)
        assert resultado["ativa"] is False
        print(f"entrada=X sintetico sha256={sha256_bytes(X)} saida=copia temporaria validada ativa=False codigo=0")
    assert not copia.exists()
    assert arquivo.read_bytes() == X


@pytest.mark.parametrize("chave,estado", [("0.1", "**fechada**"), ("(i)", "executado"), ("(ii)", "executado"), ("D12", "DECIDIDA em fixture")])
@pytest.mark.parametrize("mutacao", ["ausente", "duplicada", "invalida"])
def test_estados_fail_closed(tmp_path, chave, estado, mutacao):
    linha = next(l for l in X.decode().splitlines() if l.startswith(f"| {chave} |") or l.startswith(f"| **{chave}** |"))
    nova = {"ausente": "", "duplicada": linha + "\n" + linha,
            "invalida": linha.replace(estado, "pendente")}[mutacao]
    arquivo = preparar(tmp_path, X.replace(linha.encode(), nova.encode()))
    with pytest.raises(emissao.EmissaoRecusada, match=chave.replace("(", r"\(").replace(")", r"\)")):
        with executar(arquivo):
            pytest.fail("aceitou estado invalido")


@pytest.mark.parametrize("antigo,novo", [(b"**fechada**", b"fechada depois"), (b"executado", b"executado depois"), (b"DECIDIDA", b"decidida")])
def test_nao_amplia_aceitacao(tmp_path, antigo, novo):
    with pytest.raises(emissao.EmissaoRecusada):
        with executar(preparar(tmp_path, X.replace(antigo, novo))):
            pass


@pytest.mark.parametrize("digest", ["0" * 64, "", "xyz", None])
def test_hash_explicito_invalido(tmp_path, digest):
    with pytest.raises(emissao.EmissaoRecusada):
        with emissao.ensaiar_emissao(preparar(tmp_path), digest, COMMIT, LEXICO, lambda _: None):
            pass


@pytest.mark.parametrize("commit", ["abc1234", "g" * 40, "", None])
def test_commit_completo_obrigatorio(tmp_path, commit):
    with pytest.raises(emissao.EmissaoRecusada):
        with emissao.ensaiar_emissao(preparar(tmp_path), sha256_bytes(X), commit, LEXICO, lambda _: None):
            pass


def test_identidade_antes_das_condicoes(tmp_path, monkeypatch):
    def proibido(_):
        pytest.fail("leu condicoes antes de verificar identidade")
    monkeypatch.setattr(emissao, "validar_condicoes", proibido)
    with pytest.raises(emissao.EmissaoRecusada, match="identidade"):
        with executar(preparar(tmp_path, X + b"alterado"), digest=sha256_bytes(X)):
            pass


def test_documento_vivo_e_resultados_nao_sao_entradas(tmp_path):
    dados = X.replace(b"| (iii) | pendente |\n", b"").replace(b"| fim | bloqueado |\n", b"")
    arquivo = preparar(tmp_path, dados)
    vivo = tmp_path / "vivo.md"
    vivo.write_bytes(b"documento nao consultado")
    vivo.rename(tmp_path / "archive.md")
    with executar(arquivo) as resultado:
        assert resultado["copia"].read_bytes() == dados
        assert resultado["ativa"] is False


def test_x_ausente(tmp_path):
    with pytest.raises(emissao.EmissaoRecusada):
        with emissao.ensaiar_emissao(tmp_path / "ausente", sha256_bytes(X), COMMIT, LEXICO, lambda _: None):
            pass


@pytest.mark.parametrize("etapa", ["conferencia", "gravacao", "lexico"])
def test_falha_limpa_somente_propria_copia(tmp_path, monkeypatch, etapa):
    arquivo = preparar(tmp_path)
    historica = tmp_path / "regras_v1.md"
    ativa = tmp_path / "regras_v2.md"
    historica.write_bytes(b"v1 preservada")
    ativa.write_bytes(b"preexistente preservada")
    criados = []
    original = emissao.TemporaryDirectory
    def temporario(**kwargs):
        kwargs['dir'] = tmp_path
        obj = original(**kwargs)
        criados.append(Path(obj.name))
        return obj
    monkeypatch.setattr(emissao, "TemporaryDirectory", temporario)
    aberturas = []
    abrir = os.open
    def vigiar(path, flags, *args, **kwargs):
        if Path(path).parent in criados and flags & os.O_CREAT:
            aberturas.append(Path(path))
        return abrir(path, flags, *args, **kwargs)
    monkeypatch.setattr(os, "open", vigiar)
    ler = Path.read_bytes
    if etapa == "gravacao":
        monkeypatch.setattr(Path, "read_bytes", lambda p: b"corrompido" if p.parent in criados else ler(p))
    def conferir(_):
        assert not aberturas and list(criados[0].iterdir()) == []
        if etapa == "conferencia":
            raise ValueError("conferencia recusada")
    with pytest.raises(emissao.EmissaoRecusada):
        with executar(arquivo, conferencia=conferir, lexico=b"{}" if etapa == "lexico" else LEXICO):
            pass
    assert all(not p.exists() for p in criados)
    assert historica.read_bytes() == b"v1 preservada"
    assert ativa.read_bytes() == b"preexistente preservada"
    if etapa == "conferencia":
        assert len(criados) == 1 and not criados[0].exists() and not aberturas


class RecusaDerivada(emissao.EmissaoRecusada):
    pass


class ValorDerivado(ValueError):
    def __str__(self):
        raise RuntimeError("str hostil")


class SistemaDerivado(OSError):
    pass


class RuntimeDerivado(RuntimeError):
    pass



class TipoDerivado(TypeError):
    pass


@pytest.mark.parametrize("tipo", [RuntimeError, RuntimeDerivado, TypeError, TipoDerivado,
                                  OSError, SistemaDerivado, ValueError, ValorDerivado,
                                  emissao.EmissaoRecusada, RecusaDerivada,
                                  KeyboardInterrupt, SystemExit])
def test_callback_politica_legada(tmp_path, monkeypatch, tipo):
    arquivo = preparar(tmp_path)
    original = emissao.TemporaryDirectory
    raizes = []
    def temporario(**kwargs):
        obj = original(**kwargs)
        raizes.append(Path(obj.name))
        return obj
    monkeypatch.setattr(emissao, "TemporaryDirectory", temporario)
    anterior = LookupError("causa anterior")
    erro = tipo("callback")
    erro.__cause__ = anterior
    chamadas = []
    def conferir(dados):
        chamadas.append(dados)
        assert list(raizes[0].iterdir()) == []
        raise erro
    # A base encapsula toda a hierarquia, nao apenas os tipos exatos.
    encapsula = isinstance(erro, (OSError, ValueError))
    esperado = emissao.EmissaoRecusada if encapsula else tipo
    with pytest.raises(esperado) as capturada:
        with executar(arquivo, conferencia=conferir):
            pytest.fail("nao deveria ceder controle")
    if encapsula:
        assert capturada.value is not erro
        assert capturada.value.__cause__ is erro
    else:
        assert capturada.value is erro
    assert erro.__cause__ is anterior
    assert erro.__context__ is not capturada.value
    assert chamadas == [X]
    assert len(raizes) == 1 and not raizes[0].exists()


@pytest.mark.parametrize("tipo", [RuntimeError, emissao.EmissaoRecusada, RecusaDerivada])
def test_callback_limpeza_falha_preserva_original(tmp_path, monkeypatch, caplog, tipo):
    arquivo = preparar(tmp_path)
    raiz = tmp_path / "temporario"
    erro = tipo("callback")
    anterior = LookupError("causa anterior")
    erro.__cause__ = anterior
    class Temporario:
        def __enter__(self):
            raiz.mkdir()
            return str(raiz)
        def __exit__(self, *args):
            raise OSError("limpeza")
    monkeypatch.setattr(emissao, "TemporaryDirectory", lambda **kwargs: Temporario())
    def falhar(_):
        raise erro
    with pytest.raises(emissao.EmissaoRecusada if isinstance(erro, ValueError) else tipo) as capturada:
        with executar(arquivo, conferencia=falhar):
            pytest.fail("nao deveria ceder controle")
    if isinstance(erro, ValueError):
        assert capturada.value is not erro
        assert capturada.value.__cause__ is erro
    else:
        assert capturada.value is erro
    assert erro.__cause__ is anterior
    assert capturada.value.__notes__ and caplog.records
    assert not raiz.exists()


@pytest.mark.parametrize("tipo", [RuntimeError, TypeError])
def test_erro_de_outra_fase_nao_e_callback(tmp_path, monkeypatch, tipo):
    arquivo = preparar(tmp_path)
    erro = tipo("validacao")
    chamadas = []
    def falhar(_):
        raise erro
    monkeypatch.setattr(emissao, "validar_condicoes", falhar)
    with pytest.raises(emissao.EmissaoRecusada) as capturada:
        with executar(arquivo, conferencia=lambda dados: chamadas.append(dados)):
            pytest.fail("nao deveria ceder controle")
    assert capturada.value.__cause__ is erro
    assert chamadas == []


@pytest.mark.parametrize("tipo", [OSError, ValueError])
def test_excecao_do_consumidor_propagada_e_copia_removida(tmp_path, tipo):
    arquivo = preparar(tmp_path)
    preexistente = tmp_path / "regras_v2.md"
    preexistente.write_bytes(b"preservada")
    erro = tipo("falha do consumidor")
    with pytest.raises(tipo) as capturada:
        with executar(arquivo) as resultado:
            copia = resultado["copia"]
            assert copia.read_bytes() == X
            raise erro
    assert capturada.value is erro
    assert not copia.exists()
    assert not copia.parent.exists()
    assert preexistente.read_bytes() == b"preservada"
    assert arquivo.read_bytes() == X


@pytest.mark.parametrize("tipo", [OSError, ValueError])
def test_excecao_interna_convertida_e_copia_removida(tmp_path, monkeypatch, tipo):
    arquivo = preparar(tmp_path)
    criados = []
    original = emissao.TemporaryDirectory
    def temporario(**kwargs):
        kwargs['dir'] = tmp_path
        obj = original(**kwargs)
        criados.append(Path(obj.name))
        return obj
    monkeypatch.setattr(emissao, "TemporaryDirectory", temporario)
    erro = tipo("falha interna")
    def falhar(*args):
        raise erro
    monkeypatch.setattr(emissao, "verificar_lexico", falhar)
    with pytest.raises(emissao.EmissaoRecusada) as capturada:
        with executar(arquivo):
            pytest.fail("nao deveria ceder controle")
    assert capturada.value.__cause__ is erro
    assert len(criados) == 1 and not criados[0].exists()
    assert arquivo.read_bytes() == X


@pytest.mark.parametrize("etapa", ["isolada", "consumidor", "interna"])
@pytest.mark.parametrize("except_anterior", [False, True])
def test_falha_limpeza_diagnosticada_sem_mascarar_erro(tmp_path, monkeypatch, caplog, etapa, except_anterior):
    arquivo = preparar(tmp_path)
    preexistente = tmp_path / "regras_v2.md"
    preexistente.write_bytes(b"preservada")
    diretorio = tmp_path / "temporario"
    erro_limpeza = OSError("limpeza recusada")
    erro_primario = ValueError("falha primaria")

    class TemporarioComFalha:
        def __enter__(self):
            diretorio.mkdir()
            return str(diretorio)

        def __exit__(self, *args):
            raise erro_limpeza

    monkeypatch.setattr(emissao, "TemporaryDirectory", lambda **kwargs: TemporarioComFalha())
    if etapa == "interna":
        def falhar(*args):
            raise erro_primario
        monkeypatch.setattr(emissao, "verificar_lexico", falhar)
    tipo = ValueError if etapa == "consumidor" else emissao.EmissaoRecusada
    def verificar():
        with pytest.raises(tipo) as capturada:
            with executar(arquivo):
                if etapa == "consumidor":
                    raise erro_primario
        return capturada

    if except_anterior:
        try:
            raise RuntimeError("erro anterior tratado")
        except RuntimeError:
            capturada = verificar()
    else:
        capturada = verificar()
    if etapa == "isolada":
        assert capturada.value.__cause__ is erro_limpeza
        assert "falha na limpeza" in str(capturada.value)
    else:
        if etapa == "consumidor":
            assert capturada.value is erro_primario
        else:
            assert capturada.value.__cause__ is erro_primario
        assert any("limpeza recusada" in nota for nota in capturada.value.__notes__)
        assert "falha na limpeza" in caplog.text
    assert not diretorio.exists()
    assert preexistente.read_bytes() == b"preservada"
    assert arquivo.read_bytes() == X


@pytest.mark.parametrize("erro_adversarial", ["add_note", "str", "ambos"])
@pytest.mark.parametrize("etapa", ["isolada", "consumidor"])
def test_diagnostico_adversarial_preserva_erro_e_residuo(tmp_path, monkeypatch, caplog, erro_adversarial, etapa):
    arquivo = preparar(tmp_path)
    preexistente = tmp_path / "regras_v2.md"
    preexistente.write_bytes(b"preservada")
    diretorio = tmp_path / "temporario"

    class ErroPrimario(ValueError):
        def add_note(self, nota):
            raise RuntimeError("add_note falhou")

    class ErroLimpeza(OSError):
        def __str__(self):
            raise RuntimeError("str falhou")

    primario = ErroPrimario("primario") if erro_adversarial in ("add_note", "ambos") else ValueError("primario")
    limpeza = ErroLimpeza() if erro_adversarial in ("str", "ambos") else OSError("limpeza recusada")

    class TemporarioComFalha:
        def __enter__(self):
            diretorio.mkdir()
            return str(diretorio)

        def __exit__(self, *args):
            raise limpeza

    monkeypatch.setattr(emissao, "TemporaryDirectory", lambda **kwargs: TemporarioComFalha())
    tipo = emissao.EmissaoRecusada if etapa == "isolada" else ValueError
    with pytest.raises(tipo) as capturada:
        with executar(arquivo):
            if etapa == "consumidor":
                raise primario
    if etapa == "isolada":
        assert capturada.value.__cause__ is limpeza
        assert "falha na limpeza" in str(capturada.value)
    else:
        assert capturada.value is primario
        assert any("falha na limpeza" in nota for nota in primario.__notes__)
        assert "falha na limpeza" in caplog.text
    assert not diretorio.exists()
    assert preexistente.read_bytes() == b"preservada"
    assert arquivo.read_bytes() == X


@pytest.mark.parametrize("etapa", ["consumidor", "interna"])
def test_handler_falho_nao_mascara_excecao_primaria(tmp_path, monkeypatch, etapa):
    arquivo = preparar(tmp_path)
    preexistente = tmp_path / "regras_v2.md"
    preexistente.write_bytes(b"preservada")
    original = emissao.TemporaryDirectory
    diretorios = []
    erro_primario = ValueError("falha primaria")

    class TemporarioComFalha:
        def __enter__(self):
            self.temp = original(dir=tmp_path)
            diretorios.append(Path(self.temp.name))
            return self.temp.name

        def __exit__(self, *args):
            self.temp.cleanup()
            raise OSError("limpeza recusada")

    chamadas = []

    class HandlerComFalha(logging.Handler):
        def emit(self, record):
            chamadas.append(record)
            raise RuntimeError("handler falhou")

    logger = logging.getLogger(emissao.__name__)
    handler = HandlerComFalha()
    monkeypatch.setattr(emissao, "TemporaryDirectory", lambda **kwargs: TemporarioComFalha())
    if etapa == "interna":
        def falhar(*args):
            raise erro_primario
        monkeypatch.setattr(emissao, "verificar_lexico", falhar)
    logger.addHandler(handler)
    try:
        tipo = ValueError if etapa == "consumidor" else emissao.EmissaoRecusada
        with pytest.raises(tipo) as capturada:
            with executar(arquivo):
                if etapa == "consumidor":
                    raise erro_primario
    finally:
        logger.removeHandler(handler)
        handler.close()
    if etapa == "consumidor":
        assert capturada.value is erro_primario
    else:
        assert capturada.value.__cause__ is erro_primario
    assert any("limpeza recusada" in nota for nota in capturada.value.__notes__)
    assert len(chamadas) == 1
    assert len(diretorios) == 1 and not diretorios[0].exists()
    assert preexistente.read_bytes() == b"preservada"
    assert arquivo.read_bytes() == X


@pytest.mark.parametrize("dados", [b"\xff", X.replace(b"## 12.", b"## 13."), X + b"\n| Elo | Estado |\n|---|---|\n", X.replace(b"| Elo | Estado |", b"| Elo | outro |")])
def test_estrutura_invalida(tmp_path, dados):
    with pytest.raises(emissao.EmissaoRecusada):
        with executar(preparar(tmp_path, dados)):
            pass
