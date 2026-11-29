"""Recibos da cadeia D3 (design.md, decisões 1, 3 e 8): esquemas fechados e validadores.

- `recibo-l0.json`: declaração do executor no ato da captura; nunca reescrito.
- `recibo-c2.json`: só valores determinísticos; `c2.id = "c2-" + SHA-256(bytes do recibo)`.
- `recibo-operacional.json`: relógio, host, operador, identificadores e caminhos, fora da comparação.

Todos são serializados por `diretorio.serializar_json`, e a forma canônica é exigida na leitura:
dois recibos com o mesmo conteúdo têm os mesmos bytes e, portanto, o mesmo hash.
"""

from __future__ import annotations

import errno
import hashlib
import os
import re
import stat
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping

from src.normative_cluster.acesso import CONSULTAS
from src.normative_cluster.cadeia_d3.recusa import RecusaD3
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.segredos import achados_saida_sistema
from src.normative_cluster.validacao_retrato import LeituraLocalRecusada, _json

SCHEMA_RECIBO = "1"
LIMITE_RECIBO = 64 * 1024
CLASSES_DADO = ("origem", "sintetico")  # mesmo vocabulário do `ambiente` do manifesto
ESTADOS_ORIGEM = ("online", "parado", "backup_preexistente")
BANCO_L0 = "neo4j"
PRIVILEGIOS_LEITOR = ("ACCESS", "MATCH", "SHOW CONSTRAINT")
VERIFICACOES_RETRATO = tuple(f"C{i}" for i in range(1, 13))

_SHA256 = re.compile(r"[0-9a-f]{64}")
_IDENTIFICADOR = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}")  # o mesmo padrão de entrada_l1
_SNAPSHOT = re.compile(r"snap-[0-9a-f]{16}")
_DIGEST_IMAGEM = re.compile(r"sha256:[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_INSTANTE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")
_CAMINHO_ABSOLUTO = re.compile(r"(?:^|[\s\"'=(,;:])(?:/[^\s/]|~/|[A-Za-z]:\\|file:)")
_URI_COM_USUARIO = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s/]*@")
_PARECE_RELOGIO = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")
FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"

Conferencia = Callable[[Any], bool]


def _padrao(regex: re.Pattern) -> Conferencia:
    return lambda v: isinstance(v, str) and regex.fullmatch(v) is not None


def _texto(valor: Any) -> bool:
    return (isinstance(valor, str) and 0 < len(valor) <= 300 and valor == valor.strip()
            and not any(ord(c) < 32 or ord(c) == 127 for c in valor))


def _inteiro(valor: Any) -> bool:
    return type(valor) is int and valor >= 0


def _instante(valor: Any) -> bool:
    if not _padrao(_INSTANTE)(valor):
        return False
    try:
        datetime.strptime(valor, FORMATO_INSTANTE)
    except ValueError:
        return False
    return True


