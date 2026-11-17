"""Leitura nao ativante das precondicoes dos bytes preparados para emissao."""
import re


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
    quadro = _tabela(texto.splitlines(), "Elo")
    for chave, esperado in (("0.1", "fechada"), ("(i)", "executado"), ("(ii)", "executado")):
        if _estado(quadro, chave) != esperado:
            raise EmissaoRecusada(f"{chave}: estado nao satisfeito")
    if not _estado(_tabela(_secao(texto, 12), "ID"), "D12", "ID").startswith("DECIDIDA"):
        raise EmissaoRecusada("D12: estado nao satisfeito")
