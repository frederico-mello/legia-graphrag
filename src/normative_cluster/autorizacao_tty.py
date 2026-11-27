"""Dois gates TTY internos; nao habilita CLI real nem autentica identidade humana.

Sem fonte implicita, callbacks de consentimento ou fabrica real padrao.
PTYs/testes nao sao consentimento para consultar uma origem real.
"""
from __future__ import annotations

import copy
import os
from pathlib import Path
from collections.abc import Mapping
import secrets
import select
import sys
import termios
import time
import unicodedata
from urllib.parse import urlsplit

from src.normative_cluster.congelamento import bloco_congelamento
from src.normative_cluster.diretorio import preparar_destino
from src.normative_cluster.fontes_leitura import carregar_configuracao
from src.normative_cluster.exportacao_operacional import _exportar_configuracao, ExportacaoOperacionalRecusada

PRAZO = 300


class AutorizacaoRecusada(ExportacaoOperacionalRecusada):
    def __init__(self, categoria='consentimento'):
        self.categoria = categoria
        self.falha_fechamento = False
        self.entrega_concluida = False
        ValueError.__init__(self, 'autorizacao_tty:' + categoria)


def _exigir(valor, categoria='consentimento'):
    if not valor:
        raise AutorizacaoRecusada(categoria) from None


def _seguro(valor):
    _exigir(type(valor) is str and bool(valor)
        and not any(unicodedata.category(c).startswith('C') for c in valor), 'configuracao')
    return valor


class _RelogioInvocacao:
    def __init__(self, inicio):
        self.inicio = inicio
        self.ultimo = inicio

    def conferir(self):
        agora = time.monotonic()
        _exigir(agora >= self.ultimo and 0 <= agora - self.inicio < PRAZO)
        self.ultimo = agora
        return PRAZO - (agora - self.inicio)


def _canais():
    return sys.stdin, sys.stderr


def _mesmo_terminal(entrada, saida):
    return os.ttyname(entrada.fileno()) == os.ttyname(saida.fileno())


def _linha(*, ocultar=False, inicio=None):
    entrada, saida = _canais()
    fd = entrada.fileno()
    atributos = termios.tcgetattr(fd)
    novos = copy.deepcopy(atributos)
    if ocultar:
        novos[3] &= ~(termios.ECHO | termios.ECHONL)
    relogio = inicio if isinstance(inicio, _RelogioInvocacao) else _RelogioInvocacao(inicio) if inicio is not None else None
    try:
        termios.tcsetattr(fd, termios.TCSANOW, novos)
        dados = bytearray()
        while True:
            if inicio is not None:
                restantes = relogio.conferir()
                prontos, _, _ = select.select([fd], [], [], restantes)
                relogio.conferir()
                _exigir(prontos)
            bloco = os.read(fd, 1)
            if relogio is not None:
                relogio.conferir()
            _exigir(bloco)
            if bloco == b'\n':
                break
            dados.extend(bloco)
            _exigir(len(dados) <= 4096)
        return bytes(dados).decode('utf-8', errors='strict')
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, atributos)
        if ocultar:
            saida.write('\n');saida.flush()


def _uri(cfg):
    for valor in (cfg.uri, cfg.banco, cfg.usuario):
        _seguro(valor)
    p = urlsplit(cfg.uri)
    esquemas = ('bolt', 'bolt+s', 'bolt+ssc', 'neo4j', 'neo4j+s', 'neo4j+ssc')
    _exigir(p.scheme in esquemas and p.hostname and not p.username and not p.password
             and not p.path and not p.fragment and not p.query, 'configuracao')
    _exigir(not any(c.isspace() for c in p.netloc) and '%' not in p.netloc
             and not p.netloc.endswith(':'), 'configuracao')
    host = _seguro(p.hostname)
    porta = p.port if p.port is not None else 7687
    _exigir(1 <= porta <= 65535, 'configuracao')
    tls = 'certificado-confiavel' if p.scheme.endswith('+s') else 'certificado-autossinado' if p.scheme.endswith('+ssc') else 'sem-TLS-explicito-no-esquema'
    routing = 'routing-do-driver' if p.scheme.startswith('neo4j') else 'direto'
    return p.scheme, host, porta, tls, routing


def _assinatura_destino(raiz, exec_id):
    destino = preparar_destino(raiz, exec_id)
    existentes = []
    for p in (destino, *destino.parents):
        try:
            i = p.lstat()
        except FileNotFoundError:
            continue
        existentes.append((str(p), i.st_dev, i.st_ino, i.st_mode, i.st_uid, i.st_gid))
    return destino, tuple(existentes)