def _data(valor: Any) -> bool:
    if not _padrao(_DATA)(valor):
        return False
    try:
        datetime.strptime(valor, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _igual(esperado: Any) -> Conferencia:
    return lambda v: type(v) is type(esperado) and v == esperado


def _um_de(opcoes: tuple[str, ...]) -> Conferencia:
    return lambda v: isinstance(v, str) and v in opcoes


def _lista_de_textos(valor: Any) -> bool:
    return isinstance(valor, list) and all(_texto(v) for v in valor)


def _bloco(campos: Mapping[str, Conferencia]) -> Conferencia:
    """Objeto com exatamente as chaves declaradas: chave ausente ou extra reprova."""
    return lambda v: isinstance(v, dict) and set(v) == set(campos) and all(campos[k](v[k]) for k in campos)


_AUTORIZACAO = _bloco({"referencia": _texto, "data": _data})

_CAMPOS_L0: dict[str, Conferencia] = {
    "schema_version": _igual(SCHEMA_RECIBO),
    "classe_dado": _um_de(CLASSES_DADO),
    "l0": _bloco({"id": _padrao(_IDENTIFICADOR), "sha256": _padrao(_SHA256),
                  "bytes": lambda v: _inteiro(v) and v > 0}),
    "instante_retrato_utc": _bloco({"valor": _instante, "fonte": _texto}),
    "origem": _bloco({"instancia": _padrao(_IDENTIFICADOR), "banco": _igual(BANCO_L0),
                      "versao_servidor": _texto, "edicao": _texto, "formato_store": _texto}),
    "metodo": _bloco({"procedimento": _texto, "ferramenta": _texto, "versao_ferramenta": _texto}),
    "executor": _texto,
    "autorizacao": _AUTORIZACAO,
    "estado_origem": _um_de(ESTADOS_ORIGEM),
    "limitacoes": _lista_de_textos,
}

# Observações que só o contêiner e a fachada C2 produzem (grupo 3). Em fixture, são dadas pelo teste.
_CAMPOS_OBSERVACOES: dict[str, Conferencia] = {
    "imagem_digest": _padrao(_DIGEST_IMAGEM),
    "configuracao_sha256": _padrao(_SHA256),
    "formato_store": _texto,
    "ultima_transacao": _bloco({"antes": _inteiro, "depois": _inteiro}),
    "recovery_required": lambda v: type(v) is bool,
    "estado_acesso": _bloco({"status": _texto, "acesso": _texto}),
    "privilegios_leitor": _lista_de_textos,
    "sondagem_escrita": _bloco({"instrucao": _padrao(_IDENTIFICADOR), "resultado": _texto}),
}

_CAMPOS_C2: dict[str, Conferencia] = {
    "schema_version": _igual(SCHEMA_RECIBO),
    "l0": _bloco({"id": _padrao(_IDENTIFICADOR), "sha256": _padrao(_SHA256)}),
    "recibo_l0_sha256": _padrao(_SHA256),
    "imagem_digest": _CAMPOS_OBSERVACOES["imagem_digest"],
    "servidor": _bloco({"versoes": lambda v: _lista_de_textos(v) and len(v) > 0, "edicao": _texto,
                        "formato_store": _texto}),
    "configuracao_sha256": _CAMPOS_OBSERVACOES["configuracao_sha256"],
    "ultima_transacao": _CAMPOS_OBSERVACOES["ultima_transacao"],
    "recovery_required": _CAMPOS_OBSERVACOES["recovery_required"],
    "estado_acesso": _CAMPOS_OBSERVACOES["estado_acesso"],
    "privilegios_leitor": _CAMPOS_OBSERVACOES["privilegios_leitor"],
    "consultas_executadas": lambda v: (isinstance(v, list) and len(v) > 0 and v == sorted(set(v))
                                       and all(isinstance(n, str) and n in CONSULTAS for n in v)),
    "sondagem_escrita": _CAMPOS_OBSERVACOES["sondagem_escrita"],
    "verificacoes": lambda v: isinstance(v, dict) and set(v) == set(VERIFICACOES_RETRATO),
    "snapshot_id": _padrao(_SNAPSHOT),
    "manifesto_sha256": _padrao(_SHA256),
    "emissor": _bloco({"commit": _padrao(_COMMIT), "fontes_sha256": _padrao(_SHA256)}),
}

_CAMPOS_OPERACIONAL: dict[str, Conferencia] = {
    "schema_version": _igual(SCHEMA_RECIBO),
    "relogio_utc": _instante,
    "host": _texto,
    "operador": _texto,
    "identificadores": _bloco({"exec_id": _texto, "processo": _inteiro,
                               "conteiner": lambda v: v is None or _texto(v)}),
    "caminhos": _bloco({"l0": _texto, "recibo_l0": _texto, "pacote": _texto}),
    "autorizacao_emissao": _AUTORIZACAO,
    # P7: referência datada à autorização das escritas de manutenção na cópia de trabalho; nula em fixture em memória.
    "autorizacao_manutencao": lambda v: v is None or _AUTORIZACAO(v),
    "base_d11": _bloco({"quantidade": _inteiro, "sha256": _padrao(_SHA256)}),
}
CAMPOS_FORA_DA_COMPARACAO = ("relogio_utc", "host", "operador", "identificadores", "caminhos")


def _textos(valor: Any):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for chave, item in valor.items():
            yield chave
            yield from _textos(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from _textos(item)


def _conferir_campos(objeto: Any, campos: Mapping[str, Conferencia], elo: str) -> None:
    if not isinstance(objeto, dict):
        raise RecusaD3(elo, "recibo_invalido")
    ausentes = sorted(set(campos) - set(objeto))
    if ausentes:
        raise RecusaD3(elo, f"recibo_incompleto.{ausentes[0]}")
    if set(objeto) - set(campos):
        raise RecusaD3(elo, "recibo_com_campo_extra")
    for nome, conferir in campos.items():
        if not conferir(objeto[nome]):
            raise RecusaD3(elo, f"recibo_campo_invalido.{nome}")


def _sem_segredo(dados: bytes, elo: str) -> None:
    if achados_saida_sistema(dados.decode("utf-8", errors="replace")):
        raise RecusaD3(elo, "recibo_com_credencial")


def _carregar(dados: bytes, elo: str) -> dict:
    if not isinstance(dados, (bytes, bytearray)) or not 0 < len(dados) <= LIMITE_RECIBO:
        raise RecusaD3(elo, "recibo_tamanho")
    try:
        objeto = _json(bytes(dados))
    except LeituraLocalRecusada as recusa:
        raise RecusaD3(elo, f"recibo_{recusa.verificacao}") from None
    _sem_segredo(dados, elo)
    return objeto


def _canonico(objeto: dict, dados: bytes, elo: str) -> None:
    if serializar_json(objeto) != bytes(dados):
        raise RecusaD3(elo, "recibo_nao_canonico")


# --- recibo L0 -----------------------------------------------------------------------------


def validar_recibo_l0(dados: bytes) -> dict:
    """Recusa recibo incompleto, com campo extra, com credencial, URI com usuário ou caminho absoluto."""
    recibo = _carregar(dados, "l0")
    _conferir_campos(recibo, _CAMPOS_L0, "l0")
    for texto in _textos(recibo):
        if _URI_COM_USUARIO.search(texto):
            raise RecusaD3("l0", "recibo_com_credencial")
        if _CAMINHO_ABSOLUTO.search(texto):
            raise RecusaD3("l0", "recibo_com_caminho_absoluto")
    _canonico(recibo, dados, "l0")
    return recibo


def _ler_bloco(fd: int) -> bytes:
    return os.read(fd, 1024 * 1024)


def conferir_l0(caminho: Path, recibo: Mapping[str, Any]) -> None:
    """Confere os bytes de L0 contra o recibo, sem seguir link e sem aceitar mudança durante a leitura."""
    try:
        fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as erro:
        if erro.errno == errno.ELOOP:
            raise RecusaD3("l0", "link_simbolico") from None
        if erro.errno == errno.ENOENT:
            raise RecusaD3("l0", "artefato_ausente") from None
        raise RecusaD3("l0", "artefato_ilegivel") from None
    try:
        antes = os.fstat(fd)
        if not stat.S_ISREG(antes.st_mode):
            raise RecusaD3("l0", "arquivo_nao_regular")
        resumo, total = hashlib.sha256(), 0
        while bloco := _ler_bloco(fd):
            resumo.update(bloco)
            total += len(bloco)
        depois = os.fstat(fd)
    except OSError:
        raise RecusaD3("l0", "artefato_ilegivel") from None
    finally:
        os.close(fd)
    marca = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
    if marca(antes) != marca(depois):
        raise RecusaD3("l0", "alterado_durante_leitura")
    if total != recibo["l0"]["bytes"]:
        raise RecusaD3("l0", "tamanho_divergente")
    if resumo.hexdigest() != recibo["l0"]["sha256"]:
        raise RecusaD3("l0", "sha256_divergente")


# --- recibo C2 -----------------------------------------------------------------------------


def conferir_observacoes(observacoes: Any, elo: str = "c2") -> None:
    """Condições de store e de servidor reportadas pelo contêiner (decisão 7, linhas Store e Servidor)."""
    _conferir_campos(observacoes, _CAMPOS_OBSERVACOES, elo)
    _conferir_condicoes(observacoes)


def _conferir_condicoes(o: Mapping[str, Any]) -> None:
    if o["recovery_required"] is not False:
        raise RecusaD3("store", "recuperacao_necessaria")
    if o["ultima_transacao"]["antes"] != o["ultima_transacao"]["depois"]:
        raise RecusaD3("store", "ultima_transacao_divergente")
    conferir_condicoes_do_servidor(o)


def conferir_condicoes_do_servidor(o: Mapping[str, Any]) -> None:
    """Linha Servidor da decisão 7. A fachada confere isto antes de coletar, com o servidor aberto."""
    if o["estado_acesso"] != {"status": "online", "acesso": "read-only"}:
        raise RecusaD3("servidor", "banco_nao_online_read_only")
    if o["privilegios_leitor"] != list(PRIVILEGIOS_LEITOR):
        raise RecusaD3("servidor", "privilegios_do_leitor")
    if o["sondagem_escrita"]["resultado"] != "recusada":
        raise RecusaD3("servidor", "sondagem_de_escrita_aceita")


def validar_recibo_c2(dados: bytes) -> dict:
    """Recibo C2 completo, canônico, sem relógio, host, identificador de contêiner nem caminho."""
    recibo = _carregar(dados, "c2")
    _conferir_campos(recibo, _CAMPOS_C2, "c2")
    _conferir_condicoes(recibo)
    if any(resultado != "ok" for resultado in recibo["verificacoes"].values()):
        raise RecusaD3("fachada", "verificacao_c1_c12")
    for texto in _textos(recibo):
        if _CAMINHO_ABSOLUTO.search(texto) or _URI_COM_USUARIO.search(texto):
            raise RecusaD3("c2", "recibo_com_caminho_absoluto")
        if _PARECE_RELOGIO.search(texto):
            raise RecusaD3("c2", "recibo_com_relogio")
    _canonico(recibo, dados, "c2")
    return recibo


def id_c2(dados: bytes) -> str:
    """`c2.id` do envelope: 67 caracteres, dentro do padrão de identificador do consumidor."""
    return "c2-" + sha256_bytes(bytes(dados))


# --- recibo operacional --------------------------------------------------------------------


def validar_recibo_operacional(dados: bytes) -> dict:
    recibo = _carregar(dados, "operacional")
    _conferir_campos(recibo, _CAMPOS_OPERACIONAL, "operacional")
    _canonico(recibo, dados, "operacional")
    return recibo


def serializar_recibo(recibo: Mapping[str, Any]) -> bytes:
    return serializar_json(dict(recibo))
