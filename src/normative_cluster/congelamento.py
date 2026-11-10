"""Congelamento da v1 de `regras.md` e da lista de stopwords efetiva (tarefa 0.2; regras.md §1, etapa (i)).

A guarda valida a **cópia versionada** `congelado/regras_v1.md`, com os bytes exatos de `93dded6`, e não o
documento vivo em `openspec/changes/`. Assim, editar ou arquivar (Archive) o documento vivo não altera o resultado.
O caminho é resolvido a partir deste módulo, não do diretório corrente, e nenhuma etapa usa Git em execução.

Fonte única dos valores congelados. Eles ficam guardados aqui, em constantes, e um teste confere cada
um contra a cópia e a lista reais. O hash da v1 é o sha256 da cópia, igual ao de `93dded6`; o valor é o que
o manifesto de toda execução registra até a v2 existir (tarefa 0.6, etapa (iii)). O hash do léxico entra na
etapa (ii), tarefa 2.5b, verificado contra a tabela da seção 9 desta mesma cópia.

Toda execução que grava manifesto chama `bloco_congelamento` antes de reservar o diretório de saída.
Divergência na cópia ou nas stopwords recusa a execução com `CongelamentoDivergente`, e nada é gravado.
"""

from __future__ import annotations

from pathlib import Path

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
    regras = regras_bytes if regras_bytes is not None else ler_regras_v1()
    stop = stopwords_bytes if stopwords_bytes is not None else conteudo_stopwords_efetivas()
    lexico = lexico_bytes if lexico_bytes is not None else ler_lexico()
    digest_regras = validar_regras_v1(regras)
    digest_stop = validar_stopwords_efetivas(stop)
    bloco_lex = bloco_lexico(lexico, regras.decode("utf-8"))
    return {
        "regras": {
            "documento": "regras.md",
            "versao": "v1",
            "copia": COPIA_REGRAS_V1_NO_REPOSITORIO,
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
