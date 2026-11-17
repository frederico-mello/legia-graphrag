"""Auditoria de normas por identidade e texto (tarefa 2.1, parte [S]; regras.md §2, §4, §6 e §15).

Entrada: normas no formato do retrato (`contrato.py`): `id_norma`, `data` (corroboração), `ementa`,
`full_text` e `chunks` com `chunk_id`, `split` e `texto`. Os testes usam fixtures sintéticas; a
auditoria sobre a base real depende da credencial de leitura [D6] e não roda nesta etapa.

Regras aplicadas:
- a identidade vem só do cabeçalho do chunk 0 (`split = 0`), nunca de `data` nem do id;
- o índice de identidade é montado sobre os candidatos a norma com identidade completa (id numérico
  e cabeçalho com tipo, número e ano), **antes** do filtro de texto; colisão de chave marca todos os
  envolvidos como `identidade duplicada` e nenhum fica no universo;
- cada norma acumula as condições que se aplicam; as que excluem entram em `motivos_exclusao`;
- `U_corpus` são as normas sem nenhum motivo de exclusão (D11, D13 e identidade válida);
- as contagens por prefixo precisam fechar com o total **da entrada**, e a verificação é registrada.

Premissa registrada: `identidade duplicada` exclui do `U_corpus` mesmo quando o texto é utilizável,
porque a identidade é ambígua; a norma continua no índice, para que a colisão seja auditável.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Mapping, Sequence

from src.normative_cluster.contrato import chave_ordem_chunk, normalizar_split
from src.normative_cluster.diretorio import escrever_csv_bytes, serializar_json
from src.normative_cluster.identidade import (
    CLASSE_NAO_CANONICO,
    CLASSE_NUMERICO,
    PREFIXOS_NAO_NORMA,
    STATUS_ANO_AUSENTE,
    STATUS_COMPLETO,
    chave_canonica,
    classificar_id,
    ler_cabecalho,
)
from src.normative_cluster.texto import normalizar_texto, selecionar_texto, texto_igual_a_ementa

ORDEM_CLASSES = (CLASSE_NUMERICO, *PREFIXOS_NAO_NORMA, CLASSE_NAO_CANONICO)

# Motivos que excluem a norma do U_corpus (regras.md §2, §4 e §6).
MOTIVO_PREFIXO = "prefixo de não norma ({})"
MOTIVO_ID_NAO_CANONICO = "identificador em formato não canônico"
MOTIVO_TEXTO_VAZIO = "texto vazio"
MOTIVO_TEXTO_IGUAL_EMENTA = "texto igual à ementa (D13)"
MOTIVO_IDENTIDADE_AUSENTE = "identidade ausente: cabeçalho não reconhecível ou chunk 0 ausente"
MOTIVO_ANO_AUSENTE = "ano ausente"
MOTIVO_IDENTIDADE_DUPLICADA = "identidade duplicada"

# Condições que só registram (não excluem).
CONDICAO_TEXTO_DUPLICADO = "texto duplicado (mantido e registrado)"
CONDICAO_ID_CURTO_DATA_NULA = "id numérico curto com data nula (não é destino por número cru)"
CONDICAO_DATA_DIVERGE = "data divergente do ano do cabeçalho (identidade não alterada)"
CONDICAO_ORGAO_TOKEN = "token de órgão no cabeçalho (fora da chave)"
CONDICAO_EMENTA_AUSENTE = "ementa ausente"
CONDICAO_SEM_CHUNK0 = "chunk 0 ausente"
CONDICAO_CABECALHO_NAO_RECONHECIVEL = "cabeçalho não reconhecível"

_ID_CURTO = re.compile(r"\d{1,3}")


@dataclass(frozen=True)
class ResultadoAuditoria:
    registros: tuple[dict[str, Any], ...]
    u_corpus: tuple[str, ...]
    composicao_prefixo: dict[str, int]
    contagens_condicoes: dict[str, int]
    exclusoes_por_motivo: dict[str, int]
    populacao_indice: int
    chaves_unicas: int
    colisoes: tuple[dict[str, Any], ...]
    indice: dict[tuple[str, str, int], tuple[str, ...]]
    verificacoes: dict[str, bool]


def ano_da_data(valor: Any) -> int | None:
    """Ano do campo `data`, usado só para corroboração (regras.md §4). Não completa a identidade."""
    if valor is None:
        return None
    if isinstance(valor, (datetime, date)):
        return valor.year
    if isinstance(valor, str):
        casamento = re.match(r"\s*(\d{4})", valor)
        return int(casamento.group(1)) if casamento else None
    return None


def _chunk_zero(norma: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Chunk 0 (`split` 0). Havendo mais de um, vale `chave_ordem_chunk`, e não a ordem da lista (N7)."""
    candidatos = []
    for chunk in norma.get("chunks") or []:
        try:
            if normalizar_split(chunk["split"]) == 0:
                candidatos.append(chunk)
        except (KeyError, ValueError):
            continue
    if not candidatos:
        return None
    return min(candidatos, key=lambda c: chave_ordem_chunk(norma["id_norma"], str(c.get("chunk_id", "")), 0))