class _AmbienteProcessualDeliberado(Mapping):
    """Nenhuma consulta ao ambiente ate o loader, depois do gate de leitura."""
    def __getitem__(self, chave):
        from src.normative_cluster.acesso import VARIAVEIS_LEITURA
        if chave not in VARIAVEIS_LEITURA.values():
            raise KeyError(chave)
        return os.environ[chave]

    def __iter__(self):
        from src.normative_cluster.acesso import VARIAVEIS_LEITURA
        return iter(VARIAVEIS_LEITURA.values())

    def __len__(self):
        return 4


def exportar_terminal(*, raiz, exec_id, modalidade, fabrica_driver, agora=None):
    """Entrada produtiva protegida; ambiente nao e lido antes do primeiro gate."""
    return exportar_interativo(raiz=raiz, exec_id=exec_id, modalidade=modalidade,
        fabrica_driver=fabrica_driver, agora=agora,
        ambiente=_AmbienteProcessualDeliberado() if modalidade == 'ambiente' else None)


def exportar_interativo(*, raiz, exec_id, modalidade, fabrica_driver, ambiente=None, agora=None):
    """Mecanismo interno, com configuracao retida e desafio de uso unico.

    Query parameters nao possuem allowlist definida neste contrato; recusados,
    nunca ocultados no resumo ou encaminhados como politica nova de routing.
    """
    fase = 'consentimento'
    try:
        entrada, saida = _canais()
        _exigir(entrada.isatty() and saida.isatty() and _mesmo_terminal(entrada, saida))
        _exigir(modalidade in ('ambiente', 'arquivo') and callable(fabrica_driver))
        raiz = Path(_seguro(str(raiz)))
        _seguro(exec_id)
        caminho = None
        if modalidade == 'arquivo':
            saida.write('Caminho da fonte (sem eco): ');saida.flush()
            caminho = _seguro(_linha(ocultar=True))
        saida.write('Fonte: ' + modalidade + '. Caminho retido sem exibicao. Digite LER FONTE: ')
        saida.flush()
        _exigir(_linha() == 'LER FONTE')
        fase = 'configuracao'
        cfg = carregar_configuracao(usar_ambiente=modalidade == 'ambiente',
            caminho_arquivo=caminho, ambiente=ambiente if modalidade == 'ambiente' else None)
        esquema, host, porta, tls, routing = _uri(cfg)
        fase = 'congelamento'
        regras = copy.deepcopy(bloco_congelamento())
        fase = 'destino'
        destino, assinatura = _assinatura_destino(raiz, exec_id)
        _seguro(str(destino))
        fase = 'consentimento'
        resumo = (f'Esquema: {esquema}; host: {host}; porta: {porta}; banco: {cfg.banco}; perfil: {cfg.usuario}\n'
            f'TLS: {tls}; routing: {routing}; fonte: {modalidade}; exec-id: {exec_id}; destino: {destino}\n'
            'Escopo: exportacao 1.3 somente leitura, sem AV, sorteio ou analise empirica.\n'
            f"Regras: {regras['regras']['versao']} {regras['regras']['sha256']}\n")
        retida = (cfg.uri, cfg.banco, cfg.usuario, cfg.senha)
        token = secrets.token_hex(16)
        _exigir(type(token) is str and len(token) == 32 and all(c in '0123456789abcdef' for c in token))
        saida.write(resumo + 'Digite CONFIRMAR ' + token + ' (300 segundos): ');saida.flush()
        relogio = _RelogioInvocacao(time.monotonic())
        _exigir(_linha(inicio=relogio) == 'CONFIRMAR ' + token)
        relogio.conferir()
        consumido = False
        def fabrica_confirmada(configuracao):
            nonlocal consumido
            _exigir(not consumido)
            relogio.conferir()
            _exigir(configuracao is cfg and (cfg.uri, cfg.banco, cfg.usuario, cfg.senha) == retida)
            _exigir(bloco_congelamento() == regras)
            _exigir(_assinatura_destino(raiz, exec_id) == (destino, assinatura))
            relogio.conferir()
            consumido = True
            return fabrica_driver(configuracao)
        fase = 'execucao'
        return _exportar_configuracao(cfg, raiz=raiz, exec_id=exec_id,
            fabrica_driver=fabrica_confirmada, agora=agora)
    except AutorizacaoRecusada:
        raise
    except ExportacaoOperacionalRecusada:
        raise
    except (KeyboardInterrupt, SystemExit, EOFError):
        raise AutorizacaoRecusada() from None
    except Exception:
        raise AutorizacaoRecusada(fase) from None
