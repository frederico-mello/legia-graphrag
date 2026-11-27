"""Referencia congelada ativa: v1 historica ou v2 apos ativacao explicita.

Ausencia de todos os metadados v2 preserva o contrato v1; qualquer presenca
exige referencia v2 completa, copia integra, stopwords e lexico conferidos.
Copia v2 sozinha nao ativa. Nao ha fallback de v2 para v1, Git em runtime,
leitura do documento vivo ou autorizacao empirica implicita.
"""

from __future__ import annotations

from pathlib import Path
from datetime import datetime
import os
import re
import stat

from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.lexico import ARQUIVO_LEXICO
from src.normative_cluster.lexico_verificacao import bloco_lexico
from src.normative_cluster.stopwords import conteudo_stopwords_efetivas

# Cópia versionada da v1 (regras.md §1, etapa (i)). Relativa ao módulo: não depende de cwd nem de Git.
CAMINHO_REGRAS_V1 = Path(__file__).resolve().parent / "congelado" / "regras_v1.md"
# O mesmo caminho, relativo à raiz do repositório, para o campo `regras.copia` do manifesto (derivado, não repetido).
COPIA_REGRAS_V1_NO_REPOSITORIO = CAMINHO_REGRAS_V1.relative_to(Path(__file__).resolve().parents[2]).as_posix()

REGRAS_V1_SHA256 = "17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261"
STOPWORDS_EFETIVAS_SHA256 = "9be1ef71969d341eaf98c20d1addcbd94b1e239e696637501c18ecd052fdbe51"
STOPWORDS_EFETIVAS_QUANTIDADE = 189
COMMIT_CONGELAMENTO_REGRAS = "93dded6"


# Os nomes sao declarados, mas nenhum atributo ativador e criado aqui.
CAMPOS_ATIVACAO_V2 = ('REGRAS_V2_SHA256', 'REGRAS_V2_EMITIDA_EM_UTC',
    'COMMIT_REGRAS_V2', 'CAMINHO_REGRAS_V2', 'VERSAO_REGRAS_V2')


def _caminho_v2():
    return Path(__file__).resolve().parent / 'congelado' / 'regras_v2.md'


# Ativacao da 0.6 apos copia/registro/lexico conferidos; X e a v1 preservados.
REGRAS_V2_SHA256 = "c02a186cc5d13ed1d7d885707b4f9523dcf9848f49c47cb1ce6f96a08056d7ba"
REGRAS_V2_EMITIDA_EM_UTC = "2026-11-17T19:35:29Z"
COMMIT_REGRAS_V2 = "fd4c3da1d6f226a0bb626c97c63e6e511333a4fb"
CAMINHO_REGRAS_V2 = _caminho_v2()
VERSAO_REGRAS_V2 = "v2"