def verificar_fechamento(total_entrada: int, composicao: Mapping[str, int], u_corpus_n: int, excluidos_n: int) -> dict[str, bool]:
    """Fechamento das contagens contra o total da entrada (regras.md §15). O total vem de fora dos registros,
    para que a verificação não compare a soma com a própria contagem (N5)."""
    return {
        "prefixos_fecham_com_total": sum(composicao.values()) == total_entrada,
        "u_corpus_mais_excluidos_fecha_com_total": u_corpus_n + excluidos_n == total_entrada,
    }


def auditar_normas(normas: Sequence[Mapping[str, Any]]) -> ResultadoAuditoria:
    ids = [n.get("id_norma") for n in normas]
    if not all(isinstance(i, str) and i for i in ids):
        raise ValueError("id_norma deve ser texto não vazio em todas as normas")
    duplicados = sorted(i for i, total in Counter(ids).items() if total > 1)
    if duplicados:
        raise ValueError("id_norma duplicado no retrato (contrato C1): " + ", ".join(duplicados[:5]))

    base: dict[str, dict[str, Any]] = {}
    for norma in normas:
        id_norma = norma["id_norma"]
        classe = classificar_id(id_norma)
        chunk0 = _chunk_zero(norma)
        cabecalho = ler_cabecalho(chunk0["texto"] if chunk0 and isinstance(chunk0.get("texto"), str) else None)
        texto, origem = selecionar_texto(norma)
        ementa = norma.get("ementa")
        base[id_norma] = {
            "classe": classe,
            "chunk0": chunk0,
            "cabecalho": cabecalho,
            "ano_data": ano_da_data(norma.get("data")),
            "data_nula": norma.get("data") is None,
            "texto": texto,
            "origem": origem,
            "ementa_ausente": not (isinstance(ementa, str) and ementa.strip()),
            "igual_ementa": texto is not None and texto_igual_a_ementa(texto, ementa),
        }

    # Índice de identidade: só candidatos a norma com identidade completa, antes do filtro de texto.
    indice_brutas: dict[tuple[str, str, int], list[str]] = {}
    for id_norma, dados in base.items():
        cab = dados["cabecalho"]
        if dados["classe"] == CLASSE_NUMERICO and cab.status == STATUS_COMPLETO:
            chave = chave_canonica(cab.tipo, cab.numero, cab.ano)
            indice_brutas.setdefault(chave, []).append(id_norma)
    colisoes = tuple(
        {"chave": list(chave), "ids": sorted(ids_chave)}
        for chave, ids_chave in sorted(indice_brutas.items())
        if len(ids_chave) > 1
    )
    em_colisao = {i for chave, ids_chave in indice_brutas.items() if len(ids_chave) > 1 for i in ids_chave}

    # Texto repetido em normas distintas: mantido, mas registrado.
    por_texto: dict[str, list[str]] = {}
    for id_norma, dados in base.items():
        if dados["texto"] is not None:
            por_texto.setdefault(normalizar_texto(dados["texto"]), []).append(id_norma)
    repetidos = {i for ids_texto in por_texto.values() if len(ids_texto) > 1 for i in ids_texto}

    registros: list[dict[str, Any]] = []
    for id_norma in sorted(base):
        dados = base[id_norma]
        cab = dados["cabecalho"]
        condicoes: list[str] = []
        motivos: list[str] = []
        classe = dados["classe"]

        if classe in PREFIXOS_NAO_NORMA:
            motivos.append(MOTIVO_PREFIXO.format(classe))
        if classe == CLASSE_NAO_CANONICO:
            motivos.append(MOTIVO_ID_NAO_CANONICO)
        if dados["texto"] is None:
            motivos.append(MOTIVO_TEXTO_VAZIO)
        elif dados["igual_ementa"]:
            motivos.append(MOTIVO_TEXTO_IGUAL_EMENTA)

        if dados["chunk0"] is None:
            condicoes.append(CONDICAO_SEM_CHUNK0)
            motivos.append(MOTIVO_IDENTIDADE_AUSENTE)
        elif cab.status == "nao_reconhecivel":
            condicoes.append(CONDICAO_CABECALHO_NAO_RECONHECIVEL)
            motivos.append(MOTIVO_IDENTIDADE_AUSENTE)
        elif cab.status == STATUS_ANO_AUSENTE:
            motivos.append(MOTIVO_ANO_AUSENTE)

        if id_norma in em_colisao:
            motivos.append(MOTIVO_IDENTIDADE_DUPLICADA)
        if id_norma in repetidos:
            condicoes.append(CONDICAO_TEXTO_DUPLICADO)
        if classe == CLASSE_NUMERICO and _ID_CURTO.fullmatch(id_norma) and dados["data_nula"]:
            condicoes.append(CONDICAO_ID_CURTO_DATA_NULA)
        if cab.ano is not None and dados["ano_data"] is not None and cab.ano != dados["ano_data"]:
            condicoes.append(CONDICAO_DATA_DIVERGE)
        if cab.orgao_token:
            condicoes.append(CONDICAO_ORGAO_TOKEN)
        if dados["ementa_ausente"]:
            condicoes.append(CONDICAO_EMENTA_AUSENTE)

        registros.append(
            {
                "id_norma": id_norma,
                "classe_id": classe,
                "origem_texto": dados["origem"],
                "tem_texto": dados["texto"] is not None,
                "status_cabecalho": cab.status if dados["chunk0"] is not None else "chunk0_ausente",
                "tipo": cab.tipo,
                "numero": cab.numero,
                "ano": cab.ano,
                "orgao_token": cab.orgao_token,
                "trecho_cabecalho": cab.trecho,
                "ano_data": dados["ano_data"],
                "condicoes": sorted(condicoes),
                "motivos_exclusao": sorted(motivos),
                "no_u_corpus": not motivos,
            }
        )

    total_entrada = len(normas)
    composicao = Counter(r["classe_id"] for r in registros)
    contagens = Counter(c for r in registros for c in r["condicoes"])
    exclusoes = Counter(m for r in registros for m in r["motivos_exclusao"])
    excluidos = sum(1 for r in registros if r["motivos_exclusao"])
    u_corpus = tuple(r["id_norma"] for r in registros if r["no_u_corpus"])
    verificacoes = verificar_fechamento(total_entrada, composicao, len(u_corpus), excluidos)
    indice = {chave: tuple(sorted(ids_chave)) for chave, ids_chave in sorted(indice_brutas.items())}
    return ResultadoAuditoria(
        registros=tuple(registros),
        u_corpus=u_corpus,
        composicao_prefixo={classe: composicao.get(classe, 0) for classe in ORDEM_CLASSES},
        contagens_condicoes=dict(sorted(contagens.items())),
        exclusoes_por_motivo=dict(sorted(exclusoes.items())),
        populacao_indice=sum(len(v) for v in indice_brutas.values()),
        chaves_unicas=len(indice_brutas),
        colisoes=colisoes,
        indice=indice,
        verificacoes=verificacoes,
    )


