"""Máscara de menções de alteração/revogação para a vetorização mascarada (tarefa 8.1; H1.2, rival (d)).

Definição operacional `mascara-v1`, fixada em código e fixtures antes de qualquer dado D3 (pré-registro, seção 3,
refinamentos de 2026-11-29). Ela é a constante `DEFINICAO`; o SHA-256 da sua serialização canônica é
`MASCARA_SHA256`, conferido a cada uso e gravado no manifesto do Estágio 1. Mudar a definição exige nova versão,
novo hash e registro de desvio.

O que a máscara remove, em cada **campo original** de busca (`janelas.campos_da_norma`: `full_text`, ou cada chunk)
de **todo** documento de `U_corpus`:

1. **Janelas do detector.** Toda janela de sentença para a qual `pares.entradas_da_busca` (isto é,
   `tabela.avaliar_campo`, regras congeladas v2, sem alteração) registra ao menos uma entrada `(janela, tipo)`, com
   tipo `REVOGA` ou `ALTERA`. Vale qualquer voz (ativa, passiva, ambígua, não coberta ou fora da tabela), qualquer
   desfecho (par, abstenção ou recusa, inclusive `forma_partida`) e qualquer motivo: aceitas ou não como evidência.
   Este módulo não detecta nada; recebe as entradas já produzidas pelo detector do estudo.
2. **Resíduos de âncora associados.** Um trecho de âncora é removido inteiro **somente** quando compartilha ao menos
   um caractere com uma janela removida do mesmo campo. Âncora, aqui, é uma de três formas fechadas: elemento HTML
   `<a ...>...</a>` completo, link Markdown `[texto](destino)` ou URL solta (`http://`, `https://` ou `www.`).
   Não é limpeza geral de HTML: âncoras sem sobreposição com janela removida, outras marcas e tags órfãs ficam.

Cada trecho removido maximal (janelas e âncoras contíguas ou sobrepostas viram um trecho só) é trocado por **um**
espaço, para que a remoção não funda tokens vizinhos. O restante do campo fica intacto, caractere a caractere. O
documento mascarado é a junção dos campos mascarados com um espaço, na ordem de `campos_da_norma`, a mesma de
`texto.selecionar_texto`; sem nenhuma remoção, o documento mascarado é idêntico ao texto vetorizado sem máscara.

Os verbos só de busca do léxico (`tipo_sugerido` nulo) não geram entrada no detector e por isso não são mascarados.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from src.normative_cluster.congelamento import REGRAS_V2_SHA256
from src.normative_cluster.diretorio import serializar_json, sha256_bytes
from src.normative_cluster.janelas import campos_da_norma
from src.normative_cluster.lexico import LEXICO_SHA256
from src.normative_cluster.tabela import TIPOS_OPERACAO

VERSAO = "mascara-v1"
SUBSTITUTO = " "
JUNCAO_DE_CAMPOS = " "
ORIGEM_JANELA = "janela_do_detector"

# Formas fechadas de âncora, aplicadas ao campo original. A ordem só define o rótulo de origem em caso de empate.
PADROES_ANCORA: tuple[tuple[str, str], ...] = (
    ("ancora_html", r"(?is)<a\b[^>]*>(?:(?!<a\b).)*?</a\s*>"),
    ("link_markdown", r"\[[^\[\]\r\n]*\]\([^()\r\n]*\)"),
    ("url", r"(?i)\b(?:https?://|www\.)[^\s<>\"')\]]+"),
)
_ANCORAS = tuple((nome, re.compile(padrao)) for nome, padrao in PADROES_ANCORA)

DEFINICAO: dict[str, Any] = {
    "versao": VERSAO,
    "populacao": "todo documento de U_corpus",
    "unidade": "campo original de busca (janelas.campos_da_norma): full_text ou cada chunk",
    "detector": {
        "funcao": "pares.entradas_da_busca (tabela.avaliar_campo)",
        "tipos": list(TIPOS_OPERACAO),
        "criterio": (
            "toda janela de sentença com ao menos uma entrada (janela, tipo) do detector, "
            "com qualquer voz, desfecho ou motivo"
        ),
        "regras_sha256": REGRAS_V2_SHA256,
        "lexico_sha256": LEXICO_SHA256,
    },
    "ancoras": {
        "padroes": [{"nome": nome, "regex": padrao} for nome, padrao in PADROES_ANCORA],
        "associacao": (
            "o trecho de âncora é removido inteiro somente quando compartilha ao menos um caractere "
            "com uma janela removida do mesmo campo"
        ),
    },
    "remocao": {
        "fusao": "trechos removidos contíguos ou sobrepostos formam um trecho maximal",
        "substituto": SUBSTITUTO,
        "juncao_de_campos": JUNCAO_DE_CAMPOS,
    },
}

# SHA-256 de `serializar_json(DEFINICAO)`, fixado em 2026-11-29, antes de qualquer dado D3.
MASCARA_SHA256 = "e1c37d5463e91c39f4afbbd70e946854081dde708a39adc5bfb47102cc3fe5c8"


class MascaraAlterada(ValueError):
    """A definição em código não corresponde ao hash fixado."""


def referencia_mascara() -> dict[str, Any]:
    """Versão, hash e definição para o manifesto. Recusa definição que não bata com o hash fixado."""
    digest = sha256_bytes(serializar_json(DEFINICAO))
    if digest != MASCARA_SHA256:
        raise MascaraAlterada(f"definição da máscara alterada: sha256 {digest} difere do fixado {MASCARA_SHA256}")
    return {"versao": VERSAO, "sha256": digest, "definicao": DEFINICAO}


def mascarar_campo(texto: str, janelas: Iterable[tuple[int, int]]) -> tuple[str, list[dict[str, Any]]]:
    """Campo mascarado e os trechos removidos `[inicio, fim)`, em índices do campo original, com a origem de cada um.

    `janelas` são os intervalos das janelas do detector neste campo. Sem janela, o campo volta idêntico.
    """
    alvos = sorted(set(janelas))
    for inicio, fim in alvos:
        if not 0 <= inicio < fim <= len(texto):
            raise ValueError(f"janela fora do campo: [{inicio}, {fim}) em campo de {len(texto)} caractere(s)")
    if not alvos:
        return texto, []
    removidos = [{"inicio": inicio, "fim": fim, "origem": ORIGEM_JANELA} for inicio, fim in alvos]
    vistos = set(alvos)
    for nome, padrao in _ANCORAS:
        for casamento in padrao.finditer(texto):
            inicio, fim = casamento.span()
            if (inicio, fim) not in vistos and any(inicio < f and i < fim for i, f in alvos):
                vistos.add((inicio, fim))
                removidos.append({"inicio": inicio, "fim": fim, "origem": nome})
    removidos.sort(key=lambda r: (r["inicio"], r["fim"], r["origem"]))
    maximais: list[list[int]] = []
    for trecho in removidos:
        if maximais and trecho["inicio"] <= maximais[-1][1]:
            maximais[-1][1] = max(maximais[-1][1], trecho["fim"])
        else:
            maximais.append([trecho["inicio"], trecho["fim"]])
    partes: list[str] = []
    cursor = 0
    for inicio, fim in maximais:
        partes += [texto[cursor:inicio], SUBSTITUTO]
        cursor = fim
    partes.append(texto[cursor:])
    return "".join(partes), removidos


def mascarar_normas(
    normas: Iterable[Mapping[str, Any]], entradas: Iterable[Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Documentos mascarados, prontos para `vetorizacao.vetorizar`, e o registro das remoções por documento.

    `normas` é o `U_corpus`; `entradas` são as de `pares.entradas_da_busca` sobre o mesmo universo. Cada documento
    sai como `{"id_norma", "full_text", "chunks": []}`: o texto mascarado já vem unido, sem ementa (D13 foi decidido
    na auditoria, sobre o texto original) e sem chunks, para que um documento esvaziado não recaia em texto não
    mascarado. Só documentos com alguma remoção entram no registro.
    """
    janelas: dict[tuple[str, str], set[tuple[int, int]]] = {}
    for entrada in entradas:
        if entrada["tipo"] not in TIPOS_OPERACAO:
            raise ValueError(f"entrada de tipo fora do detector: {entrada['tipo']!r}")
        janelas.setdefault((entrada["norma"], entrada["campo"]), set()).add((entrada["inicio"], entrada["fim"]))
    documentos: list[dict[str, Any]] = []
    registro: list[dict[str, Any]] = []
    usadas: set[tuple[str, str]] = set()
    for norma in sorted(normas, key=lambda n: str(n["id_norma"])):
        id_norma = str(norma["id_norma"])
        textos: list[str] = []
        campos: list[dict[str, Any]] = []
        for campo in campos_da_norma(norma):
            chave = (id_norma, campo.nome)
            usadas.add(chave)
            mascarado, removidos = mascarar_campo(campo.texto, janelas.get(chave, ()))
            textos.append(mascarado)
            if removidos:
                campos.append({"campo": campo.nome, "removidos": removidos})
        documentos.append({"id_norma": id_norma, "full_text": JUNCAO_DE_CAMPOS.join(textos), "chunks": []})
        if campos:
            registro.append({"id_norma": id_norma, "campos": campos})
    sobras = sorted(set(janelas) - usadas)
    if sobras:
        raise ValueError(f"entradas do detector fora do universo mascarado: {sobras[:5]}")
    return documentos, registro


def contagens_da_mascara(registro: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Totais descritivos das remoções: documentos, janelas do detector e âncoras associadas."""
    documentos = list(registro)
    trechos = [t for doc in documentos for campo in doc["campos"] for t in campo["removidos"]]
    janelas = sum(1 for t in trechos if t["origem"] == ORIGEM_JANELA)
    return {
        "documentos_com_remocao": len(documentos),
        "janelas_removidas": janelas,
        "ancoras_removidas": len(trechos) - janelas,
    }
