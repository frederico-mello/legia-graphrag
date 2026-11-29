"""Fixtures da cadeia D3: dados fictícios, driver falso e chaveiro GPG descartável.

Nada aqui é empírico. O L0 é um punhado de bytes de teste, o "servidor" é o driver sintético e
as observações do contêiner são valores inventados. As chaves são as de `stage1_l1_fixtures`,
geradas em diretório temporário e descartadas.
"""

from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import subprocess

import pytest

from src.normative_cluster.cadeia_d3 import recibos
from src.normative_cluster.cadeia_d3.emissor import ObservacoesC2, empacotar
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.driver_sintetico import FakeDriver, FakeSession, FakeTx
from src.normative_cluster.retrato_sintetico import gerar_grafo_sintetico
from tests.stage1_l1_fixtures import criar_emissor

BYTES_L0 = b"dump L0 ficticio da cadeia D3\n" * 64
INSTANTE_RETRATO = "2026-11-20T03:04:05Z"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
AUTORIZACAO = {"referencia": "autorizacao ficticia de fixture", "data": "2026-11-29"}
RELOGIO = datetime(2031, 5, 6, 7, 8, 9, tzinfo=timezone.utc)
OPERACIONAL = {"relogio": RELOGIO, "host": "host-operacional-ficticio", "operador": "operador-ficticio",
               "conteiner": "conteiner-ficticio-7f3a"}
OBSERVACOES = ObservacoesC2(
    imagem_digest="sha256:" + "ab" * 32,
    configuracao_sha256="cd" * 32,
    formato_store="block-ficticio",
    ultima_transacao_antes=4242,
    ultima_transacao_depois=4242,
    recovery_required=False,
    status_banco="online",
    acesso_banco="read-only",
    privilegios_leitor=("ACCESS", "MATCH", "SHOW CONSTRAINT"),
    sondagem_instrucao="sondagem_escrita_inocua",
    sondagem_resultado="recusada",
)


def grafo_d3():
    """Grafo sintético com relações Norma -> não Norma, que são as que carregam `elementId`."""
    base = gerar_grafo_sintetico()
    origem = base.normas[0]["id_norma"]
    tema = tuple(
        {"id_origem": origem, "tipo": "TRATA_DE", "id_destino_no": str(no),
         "rotulos_destino": ["Conceito"], "propriedades": {}}
        for no in (17, 23)
    )
    return replace(base, relacoes_tema=tema)


class _TxInstancia(FakeTx):
    def run(self, query, parameters=None, **kwargs):
        resultado = super().run(query, parameters, **kwargs)
        if "elementId(b)" in query:  # no servidor real, elementId traz o identificador do banco
            for linha in resultado._linhas:
                linha["id_destino_no"] = f"4:{self._driver.instancia}:{linha['id_destino_no']}"
        return resultado


class _SessaoInstancia(FakeSession):
    def execute_read(self, work, *args, **kwargs):
        if self._driver.falha_execute_read is not None:
            raise self._driver.falha_execute_read
        self._driver.transacoes += 1
        return work(_TxInstancia(self._driver), *args, **kwargs)


class DriverInstancia(FakeDriver):
    """Driver sintético que distingue as duas variantes de consulta, como duas instâncias reais fariam.

    `elementId(b)` devolve um valor que depende de `instancia`; `id(b)` devolve o ID físico, igual
    em toda restauração do mesmo store. `ao_consultar` permite simular efeitos durante a coleta.
    """

    def __init__(self, grafo=None, *, instancia="instancia-a", ao_consultar=None, **kw):
        super().__init__(grafo or grafo_d3(), **kw)
        self.instancia = instancia
        self.ao_consultar = ao_consultar

    def session(self, database=None, default_access_mode=None, **kw):
        super().session(database=database, default_access_mode=default_access_mode, **kw)
        return _SessaoInstancia(self)

    def _responder(self, nome):
        if self.ao_consultar is not None:
            self.ao_consultar(nome)
        return super()._responder(nome)


