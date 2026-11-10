"""Congelamento da v1 de `regras.md` e da lista de stopwords efetiva (tarefa 0.2; regras.md §1, etapa (i)).

Fonte única dos valores congelados. Eles ficam guardados aqui, em constantes, e um teste confere cada
um contra o arquivo e a lista reais. O hash da v1 é o sha256 de `regras.md` integrado no commit 93dded6
(merge em 6915318, lote 7); o valor é o mesmo que o manifesto de toda execução registra até a v2 existir
(tarefa 0.6, etapa (iii)). O hash do léxico não é congelado aqui: ele entra na etapa (ii), tarefa 2.5.

Toda execução que grava manifesto chama `bloco_congelamento` antes de reservar o diretório de saída.
Divergência em `regras.md` ou nas stopwords recusa a execução com `CongelamentoDivergente`, e nada é gravado.
"""

from __future__ import annotations

from pathlib import Path

from src.normative_cluster.diretorio import sha256_bytes as _sha256
from src.normative_cluster.lexico import ARQUIVO_LEXICO
from src.normative_cluster.lexico_verificacao import bloco_lexico
from src.normative_cluster.stopwords import conteudo_stopwords_efetivas

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[2]
CAMINHO_REGRAS = RAIZ_REPOSITORIO / "openspec" / "changes" / "study-normative-text-communities" / "regras.md"

REGRAS_V1_SHA256 = "17ec4a86de28075c033bdb08e59f2cd6f9575e5a8f54b94f202b43c8c5dfe261"
STOPWORDS_EFETIVAS_SHA256 = "9be1ef71969d341eaf98c20d1addcbd94b1e239e696637501c18ecd052fdbe51"
STOPWORDS_EFETIVAS_QUANTIDADE = 189
COMMIT_CONGELAMENTO_REGRAS = "93dded6"


class CongelamentoDivergente(ValueError):
    """`regras.md` ou as stopwords efetivas não batem com o valor congelado. A execução é recusada."""


def ler_regras_v1(caminho: Path = CAMINHO_REGRAS) -> bytes:
    """Lê `regras.md` do repositório. Ausência do arquivo é recusa, e não passa por padrão."""
    try:
        return Path(caminho).read_bytes()
    except OSError as erro:
        raise CongelamentoDivergente(f"regras.md não encontrado para validar a v1 congelada: {erro.strerror}") from erro


def validar_regras_v1(dados: bytes) -> str:
    """Confere o conteúdo de `regras.md` com o hash da v1 e devolve o sha256 calculado."""
    digest = _sha256(dados)
    if digest != REGRAS_V1_SHA256:
        raise CongelamentoDivergente(
            f"regras.md diverge da v1 congelada: sha256 {digest} difere de {REGRAS_V1_SHA256} "
            f"(congelada no commit {COMMIT_CONGELAMENTO_REGRAS}). A execução foi recusada."
        )
    return digest


def validar_stopwords_efetivas(conteudo: bytes) -> str:
    """Confere o arquivo efetivo de stopwords (uma palavra por linha) com o hash congelado."""
    digest = _sha256(conteudo)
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

    Inclui o léxico verificado contra a seção 9 da v1 (etapa (ii), tarefa 2.5). Os três parâmetros existem
    para teste; sem eles, lê-se `regras.md`, a lista efetiva de `stopwords.py` e `lexico_busca.json`.
    """
    regras = regras_bytes if regras_bytes is not None else ler_regras_v1()
    stop = stopwords_bytes if stopwords_bytes is not None else conteudo_stopwords_efetivas()
    lexico = lexico_bytes if lexico_bytes is not None else ARQUIVO_LEXICO.read_bytes()
    digest_regras = validar_regras_v1(regras)
    digest_stop = validar_stopwords_efetivas(stop)
    bloco_lex = bloco_lexico(lexico, regras.decode("utf-8"))
    return {
        "regras": {
            "documento": "regras.md",
            "versao": "v1",
            "sha256": digest_regras,
            "congelada_em_commit": COMMIT_CONGELAMENTO_REGRAS,
            "validada": True,
        },
        "stopwords_efetivas": {
            "quantidade": STOPWORDS_EFETIVAS_QUANTIDADE,
            "sha256": digest_stop,
            "validada": True,
        },
        "lexico": bloco_lex,
    }
