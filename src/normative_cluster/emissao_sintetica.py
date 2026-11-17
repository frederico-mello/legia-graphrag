"""Ensaio isolado da 0.6: nao emite, ativa ou altera referencias reais.

O chamador fixa a identidade de X antes da chamada. A conferencia e seu
registro sao uma etapa manual na integracao real; aqui sao apenas simulados
por um callback de fixture, nunca inferidos do documento ou do hash.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import logging
from tempfile import TemporaryDirectory
from typing import Callable, Iterator

from src.normative_cluster.diretorio import sha256_bytes
from src.normative_cluster.lexico_verificacao import verificar_lexico


from src.normative_cluster.emissao import EmissaoRecusada, materializar, validar_condicoes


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
    erro_primario = None
    recibo = None
    temporario = None
    raiz = None
    try:
        try:
            temporario = TemporaryDirectory(prefix="emissao-sintetica-", dir="/tmp/opencode", delete=False)
            raiz = Path(temporario.__enter__())
            copia = raiz / "regras_v2.md"

            erro_callback = None

            def conferir(dados, identidade):
                nonlocal erro_callback
                if identidade.sha256 != sha256_esperado_x or identidade.commit != commit_x:
                    raise EmissaoRecusada("identidade da conferencia divergente")
                try:
                    conferir_fixture(dados)
                except (OSError, ValueError) as erro:
                    raise EmissaoRecusada("emissao recusada antes da criacao") from erro
                except Exception as erro:
                    erro_callback = erro
                    raise

            try:
                recibo = materializar(arquivo_x, sha256_esperado_x, commit_x, lexico,
                                      copia, conferir, raiz_prova=raiz,
                                      validar=validar_condicoes, verificar=verificar_lexico)
            except EmissaoRecusada as recusa:
                if (erro_callback is None or recusa.__cause__ is not erro_callback
                        or isinstance(erro_callback, (OSError, ValueError))):
                    raise
            # Fora do handler, a recusa nao se torna contexto artificial do original.
            if erro_callback is not None:
                raise erro_callback
        except EmissaoRecusada:
            raise
        except (OSError, ValueError) as erro:
            raise EmissaoRecusada(f"emissao sintetica recusada: {erro}") from erro
        yield {"sintetico": True, "ativa": False, "copia": recibo.copia,
               "commit_x": commit_x, "sha256": sha256_esperado_x,
               "lexico_sha256": recibo.sha256_lexico}
    except BaseException as erro:
        erro_primario = erro
        raise
    finally:
        if raiz is not None:
            try:
                if recibo is not None:
                    try:
                        atual = recibo.copia.lstat()
                    except FileNotFoundError:
                        atual = None
                    if atual is not None:
                        if recibo._identidade_arquivo is None or (atual.st_dev, atual.st_ino) != recibo._identidade_arquivo:
                            raise OSError("copia substituida; propriedade incerta")
                        recibo.copia.unlink()
                try:
                    raiz.rmdir()
                except FileNotFoundError:
                    pass
                temporario.__exit__(None, None, None)
            except BaseException as erro_limpeza:
                mensagem = f"falha na limpeza da emissao sintetica; possivel residuo em {raiz}"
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
                    pass