def recibo_l0_dict(dados=BYTES_L0, **mudancas):
    recibo = {
        "schema_version": "1",
        "classe_dado": "sintetico",
        "l0": {"id": "l0-20261120-" + sha256_bytes(dados)[:12], "sha256": sha256_bytes(dados), "bytes": len(dados)},
        "instante_retrato_utc": {"valor": INSTANTE_RETRATO, "fonte": "declarado pela fixture"},
        "origem": {"instancia": "instancia-ficticia", "banco": "neo4j", "versao_servidor": "0.0.0-ficticia",
                   "edicao": "ficticia", "formato_store": "block-ficticio"},
        "metodo": {"procedimento": "captura ficticia", "ferramenta": "nenhuma", "versao_ferramenta": "0"},
        "executor": "executor ficticio",
        "autorizacao": dict(AUTORIZACAO),
        "estado_origem": "parado",
        "limitacoes": ["fixture sem instancia de origem"],
    }
    recibo.update(mudancas)
    return recibo


def escrever_l0(pasta: Path, dados=BYTES_L0, **mudancas) -> tuple[Path, Path]:
    pasta.mkdir(parents=True, exist_ok=True)
    l0, recibo = pasta / "l0.dump", pasta / "recibo-l0.json"
    l0.write_bytes(dados)
    recibo.write_bytes(recibos.serializar_recibo(recibo_l0_dict(dados, **mudancas)))
    return l0, recibo


def empacotar_fixture(pasta: Path, nome="pacote", *, entrada=None, **mudancas) -> Path:
    """Empacota a entrada sintética em `pasta/nome`, sem assinar. `mudancas` sobrescreve argumentos."""
    pasta.mkdir(parents=True, exist_ok=True)
    l0, recibo = entrada or escrever_l0(pasta / f"entrada-{nome}")
    argumentos = dict(
        perfil="fixture", l0=l0, recibo_l0=recibo, driver=DriverInstancia(), observacoes=OBSERVACOES,
        destino=pasta / nome, commit_emissor=COMMIT, autorizacao_emissao=AUTORIZACAO, versoes={},
        operacional=OPERACIONAL,
    )
    argumentos.update(mudancas)
    return empacotar(**argumentos)


@contextmanager
def chaveiro(publico: Path, *, subchave=False, nome="Fixture D3 <d3@example.invalid>"):
    """Chaveiro efêmero em diretório temporário próprio; o agente é encerrado e tudo é apagado."""
    with TemporaryDirectory(prefix="d3gpg-") as pasta:
        try:
            yield Path(pasta), criar_emissor(Path(pasta), publico, nome=nome, subchave=subchave)
        finally:
            subprocess.run(["gpgconf", "--homedir", pasta, "--kill", "gpg-agent"], check=False)


def fontes_do_fingerprint(pasta: Path, fingerprint: str, *, segunda: str | None = None) -> tuple[Path, Path]:
    """As duas fontes de P5 = (c). Em fixture são dois arquivos de teste."""
    pasta.mkdir(parents=True, exist_ok=True)
    a, b = pasta / "fingerprint-versionado.txt", pasta / "fingerprint-segunda-fonte.txt"
    a.write_text(fingerprint + "\n")
    b.write_text((segunda or fingerprint) + "\n")
    return a, b


MENSAGEM = re.compile(r"cadeia D3 recusada: [A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def recusa(elo, criterio=None):
    """Contexto que exige `RecusaD3` do elo dado, com mensagem feita só de códigos."""
    class _Contexto:
        def __enter__(self):
            self._cm = pytest.raises(RecusaD3)
            self.info = self._cm.__enter__()
            return self.info

        def __exit__(self, *args):
            saida = self._cm.__exit__(*args)
            erro = self.info.value
            assert MENSAGEM.fullmatch(str(erro)), str(erro)
            assert erro.elo == elo, str(erro)
            if criterio is not None:
                assert erro.criterio.startswith(criterio), str(erro)
            return saida
    return _Contexto()
