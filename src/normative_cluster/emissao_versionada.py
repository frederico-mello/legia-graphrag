"""Mecanismo 0.6 fechado; materializa, mas nunca ativa ou executa Git.

Registro/hash verificam declaracoes observaveis, nao o ato manual ou sua
autorizacao. Requer diretorio confiavel sem escritor hostil concorrente.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import hashlib
import os
import re
import stat

from src.normative_cluster import congelamento as cg
from src.normative_cluster.emissao import validar_condicoes, EmissaoRecusada
from src.normative_cluster.lexico_verificacao import bloco_lexico

CAMINHO_X = 'openspec/changes/study-normative-text-communities/regras.md'
INICIO_REGISTRO = '**Registro da seleção formal de X e da conferência repetida para a 0.6 (17/11/2026).**'
RESULTADOS = {f'D{i}': 'conforme, mesmo resultado' for i in range(1, 14)}
RESULTADOS.update(D6='conforme, mesmo resultado histórico, registrada como resolvida; política atual distinta explicitada',
    D8='conforme, mesmo resultado, fora da lista de confirmação da 0.1',
    D10='conforme ao estado aberto registrado, mesmo resultado')


class EmissaoVersionadaRecusada(ValueError):
    """Recusa fechada; mensagem sem caminho ou conteudo documental."""


def _exigir(condicao, categoria):
    if not condicao:
        raise EmissaoVersionadaRecusada('emissao_versionada:' + categoria) from None


def _hash(dados):
    return hashlib.sha256(dados).hexdigest()


@dataclass(frozen=True)
class IdentidadeX:
    commit: str
    caminho: str
    blob: str
    sha256: str


@dataclass(frozen=True)
class ReciboVersionado:
    identidade: IdentidadeX
    copia: Path
    sha256_copia: str
    sha256_lexico: str
    sha256_registro: str
    inode: tuple[int, int]
    ativa: bool = False


def _destino():
    return Path(__file__).resolve().parent / 'congelado' / 'regras_v2.md'


def _identidade(dados, identidade):
    _exigir(type(identidade) is IdentidadeX, 'identidade')
    _exigir(all(type(v) is str and re.fullmatch(r'[0-9a-f]{40}', v)
                 for v in (identidade.commit, identidade.blob)), 'identidade')
    _exigir(identidade.caminho == CAMINHO_X and type(identidade.sha256) is str
             and re.fullmatch(r'[0-9a-f]{64}', identidade.sha256), 'identidade')
    _exigir(_hash(dados) == identidade.sha256, 'hash_x')
    blob = hashlib.sha1(b'blob ' + str(len(dados)).encode('ascii') + b'\0' + dados).hexdigest()
    _exigir(blob == identidade.blob, 'blob_x')


def _utc(valor):
    _exigir(type(valor) is str and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', valor), 'data')
    try:
        return datetime.strptime(valor, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        raise EmissaoVersionadaRecusada('emissao_versionada:data') from None


def _registro(dados, identidade, vivo, esperado):
    _exigir(type(vivo) is bytes and type(esperado) is str and _hash(vivo) == esperado, 'registro_hash')
    try:
        texto = vivo.decode('utf-8')
        x = dados.decode('utf-8')
    except UnicodeDecodeError:
        raise EmissaoVersionadaRecusada('emissao_versionada:registro') from None
    _exigir(texto.count(INICIO_REGISTRO) == 1 and INICIO_REGISTRO not in x, 'registro')
    inicio = texto.index(INICIO_REGISTRO)
    fim = texto.find('## 13. Fora do primeiro marco', inicio)
    _exigir(fim > inicio, 'registro')
    # Secao unica e bloco externo a X: nenhuma outra alteracao do vivo e tolerada.
    secoes = list(re.finditer(r'^## (\d+)\. .*$', texto, re.M))
    anteriores = [s for s in secoes if s.start() < inicio]
    _exigir(len([s for s in secoes if s.group(1) == '12']) == 1
             and anteriores and anteriores[-1].group(1) == '12', 'registro_secao')
    _exigir((texto[:inicio] + texto[fim:]).encode('utf-8') == dados, 'registro_fora_x')
    bloco = texto[inicio:fim]
    for rotulo, valor in (('Commit X', identidade.commit), ('Caminho no commit', identidade.caminho),
                           ('Blob Git', identidade.blob), ('SHA-256 dos bytes do blob, calculado externamente', identidade.sha256)):
        linha = f'- {rotulo}: `{valor}`.'
        _exigir(bloco.count(linha) == 1, 'registro_identidade')
    datas = re.findall(r'Data/hora da conclusão e registro: `([^`]+)` \(America/Sao_Paulo\), `([^`]+)` \(UTC\)', bloco)
    _exigir(len(datas) == 1, 'registro_data')
    try:
        local = datetime.fromisoformat(datas[0][0])
        utc = _utc(datas[0][1])
        _exigir(local.tzinfo is not None and local == utc
                 and local.isoformat() == utc.astimezone(ZoneInfo('America/Sao_Paulo')).isoformat(), 'registro_data')
    except ValueError:
        raise EmissaoVersionadaRecusada('emissao_versionada:registro_data') from None
    exigidos = ('Executor: implementação local, sob autorização humana explícita retransmitida pelo coordenador',
        'Versão conferida: **bytes finais preparados para v2, ainda não emitida nem ativa**',
        '**Conferência final manual item a item sobre esses bytes imutáveis:**',
        '**F0.2/F0.3 e condições documentais.**',
        'conforme em 13 de 13 decisões, com os mesmos resultados F0.1',
        'D6 opção 3, registrada separadamente em X', 'N=0 implica nenhum ajuste;',
        'todo `U_corpus` inicial auditado', 'avalia zeros pelo analyzer antes do único ajuste',
        'N dos sobreviventes não zero', '`U_cmp` final sem refit',
        'Detecção Git cobre somente marcadores ancestrais visíveis',
        'não libera D6/DI/AV/D10', 'Não há novo commit, publicação ou autorização de conexão neste ato.')
    _exigir(all(t in bloco for t in exigidos), 'registro_declaracoes')
    linhas = re.findall(r'^\| (D\d+) \| (.*?) \| ([^|]+) \|$', bloco, re.M)
    _exigir(len(linhas) == 13 and len({l[0] for l in linhas}) == 13, 'registro_decisoes')
    _exigir({i: resultado for i, _, resultado in linhas} == RESULTADOS
             and all(conteudo.strip() for _, conteudo, _ in linhas), 'registro_resultados')
    return utc


def _ler_fd(fd):
    os.lseek(fd, 0, os.SEEK_SET)
    blocos = []
    while True:
        dados = os.read(fd, 65536)
        if not dados:
            return b''.join(blocos)
        blocos.append(dados)


def _diretorio(caminho):
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for componente in caminho.parts[1:]:
            novo = os.open(componente, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            anterior, fd = fd, novo
            os.close(anterior)
        return fd
    except BaseException:
        os.close(fd)
        raise


def _ler_origem(caminho):
    fd = os.open(caminho, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        antes = os.fstat(fd)
        _exigir(stat.S_ISREG(antes.st_mode), 'origem')
        dados = _ler_fd(fd)
        depois = os.fstat(fd)
        assinatura = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        _exigir(assinatura(antes) == assinatura(depois), 'origem_alterada')
        return dados
    finally:
        os.close(fd)


def _lexico(dados):
    return bloco_lexico(cg.ler_lexico(), dados.decode('utf-8'), versao_regras='v2')


def materializar_versionada(arquivo_x, identidade, registro_vivo, sha256_registro):
    """Entrada real fechada; sem callbacks/destino arbitrario e sem ativacao."""
    pai = fd = None
    criado = None
    destino = _destino()
    try:
        dados = _ler_origem(arquivo_x)
        _identidade(dados, identidade)
        validar_condicoes(dados)
        _registro(dados, identidade, registro_vivo, sha256_registro)
        _exigir(not any(hasattr(cg, n) for n in cg.CAMPOS_ATIVACAO_V2), 'ja_referenciada')
        pai = _diretorio(destino.parent)
        fd = os.open(destino.name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=pai)
        info = os.fstat(fd)
        criado = (info.st_dev, info.st_ino)
        _exigir(stat.S_ISREG(info.st_mode), 'copia')
        pos = 0
        while pos < len(dados):
            n = os.write(fd, dados[pos:])
            _exigir(n > 0, 'escrita')
            pos += n
        copia = _ler_fd(fd)
        _exigir(_hash(copia) == identidade.sha256, 'hash_copia')
        lexico = _lexico(copia)
        atual = os.stat(destino.name, dir_fd=pai, follow_symlinks=False)
        _exigir((atual.st_dev, atual.st_ino) == criado, 'copia_substituida')
        fechar, fd = fd, None
        os.close(fechar)
        fechar, pai = pai, None
        os.close(fechar)
        return ReciboVersionado(identidade, destino, _hash(copia), lexico['sha256'], sha256_registro, criado)
    except BaseException as erro:
        if criado is None and fd is not None:
            try:
                info = os.fstat(fd)
                criado = (info.st_dev, info.st_ino)
            except BaseException:
                erro.add_note('emissao_versionada:residuo_identidade_indeterminada')
        if criado is not None:
            try:
                atual = destino.lstat()
                _exigir((atual.st_dev, atual.st_ino) == criado, 'limpeza_propriedade')
                destino.unlink()
            except FileNotFoundError:
                pass
            except BaseException:
                erro.add_note('emissao_versionada:residuo_propriedade_ou_limpeza')
        for aberto in (fd, pai):
            if aberto is not None:
                try:
                    os.close(aberto)
                except BaseException:
                    erro.add_note('emissao_versionada:falha_fechamento')
        if isinstance(erro, EmissaoVersionadaRecusada):
            raise
        if isinstance(erro, Exception):
            recusa = EmissaoVersionadaRecusada('emissao_versionada:falha')
            for nota in getattr(erro, '__notes__', ()):
                recusa.add_note(nota)
            raise recusa from erro
        raise


def preparar_ativacao(recibo, registro_vivo, sha256_registro, emitida_em_utc):
    """Somente metadados verificados; nao grava constantes, quadros ou manifesto."""
    try:
        _exigir(type(recibo) is ReciboVersionado and recibo.ativa is False and recibo.copia == _destino(), 'recibo')
        _exigir(type(recibo.inode) is tuple and len(recibo.inode) == 2
                 and all(type(n) is int for n in recibo.inode), 'recibo')
        dados = _ler_origem(recibo.copia)
        _identidade(dados, recibo.identidade)
        validar_condicoes(dados)
        _registro(dados, recibo.identidade, registro_vivo, sha256_registro)
        instante = _utc(emitida_em_utc)
        _exigir(instante >= _registro(dados, recibo.identidade, registro_vivo, sha256_registro), 'data')
        info = recibo.copia.lstat()
        _exigir((info.st_dev, info.st_ino) == recibo.inode and recibo.sha256_copia == _hash(dados)
                 and recibo.sha256_registro == sha256_registro, 'recibo')
        lexico = _lexico(dados)
        _exigir(recibo.sha256_lexico == lexico['sha256'], 'recibo')
        _exigir(not any(hasattr(cg, n) for n in cg.CAMPOS_ATIVACAO_V2), 'ja_referenciada')
        return dict(versao='v2', sha256=recibo.identidade.sha256, emitida_em_utc=emitida_em_utc,
                    congelada_em_commit=recibo.identidade.commit,
                    copia='src/normative_cluster/congelado/regras_v2.md')
    except EmissaoVersionadaRecusada:
        raise
    except (OSError, ValueError) as erro:
        raise EmissaoVersionadaRecusada('emissao_versionada:ativacao_recusada') from erro
