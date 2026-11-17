"""Leitura nao ativante das precondicoes dos bytes preparados para emissao."""
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
import re

from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.lexico_verificacao import verificar_lexico


class EmissaoRecusada(ValueError):
    """Bloqueio explicito do ensaio, sem ativacao ou sucesso parcial."""


def _limpar(valor: str) -> str:
    return valor.replace("**", "").strip()


def _secao(texto: str, numero: int) -> list[str]:
    linhas = texto.splitlines()
    inicios = [i for i, linha in enumerate(linhas) if linha.startswith(f"## {numero}. ")]
    if len(inicios) != 1:
        raise EmissaoRecusada(f"secao {numero} ausente ou duplicada")
    inicio = inicios[0] + 1
    fim = next((i for i in range(inicio, len(linhas)) if linhas[i].startswith("## ")), len(linhas))
    return linhas[inicio:fim]


def _colunas(linha: str) -> list[str]:
    linha = linha.strip()
    linha = linha.removeprefix("|").removesuffix("|")
    return [_limpar(c) for c in linha.split("|")]


def _tabela(linhas: list[str], chave: str) -> tuple[list[str], list[list[str]]]:
    candidatas = []
    for i in range(len(linhas) - 1):
        if not linhas[i].strip().startswith("|") or not linhas[i + 1].strip().startswith("|"):
            continue
        cabecalho = _colunas(linhas[i])
        separador = _colunas(linhas[i + 1])
        if len(cabecalho) != len(separador) or not all(re.fullmatch(r":?-{3,}:?", c) for c in separador):
            continue
        if chave not in cabecalho or "Estado" not in cabecalho:
            continue
        if cabecalho.count(chave) != 1 or cabecalho.count("Estado") != 1:
            raise EmissaoRecusada("coluna obrigatoria duplicada")
        dados = []
        for linha in linhas[i + 2:]:
            if not linha.strip().startswith("|"):
                break
            dados.append(_colunas(linha))
        candidatas.append((cabecalho, dados))
    if len(candidatas) != 1:
        raise EmissaoRecusada("tabela ausente ou ambigua")
    return candidatas[0]


def _estado(tabela: tuple[list[str], list[list[str]]], chave: str, coluna: str = "Elo") -> str:
    cabecalho, linhas = tabela
    indice = cabecalho.index(coluna)
    encontrados = [linha for linha in linhas if len(linha) > indice and linha[indice] == chave]
    if len(encontrados) != 1:
        raise EmissaoRecusada(f"{chave}: linha ausente ou duplicada")
    if len(encontrados[0]) != len(cabecalho):
        raise EmissaoRecusada(f"{chave}: tabela invalida")
    return encontrados[0][cabecalho.index("Estado")]


def validar_condicoes(dados: bytes) -> None:
    """Le somente os estados canonicos do mesmo objeto X identificado."""
    try:
        texto = dados.decode("utf-8")
    except UnicodeDecodeError as erro:
        raise EmissaoRecusada("X nao e UTF-8") from erro
    linhas = texto.splitlines()
    fronteira = next((i for i, linha in enumerate(linhas)
                      if re.match(r"^## [0-9]+\. .+", linha)), None)
    if fronteira is None:
        raise EmissaoRecusada("fronteira do preambulo ausente")
    # A unicidade global impede uma fonte concorrente fora do preambulo.
    _tabela(linhas, "Elo")
    quadro = _tabela(linhas[:fronteira], "Elo")
    for chave, esperado in (("0.1", "fechada"), ("(i)", "executado"), ("(ii)", "executado")):
        if _estado(quadro, chave) != esperado:
            raise EmissaoRecusada(f"{chave}: estado nao satisfeito")
    if not _estado(_tabela(_secao(texto, 12), "ID"), "D12", "ID").startswith("DECIDIDA"):
        raise EmissaoRecusada("D12: estado nao satisfeito")


@dataclass(frozen=True)
class Identidade:
    sha256: str
    commit: str


@dataclass(frozen=True)
class Recibo:
    identidade: Identidade
    copia: Path
    sha256_copia: str
    sha256_lexico: str
    ativa: bool = False
    rotulo: str = "NAO ATIVADA"
    _identidade_arquivo: tuple[int, int] | None = field(default=None, repr=False, kw_only=True)


def _diagnosticar(erro, mensagem, falha):
    try:
        mensagem += f': {falha}'
    except BaseException:
        pass
    try:
        BaseException.add_note(erro, mensagem)
    except BaseException:
        pass
    try:
        logging.getLogger(__name__).error(mensagem, exc_info=True)
    except BaseException:
        pass