def serializar_auditoria_sintetica(resultado: ResultadoAuditoria, total_entrada: int) -> dict[str, bytes]:
    """Projecao minima de identidade/texto; nao e julgamento nem viabilidade."""
    incluidos = sum(r["no_u_corpus"] for r in resultado.registros)
    excluidos = len(resultado.registros) - incluidos
    verificacoes = verificar_fechamento(
        total_entrada, resultado.composicao_prefixo, len(resultado.u_corpus), excluidos
    )
    if (not resultado.verificacoes or not all(resultado.verificacoes.values())
            or not all(verificacoes.values()) or len(resultado.registros) != total_entrada
            or tuple(r["id_norma"] for r in resultado.registros if r["no_u_corpus"]) != resultado.u_corpus):
        raise ValueError("fechamento da auditoria inconsistente")
    linhas = [
        [r["id_norma"], r["classe_id"], str(r["no_u_corpus"]).lower(),
         json.dumps(r["condicoes"], ensure_ascii=False, separators=(",", ":")),
         json.dumps(r["motivos_exclusao"], ensure_ascii=False, separators=(",", ":"))]
        for r in resultado.registros
    ]
    resumo = {
        "schema_version": "1", "sintetico": True, "ambiente": "sintetico",
        "total_entrada": total_entrada, "u_corpus_n": incluidos, "excluidos_n": excluidos,
        "verificacoes": resultado.verificacoes,
    }
    return {
        "auditoria.csv": escrever_csv_bytes(
            ["id_norma", "classe_id", "no_u_corpus", "condicoes", "motivos_exclusao"], linhas
        ),
        "resumo_auditoria.json": serializar_json(resumo),
    }
