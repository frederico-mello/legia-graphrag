"""Vetorização TF-IDF do universo de comparação (tarefa 3.3, parte [S]; regras.md §5 e §6).

Parâmetros fixados, lidos de `parametros.py` (fonte única): campo `full_text` com fallback em chunks,
normalização de `texto.py`, `token_pattern` `(?u)\\b\\w{2,}\\b`, n-gramas (1, 2), `min_df=1`,
`max_df=1.0`, `norm='l2'`, `sublinear_tf=False`, `use_idf=True`, e stopwords efetivas.

Regras aplicadas:
- entrada reordenada não muda o resultado: as normas são ordenadas por `id_norma` antes de tudo;
- texto vazio e texto igual à ementa são excluídos com motivo, mesmo que a auditoria já os tenha
  excluído, para que nenhum deles entre no ajuste do vocabulário;
- linha de vetor zero é excluída de ambas as partições com motivo. Como `min_df=1` e `max_df=1.0`, a
  linha é zero exatamente quando o texto não tem nenhum n-grama fora das stopwords, e isso é decidido
  **antes** do ajuste; o ajuste roda uma vez, sem laço de reconstrução;
- vocabulário vazio (nenhum texto restou com termo) é inconclusivo, sem matriz;
- textos idênticos são mantidos e registrados como grupo de duplicados.

Premissa registrada: as stopwords passam pela mesma normalização do texto antes do uso. Sem isso,
`às` nunca casaria com o texto já sem acentos (`as`). O arquivo efetivo permanece com as formas legadas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from sklearn.feature_extraction.text import TfidfVectorizer

from src.normative_cluster.parametros import PARAMETROS_DO_ESTUDO
from src.normative_cluster.stopwords import STOPWORDS_EFETIVAS
from src.normative_cluster.texto import normalizar_texto, selecionar_texto, texto_igual_a_ementa

_VETORIZACAO = PARAMETROS_DO_ESTUDO["vetorizacao"]

ESTADO_OK = "ok"
ESTADO_INCONCLUSIVO = "inconclusivo"
MOTIVO_TEXTO_VAZIO = "texto vazio"
MOTIVO_TEXTO_IGUAL_EMENTA = "texto igual à ementa (D13)"
MOTIVO_VETOR_ZERO = "vetor zero: nenhum termo fora das stopwords e dos tokens de 2+ caracteres"


@dataclass(frozen=True)
class ResultadoVetorizacao:
    estado: str
    motivo: str | None
    ids: tuple[str, ...]
    matriz: Any
    vocabulario: tuple[str, ...]
    excluidos: tuple[dict[str, str], ...]
    duplicados: tuple[tuple[str, ...], ...]
    origem_texto: dict[str, str]
    parametros: dict[str, Any]


def construir_vetorizador(stopwords: Sequence[str] = STOPWORDS_EFETIVAS) -> TfidfVectorizer:
    """Vetorizador com os parâmetros de regras.md §6. Stopwords passam pela normalização do texto."""
    stop = sorted({normalizar_texto(palavra) for palavra in stopwords})
    return TfidfVectorizer(
        token_pattern=_VETORIZACAO["token_pattern"],
        ngram_range=tuple(_VETORIZACAO["ngram_range"]),
        min_df=_VETORIZACAO["min_df"],
        max_df=_VETORIZACAO["max_df"],
        norm=_VETORIZACAO["norm"],
        sublinear_tf=_VETORIZACAO["sublinear_tf"],
        use_idf=_VETORIZACAO["use_idf"],
        stop_words=stop,
        preprocessor=normalizar_texto,
    )


def _parametros_efetivos(vetorizador: TfidfVectorizer) -> dict[str, Any]:
    params = vetorizador.get_params()
    return {
        "token_pattern": params["token_pattern"],
        "ngram_range": list(params["ngram_range"]),
        "min_df": params["min_df"],
        "max_df": params["max_df"],
        "norm": params["norm"],
        "sublinear_tf": params["sublinear_tf"],
        "use_idf": params["use_idf"],
        "stopwords_quantidade": len(params["stop_words"]),
    }


def vetorizar(normas: Sequence[Mapping[str, Any]], *, stopwords: Sequence[str] = STOPWORDS_EFETIVAS) -> ResultadoVetorizacao:
    """Vetoriza o universo recebido. Linhas da matriz seguem a ordem lexicográfica de `ids`."""
    ids_brutos = [n.get("id_norma") for n in normas]
    if not all(isinstance(i, str) and i for i in ids_brutos):
        raise ValueError("id_norma deve ser texto não vazio")
    if len(set(ids_brutos)) != len(ids_brutos):
        raise ValueError("id_norma duplicado na entrada da vetorização")

    vetorizador = construir_vetorizador(stopwords)
    excluidos: list[dict[str, str]] = []
    textos: dict[str, str] = {}
    origem: dict[str, str] = {}
    for norma in sorted(normas, key=lambda n: n["id_norma"]):
        id_norma = norma["id_norma"]
        texto, fonte = selecionar_texto(norma)
        if texto is None:
            excluidos.append({"id_norma": id_norma, "motivo": MOTIVO_TEXTO_VAZIO})
            continue
        if texto_igual_a_ementa(texto, norma.get("ementa")):
            excluidos.append({"id_norma": id_norma, "motivo": MOTIVO_TEXTO_IGUAL_EMENTA})
            continue
        textos[id_norma] = normalizar_texto(texto)
        origem[id_norma] = fonte or ""

    analisar = vetorizador.build_analyzer()
    mantidos: list[str] = []
    for id_norma in sorted(textos):
        if analisar(textos[id_norma]):
            mantidos.append(id_norma)
        else:
            excluidos.append({"id_norma": id_norma, "motivo": MOTIVO_VETOR_ZERO})

    por_texto: dict[str, list[str]] = {}
    for id_norma in mantidos:
        por_texto.setdefault(textos[id_norma], []).append(id_norma)
    duplicados = tuple(tuple(sorted(ids)) for _, ids in sorted(por_texto.items()) if len(ids) > 1)
    excluidos_ordenados = tuple(sorted(excluidos, key=lambda e: (e["id_norma"], e["motivo"])))
    parametros = _parametros_efetivos(vetorizador)

    if not mantidos:
        return ResultadoVetorizacao(
            estado=ESTADO_INCONCLUSIVO,
            motivo="vocabulário vazio: nenhum texto restou com termo após stopwords e tokens de 2+ caracteres",
            ids=(),
            matriz=None,
            vocabulario=(),
            excluidos=excluidos_ordenados,
            duplicados=duplicados,
            origem_texto=origem,
            parametros=parametros,
        )

    matriz = vetorizador.fit_transform([textos[i] for i in mantidos])
    normas_quadradas = matriz.multiply(matriz).sum(axis=1).A1
    if (normas_quadradas == 0).any():
        raise RuntimeError("vetor zero após o ajuste: a decisão prévia de exclusão falhou (contrato da 3.3)")
    return ResultadoVetorizacao(
        estado=ESTADO_OK,
        motivo=None,
        ids=tuple(mantidos),
        matriz=matriz,
        vocabulario=tuple(vetorizador.get_feature_names_out()),
        excluidos=excluidos_ordenados,
        duplicados=duplicados,
        origem_texto={i: origem[i] for i in mantidos},
        parametros=parametros,
    )