def materializar(arquivo_x, sha256_esperado_x, commit_x, lexico, destino, conferir, *,
                 raiz_prova, validar=validar_condicoes, verificar=verificar_lexico):
    """Prepara uma copia nao ativada, conservando a identidade conferida de X.

    O chamador fornece raiz de prova confiavel sob /tmp/opencode. Aliases
    internos estaveis podem ser aceitos apos resolucao; escapes sao recusados.
    Nao autentica propriedade da raiz nem resiste a corrida hostil: exige
    diretorio descartavel sem mutacao hostil concorrente.
    """
    if not isinstance(sha256_esperado_x, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256_esperado_x):
        raise EmissaoRecusada("sha256 esperado de X invalido")
    if not isinstance(commit_x, str) or not re.fullmatch(r"[0-9a-f]{40}", commit_x):
        raise EmissaoRecusada("commit X invalido")
    arquivo_x, destino = Path(arquivo_x), Path(destino)
    try:
        dados = arquivo_x.read_bytes()
        if sha256_bytes(dados) != sha256_esperado_x:
            raise EmissaoRecusada("identidade de X divergente")
        identidade = Identidade(sha256_esperado_x, commit_x)
        validar(dados)
        if conferir is None:
            raise EmissaoRecusada("conferencia obrigatoria ausente")
        conferir(dados, identidade)
        destino_real = destino.resolve()
        if destino_real == arquivo_x.resolve():
            raise EmissaoRecusada("destino equivalente a X")
        raiz = Path(__file__).resolve().parents[2]
        if destino_real.is_relative_to(raiz):
            raise EmissaoRecusada("destino em caminho versionado")
        raiz_prova = Path(raiz_prova).resolve(strict=True)
        base_prova = Path('/tmp/opencode').resolve(strict=True)
        if (not raiz_prova.is_dir() or raiz_prova == base_prova
                or not raiz_prova.is_relative_to(base_prova)):
            raise EmissaoRecusada("raiz de prova invalida")
        if destino_real == raiz_prova or not destino_real.is_relative_to(raiz_prova):
            raise EmissaoRecusada("destino fora da raiz de prova")
        fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except EmissaoRecusada:
        raise
    except Exception as erro:
        raise EmissaoRecusada("emissao recusada antes da criacao") from erro

    # O descritor permanece aberto ate a decisao de limpeza, inclusive se
    # a primeira coleta de identidade falhar. Nao ha unlink atomico por inode
    # em POSIX: exige-se diretorio descartavel sem mutacao hostil concorrente.
    try:
        criado = os.fstat(fd)
        with os.fdopen(fd, "wb", closefd=False) as saida:
            saida.write(dados)
        gravados = destino.read_bytes()
        digest = sha256_bytes(gravados)
        if digest != sha256_esperado_x:
            raise EmissaoRecusada("sha256 gravado difere de X")
        verificar(lexico, gravados.decode("utf-8"))
        atual = destino.lstat()
        if (atual.st_dev, atual.st_ino) != (criado.st_dev, criado.st_ino):
            raise EmissaoRecusada("destino substituido; propriedade nao comprovada")
        recibo = Recibo(identidade, destino, digest, sha256_bytes(lexico),
                        _identidade_arquivo=(criado.st_dev, criado.st_ino))
    except BaseException as erro:
        if not isinstance(erro, EmissaoRecusada) and isinstance(erro, Exception):
            recusa = EmissaoRecusada("emissao recusada apos criacao")
            recusa.__cause__ = erro
        else:
            recusa = erro
        try:
            try:
                atual = destino.lstat()
            except FileNotFoundError:
                atual = None
            if atual is not None:
                criado = os.fstat(fd)
                if (atual.st_dev, atual.st_ino) != (criado.st_dev, criado.st_ino):
                    raise OSError("destino substituido; propriedade nao comprovada")
                destino.unlink()
        except BaseException as falha:
            _diagnosticar(recusa, f"falha de limpeza; possivel residuo em {destino}; propriedade incerta", falha)
        try:
            os.close(fd)
        except BaseException as falha:
            _diagnosticar(recusa, 'falha de fechamento; estado do descritor incerto', falha)
        raise recusa
    try:
        os.close(fd)
    except BaseException as falha:
        recusa = EmissaoRecusada('emissao recusada: falha de fechamento')
        recusa.__cause__ = falha
        try:
            try:
                atual = destino.lstat()
            except FileNotFoundError:
                atual = None
            if atual is not None:
                if (atual.st_dev, atual.st_ino) != (criado.st_dev, criado.st_ino):
                    raise OSError('destino substituido; propriedade nao comprovada')
                destino.unlink()
        except BaseException as limpeza:
            _diagnosticar(recusa, f'falha de limpeza; possivel residuo em {destino}; propriedade incerta', limpeza)
        raise recusa
    return recibo
