"""Ensaio isolado da 0.6: nao emite, ativa ou altera referencias reais.

O chamador fixa a identidade de X antes da chamada. A conferencia e seu
registro sao uma etapa manual na integracao real; aqui sao apenas simulados
por um callback de fixture, nunca inferidos do documento ou do hash.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from pathlib import Path
import logging
import re
from tempfile import TemporaryDirectory
from typing import Callable, Iterator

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


def _estado(linhas: list[str], chave: str) -> str:
    cabecalho = None
    encontrados = []
    for linha in linhas:
        if not linha.strip().startswith("|"):
            cabecalho = None
            continue
        colunas = [_limpar(c) for c in linha.strip().strip("|").split("|")]
        if "Estado" in colunas:
            cabecalho = colunas if colunas.count("Estado") == 1 else None
        if colunas[0] == chave:
            if cabecalho is None or len(colunas) != len(cabecalho):
                raise EmissaoRecusada(f"{chave}: tabela invalida")
            encontrados.append(colunas[cabecalho.index("Estado")])
    if len(encontrados) != 1:
        raise EmissaoRecusada(f"{chave}: linha ausente ou duplicada")
    return encontrados[0]


def validar_condicoes(dados: bytes) -> None:
    """Le somente os estados canonicos do mesmo objeto X identificado."""
    try:
        texto = dados.decode("utf-8")
    except UnicodeDecodeError as erro:
        raise EmissaoRecusada("X nao e UTF-8") from erro
    quadro = _secao(texto, 1)
    for chave, esperado in (("0.1", "fechada"), ("(i)", "executado"), ("(ii)", "executado")):
        if _estado(quadro, chave) != esperado:
            raise EmissaoRecusada(f"{chave}: estado nao satisfeito")
    if not _estado(_secao(texto, 12), "D12").startswith("DECIDIDA"):
        raise EmissaoRecusada("D12: estado nao satisfeito")


@contextmanager
def ensaiar_emissao(
    arquivo_x: Path,
    sha256_esperado_x: str,
    commit_x: str,
    lexico: bytes,
    conferir_fixture: Callable[[bytes], None],
) -> Iterator[dict]:
    """Materializa somente em temporario proprio e remove a copia ao sair.

    O callback representa (2) apenas no ensaio: deve falhar se a conferencia
    simulada ou seu registro falhar. Nao comprova conferencia humana real.
    Nenhum destino pode ser fornecido e nenhuma constante ativa e alterada.
    """
    limpeza = ExitStack()
    erro_primario = None
    try:
        try:
            if not isinstance(sha256_esperado_x, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256_esperado_x):
                raise EmissaoRecusada("sha256 esperado de X invalido")
            if not isinstance(commit_x, str) or not re.fullmatch(r"[0-9a-f]{40}", commit_x):
                raise EmissaoRecusada("commit X deve ser SHA completo")
            dados = Path(arquivo_x).read_bytes()
            if sha256_bytes(dados) != sha256_esperado_x:
                raise EmissaoRecusada("identidade de X divergente")
            validar_condicoes(dados)
            conferir_fixture(dados)
            # O diretorio exclusivo pertence ao ensaio: nunca limpa copia preexistente.
            temporario = limpeza.enter_context(TemporaryDirectory(prefix="emissao-sintetica-"))
            copia = Path(temporario) / "regras_v2.md"
            with copia.open("xb") as saida:
                saida.write(dados)
            gravados = copia.read_bytes()
            if sha256_bytes(gravados) != sha256_esperado_x:
                raise EmissaoRecusada("sha256 gravado difere de X")
            relatorio = verificar_lexico(lexico, gravados.decode("utf-8"))
        except (OSError, ValueError) as erro:
            raise EmissaoRecusada(f"emissao sintetica recusada: {erro}") from erro
        yield {"sintetico": True, "ativa": False, "copia": copia,
               "commit_x": commit_x, "sha256": sha256_esperado_x,
               "lexico_sha256": relatorio.sha256}
    except BaseException as erro:
        erro_primario = erro
        raise
    finally:
        try:
            limpeza.close()
        except Exception as erro_limpeza:
            mensagem = "falha na limpeza da emissao sintetica"
            try:
                mensagem += f": {erro_limpeza}"
            except BaseException:
                pass
            if erro_primario is None:
                raise EmissaoRecusada(mensagem) from erro_limpeza
            try:
                BaseException.add_note(erro_primario, mensagem)
            except BaseException:
                pass
            try:
                logging.getLogger(__name__).error(mensagem, exc_info=True)
            except BaseException:
                # O diagnostico nao pode substituir a excecao em andamento.
                pass
