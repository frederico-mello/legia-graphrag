"""Primitivas internas D6; sem ambiente implicito, driver ou habilitacao real.

Detecta somente marcadores Git visiveis nos ancestrais. Vinculos externos
sem marcadores e ancestrais confiaveis sao responsabilidade do operador.
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from contextlib import ExitStack
from collections.abc import Mapping

from src.normative_cluster.acesso import VARIAVEIS_LEITURA, ErroAcesso, configuracao_a_partir_do_ambiente

LIMITE_BYTES = 64 * 1024
CHAVES = tuple(VARIAVEIS_LEITURA.values())


class FonteLeituraRecusada(ValueError):
    """Diagnostico fechado; nunca inclui caminhos, valores ou erros de parser."""


def _recusar(categoria):
    raise FonteLeituraRecusada('fonte_leitura:' + categoria) from None


def selecionar_fonte(*, usar_ambiente: bool, caminho_arquivo, ambiente: Mapping | None = None) -> str:
    """Valida exclusividade antes de consultar qualquer fonte."""
    if type(usar_ambiente) is not bool:
        _recusar('selecao')
    arquivo = caminho_arquivo is not None
    if usar_ambiente == arquivo:
        _recusar('selecao')
    return 'ambiente' if usar_ambiente else 'arquivo'


def copiar_ambiente(ambiente: Mapping[str, str]) -> dict[str, str]:
    """Consulta apenas nomes de leitura no Mapping deliberadamente fornecido."""
    if not isinstance(ambiente, Mapping):
        _recusar('formato')
    dados = {}
    for chave in CHAVES:
        try:
            valor = ambiente[chave]
        except KeyError:
            _recusar('formato')
        if type(valor) is not str or not valor:
            _recusar('formato')
        dados[chave] = valor
    return dados


def _pares(pares):
    dados = {}
    for chave, valor in pares:
        if chave in dados:
            _recusar('formato')
        dados[chave] = valor
    return dados


def _constante(_):
    _recusar('formato')


def _inteiro(token):
    try:
        return int(token)
    except ValueError:
        _recusar('formato')


def analisar_arquivo(dados: bytes) -> dict[str, str]:
    """Analisa bytes ja retidos; nao abre caminho nem expande valores."""
    if type(dados) is not bytes:
        _recusar('formato')
    if len(dados) > LIMITE_BYTES:
        _recusar('tamanho')
    try:
        obj = json.loads(dados.decode('utf-8'), object_pairs_hook=_pares,
                         parse_constant=_constante, parse_int=_inteiro)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        _recusar('formato')
    if type(obj) is not dict or set(obj) != set(CHAVES):
        _recusar('formato')
    return copiar_ambiente(obj)


def _inspecionar(fd, nome):
    try:
        return os.stat(nome, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def _recusar_git(fd):
    if _inspecionar(fd, '.git') is not None:
        _recusar('repositorio')
    head = _inspecionar(fd, 'HEAD')
    objetos = _inspecionar(fd, 'objects')
    refs = _inspecionar(fd, 'refs')
    packed = _inspecionar(fd, 'packed-refs')
    # Recusa conservadora por estrutura visivel; nao le configuracao Git.
    if head is not None and objetos is not None and (refs is not None or packed is not None):
        _recusar('repositorio')


def _identidade(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _proteger(info, diretorio=False):
    tipo = stat.S_ISDIR if diretorio else stat.S_ISREG
    modo = 0o700 if diretorio else 0o600
    if not tipo(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != modo:
        _recusar('protecao')


def ler_arquivo(caminho) -> bytes:
    """Le arquivo privado por descritores; sem corrigir permissoes ou seguir links.

    Nao prova ausencia de repositorio configurado externamente, ACLs, hardlinks,
    captura por root ou troca hostil completa. Nunca abre conteudo de marcadores.
    """
    if not isinstance(caminho, (str, Path)):
        _recusar('caminho')
    texto = str(caminho)
    partes = texto.split('/')
    if not texto.startswith('/') or '\x00' in texto or any(p in ('.', '..') for p in partes):
        _recusar('caminho')
    componentes = [p for p in partes if p]
    if not componentes:
        _recusar('caminho')
    if '.git' in componentes:
        _recusar('repositorio')
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        with ExitStack() as pilha:
            fd = os.open('/', flags_dir)
            pilha.callback(os.close, fd)
            cadeia = []
            for nome in componentes[:-1]:
                _recusar_git(fd)
                observado = os.stat(nome, dir_fd=fd, follow_symlinks=False)
                if not stat.S_ISDIR(observado.st_mode):
                    _recusar('caminho')
                filho = os.open(nome, flags_dir, dir_fd=fd)
                pilha.callback(os.close, filho)
                info = os.fstat(filho)
                if (info.st_dev, info.st_ino) != (observado.st_dev, observado.st_ino):
                    _recusar('alterado')
                cadeia.append((fd, nome, filho, info.st_dev, info.st_ino))
                fd = filho
            _recusar_git(fd)
            _proteger(os.fstat(fd), diretorio=True)
            nome = componentes[-1]
            observado = os.stat(nome, dir_fd=fd, follow_symlinks=False)
            _proteger(observado)
            conteudo = os.open(nome, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            pilha.callback(os.close, conteudo)
            antes = os.fstat(conteudo)
            _proteger(antes)
            if _identidade(antes) != _identidade(observado):
                _recusar('alterado')
            if antes.st_size > LIMITE_BYTES:
                _recusar('tamanho')
            retidos = bytearray()
            while len(retidos) <= LIMITE_BYTES:
                bloco = os.read(conteudo, min(8192, LIMITE_BYTES + 1 - len(retidos)))
                if not bloco:
                    break
                retidos.extend(bloco)
            if len(retidos) > LIMITE_BYTES:
                _recusar('tamanho')
            if _identidade(os.fstat(conteudo)) != _identidade(antes):
                _recusar('alterado')
            atual = os.stat(nome, dir_fd=fd, follow_symlinks=False)
            if _identidade(atual) != _identidade(antes) or len(retidos) != antes.st_size:
                _recusar('alterado')
            _proteger(os.fstat(fd), diretorio=True)
            for pai, componente, filho, dispositivo, inode in cadeia:
                _recusar_git(pai)
                atual = os.stat(componente, dir_fd=pai, follow_symlinks=False)
                if not stat.S_ISDIR(atual.st_mode) or (atual.st_dev, atual.st_ino) != (dispositivo, inode):
                    _recusar('alterado')
                _recusar_git(filho)
            return bytes(retidos)
    except OSError:
        _recusar('io')


def carregar_configuracao(*, usar_ambiente=False, caminho_arquivo=None, ambiente=None):
    """Orquestra fonte unica e API Mapping; nunca cria driver ou le os.environ."""
    fonte = selecionar_fonte(usar_ambiente=usar_ambiente, caminho_arquivo=caminho_arquivo)
    dados = copiar_ambiente(ambiente) if fonte == 'ambiente' else analisar_arquivo(ler_arquivo(caminho_arquivo))
    try:
        return configuracao_a_partir_do_ambiente(dados)
    except (ErroAcesso, ValueError, TypeError):
        _recusar('configuracao')