def _referencia_v2():
    presentes = [n for n in CAMPOS_ATIVACAO_V2 if n in globals()]
    if not presentes:
        return None
    if len(presentes) != len(CAMPOS_ATIVACAO_V2):
        raise CongelamentoDivergente('referencia v2 incompleta')
    h, data, commit, caminho, versao = [globals()[n] for n in CAMPOS_ATIVACAO_V2]
    if not (type(h) is str and re.fullmatch(r'[0-9a-f]{64}', h)
            and type(commit) is str and re.fullmatch(r'[0-9a-f]{40}', commit)
            and type(data) is str and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', data)
            and isinstance(caminho, Path) and caminho == _caminho_v2() and type(versao) is str and versao == 'v2'):
        raise CongelamentoDivergente('referencia v2 invalida')
    try:
        datetime.strptime(data, '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        raise CongelamentoDivergente('data v2 invalida') from None
    return dict(sha256=h, emitida_em_utc=data, congelada_em_commit=commit,
                copia='src/normative_cluster/congelado/regras_v2.md', versao='v2')


def _ler_v2(caminho):
    fd = None
    try:
        # Nao resolver links para esconder um alvo diferente.
        for parte in (caminho, *caminho.parents):
            if parte.is_symlink():
                raise CongelamentoDivergente('copia v2 com link')
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise CongelamentoDivergente('copia v2 nao regular')
        with os.fdopen(fd, 'rb') as arquivo:
            fd = None
            return arquivo.read()
    except OSError:
        raise CongelamentoDivergente('copia v2 ausente ou ilegivel') from None
    finally:
        if fd is not None:
            os.close(fd)


class CongelamentoDivergente(ValueError):
    """A cópia congelada da v1 ou as stopwords efetivas não batem com o valor congelado. A execução é recusada."""


def _ler_congelado(caminho: Path, rotulo: str) -> bytes:
    """Lê um arquivo congelado. Ausência ou erro de leitura é recusa fechada, sem caminho completo na mensagem."""
    try:
        return caminho.read_bytes()
    except OSError as erro:
        motivo = erro.strerror or type(erro).__name__
        raise CongelamentoDivergente(f"{rotulo} ausente ou ilegível: {motivo}") from erro


def ler_regras_v1(caminho: Path | None = None) -> bytes:
    """Lê a cópia congelada da v1. Ausência é recusa fechada: não há substituto no documento vivo nem no archive.

    O caminho padrão é resolvido na chamada, e não na definição, para que a cópia possa ser apontada em teste.
    """
    return _ler_congelado(Path(caminho if caminho is not None else CAMINHO_REGRAS_V1), "cópia congelada da v1 (regras.md)")


def ler_lexico(caminho: Path | None = None) -> bytes:
    """Lê o léxico de busca da etapa (ii). Mesma recusa fechada da cópia: ausência não vira erro não classificado (L8-N2)."""
    return _ler_congelado(Path(caminho if caminho is not None else ARQUIVO_LEXICO), "léxico de busca (lexico_busca.json)")


def validar_regras_v1(dados: bytes) -> str:
    """Confere o conteúdo da cópia congelada com o hash da v1 e devolve o sha256 calculado."""
    digest = sha256_bytes(dados)
    if digest != REGRAS_V1_SHA256:
        raise CongelamentoDivergente(
            f"cópia congelada da v1 (regras.md) diverge: sha256 {digest} difere de {REGRAS_V1_SHA256} "
            f"(congelada no commit {COMMIT_CONGELAMENTO_REGRAS}). A execução foi recusada."
        )
    return digest


def validar_stopwords_efetivas(conteudo: bytes) -> str:
    """Confere o arquivo efetivo de stopwords (uma palavra por linha) com o hash congelado."""
    digest = sha256_bytes(conteudo)
    if digest != STOPWORDS_EFETIVAS_SHA256:
        raise CongelamentoDivergente(
            f"lista de stopwords efetiva diverge do congelamento: sha256 {digest} difere de "
            f"{STOPWORDS_EFETIVAS_SHA256}. A execução foi recusada."
        )
    return digest


def bloco_congelamento(
    regras_bytes: bytes | None = None,
    stopwords_bytes: bytes | None = None,
    lexico_bytes: bytes | None = None,
) -> dict:
    """Bloco `congelamento` do manifesto. Valida antes de devolver; qualquer divergência levanta erro.

    Inclui o léxico verificado contra a seção 9 da v1 (etapa (ii), tarefa 2.5b). Os três parâmetros existem
    para teste; sem eles, lê-se a cópia congelada da v1, a lista efetiva de `stopwords.py` e `lexico_busca.json`.
    A tabela do léxico vem da mesma cópia congelada, nunca do documento vivo.
    """
    referencia = _referencia_v2()
    if referencia is None:
        regras = regras_bytes if regras_bytes is not None else ler_regras_v1()
    else:
        copia = _ler_v2(_caminho_v2())
        if sha256_bytes(copia) != referencia['sha256']:
            raise CongelamentoDivergente('copia v2 divergente')
        regras = copia if regras_bytes is None else regras_bytes
        if sha256_bytes(regras) != referencia['sha256']:
            raise CongelamentoDivergente('bytes v2 divergentes')
    stop = stopwords_bytes if stopwords_bytes is not None else conteudo_stopwords_efetivas()
    lexico = lexico_bytes if lexico_bytes is not None else ler_lexico()
    digest_regras = validar_regras_v1(regras) if referencia is None else referencia["sha256"]
    digest_stop = validar_stopwords_efetivas(stop)
    bloco_lex = bloco_lexico(lexico, regras.decode("utf-8"), versao_regras="v1" if referencia is None else "v2")
    return {
        "regras": {
            "documento": "regras.md",
            "versao": "v1",
            "copia": COPIA_REGRAS_V1_NO_REPOSITORIO,
            "sha256": digest_regras,
            "congelada_em_commit": COMMIT_CONGELAMENTO_REGRAS,
            "validada": True,
            **(referencia or {}),
        },
        "stopwords_efetivas": {
            "quantidade": STOPWORDS_EFETIVAS_QUANTIDADE,
            "sha256": digest_stop,
            "validada": True,
        },
        "lexico": bloco_lex,
    }


def exigir_v2(manifesto: dict) -> None:
    """Guarda futura de sorteio: copia ativa primeiro; nao executa sorteio."""
    bloco = bloco_congelamento()
    if bloco['regras']['versao'] != 'v2':
        raise CongelamentoDivergente('v2 ativa obrigatoria')
    envelope = manifesto.get('congelamento') if type(manifesto) is dict else None
    ref = envelope.get('regras') if type(envelope) is dict else None
    if type(ref) is not dict or ref.get('versao') != 'v2' or ref.get('sha256') != bloco['regras']['sha256']:
        raise CongelamentoDivergente('manifesto sem referencia v2 valida')
