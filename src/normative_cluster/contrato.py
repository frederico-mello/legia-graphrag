"""Contrato do retrato (regras.md §10; tarefa 1.3).

Responsabilidades:
- transformar as linhas brutas das consultas nos registros do retrato, com tipos declarados e
  tipo bruto de cada campo registrado (regras.md §10, `split` lido como inteiro);
- ordenar os chunks por `split` e pelo índice do `id` (`{norma_id}-chunk-{idx:04d}`), comparar
  com a cadeia NEXT_CHUNK e registrar divergências **sem reordenar**;
- verificar as checks C1 a C10 e recusar o retrato com o nome da verificação que falhou.

A derivação de `numero` e `ano` a partir do cabeçalho pertence à auditoria (tarefa 2.1). Aqui
esses campos ficam `null` e são declarados como pendentes no manifesto; a identidade nunca é
completada pelo campo `data` (regras.md §4).
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable, Mapping, Sequence

from src.normative_cluster.acesso import CONSULTAS, PrivilegioInsuficiente, verificar_perfil
from src.normative_cluster.diretorio import sha256_bytes

SCHEMA_VERSION = "1"
ARQUIVO_NORMAS = "normas.jsonl"
ARQUIVO_RELACOES_NORMATIVAS = "relacoes_normativas.jsonl"
ARQUIVO_RELACOES_TEMA = "relacoes_tema.jsonl"
ARQUIVOS_DADOS = (ARQUIVO_NORMAS, ARQUIVO_RELACOES_NORMATIVAS, ARQUIVO_RELACOES_TEMA)
ROTULO_NORMA = "Norma"
ROTULO_CHUNK = "Chunk"
CAMPOS_PENDENTES_IDENTIDADE = ("numero", "ano")
MOTIVO_CAMPOS_PENDENTES = (
    "numero e ano são derivados do cabeçalho do chunk 0 na auditoria (regras.md §4, tarefa 2.1); "
    "o campo data não completa a identidade"
)
FONTE_RELACAO = "grafo_existente"

_REGEX_IDX_CHUNK = r"-chunk-(\d{4,})"
_REGEX_SPLIT_TEXTO = re.compile(r"-?\d+")

# Identificadores e chaves de tipo das linhas brutas (regras.md §10 declara `id_norma`, `id_origem`,
# `id_destino` e `tipo` de relação como string). `str(None)` viraria o texto 'None' e seria publicado;
# por isso a ausência ou o nulo desses campos é recusado antes de qualquer conversão, na checagem C12.
CAMPOS_IDENTIFICADORES_BRUTOS = (
    ("normas", ("id_norma",)),
    ("chunks", ("id_norma", "chunk_id")),
    ("next_chunk", ("origem", "destino")),
    ("relacoes_normativas", ("id_origem", "id_destino", "tipo")),
    ("relacoes_tema", ("id_origem", "id_destino_no", "tipo")),
    ("inventario", ("tipo", "origem", "destino")),
)


@dataclass(frozen=True)
class Verificacao:
    id: str
    nome: str
    resultado: str  # "ok" ou "falhou"
    detalhe: str

    @property
    def ok(self) -> bool:
        return self.resultado == "ok"

    def como_dict(self) -> dict[str, str]:
        return {"id": self.id, "nome": self.nome, "resultado": self.resultado, "detalhe": self.detalhe}


class RetratoInconsistente(Exception):
    """O retrato não pode ser aceito como congelado. Nomeia as verificações que falharam."""

    def __init__(self, verificacoes: Iterable[Verificacao]) -> None:
        self.verificacoes = list(verificacoes)
        falhas = [v for v in self.verificacoes if not v.ok]
        self.falhas = falhas
        super().__init__(
            "retrato recusado: " + "; ".join(f"{v.id} {v.nome} ({v.detalhe})" for v in falhas)
            if falhas
            else "retrato recusado"
        )


@dataclass
class BrutoRetrato:
    """Linhas devolvidas pelas consultas da lista fechada, sem transformação."""

    usuario: list[dict]
    bancos: list[dict]
    privilegios: list[dict]
    constraints: list[dict]
    versao: list[dict]
    rotulos: list[dict]
    prefixos: list[dict]
    normas: list[dict]
    chunks: list[dict]
    next_chunk: list[dict]
    relacoes_normativas: list[dict]
    relacoes_tema: list[dict]
    inventario: list[dict]


@dataclass
class RegistrosRetrato:
    normas: list[dict] = field(default_factory=list)
    chunks_orfaos: list[str] = field(default_factory=list)
    relacoes_normativas: list[dict] = field(default_factory=list)
    relacoes_tema: list[dict] = field(default_factory=list)
    inventario: list[dict] = field(default_factory=list)
    rotulos: dict[str, int] = field(default_factory=dict)
    prefixos: dict[str, int] = field(default_factory=dict)
    constraints: list[dict] = field(default_factory=list)
    versao_servidor: dict | None = None
    bancos: list[str] = field(default_factory=list)
    privilegios: list[str] = field(default_factory=list)
    divergencias_next_chunk: list[dict] = field(default_factory=list)
    ids_nao_canonicos: list[str] = field(default_factory=list)
    snapshot_id: str = ""


def json_seguro(valor: Any) -> Any:
    """Converte valores do driver (ex.: DateTime) em tipos JSON. Datas viram ISO; o resto vira texto."""
    if valor is None or isinstance(valor, (str, bool, int, float)):
        return valor
    if isinstance(valor, (list, tuple)):
        return [json_seguro(v) for v in valor]
    if isinstance(valor, dict):
        return {str(k): json_seguro(v) for k, v in valor.items()}
    if isinstance(valor, (datetime, date)) or hasattr(valor, "isoformat"):
        return valor.isoformat()
    return str(valor)


def tipo_bruto(valor: Any) -> str:
    return type(valor).__name__


def normalizar_split(valor: Any) -> int:
    """`split` como inteiro. Aceita int e texto de dígitos (o legado aceita `0` e `'0'`, src/enrich/norms.py:88)."""
    if isinstance(valor, bool):
        raise ValueError("split booleano")
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and _REGEX_SPLIT_TEXTO.fullmatch(valor.strip()):
        return int(valor.strip())
    raise ValueError(f"split não convertível para inteiro: {valor!r}")


def chave_ordem_chunk(norma_id: str, chunk_id: str, split: int) -> tuple:
    """Ordem: `split`; empate desfeito pelo índice do id no formato esperado; sem esse formato, pelo id."""
    casamento = re.fullmatch(re.escape(norma_id) + _REGEX_IDX_CHUNK, chunk_id)
    if casamento:
        return (split, 0, int(casamento.group(1)), chunk_id)
    return (split, 1, 0, chunk_id)


def canonico(objeto: Any) -> str:
    return json.dumps(objeto, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _chave_relacao(registro: Mapping[str, Any]) -> tuple:
    return (registro["id_origem"], registro.get("id_destino", registro.get("id_destino_no")), registro["tipo"], canonico(registro["propriedades"]))


def _contar_por_tipo(registros: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    return dict(sorted(Counter(r["tipo"] for r in registros).items()))


def _ids_nao_canonicos(ids: Iterable[str]) -> list[str]:
    return sorted({i for i in ids if "/" in i})


def isolamento_no_subgrafo_normativo(ids_normas: Iterable[str], relacoes_normativas: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Decomposição de regras.md §15: cada norma cai em exatamente uma parcela, medida em ambas as direções."""
    todos = set(ids_normas)
    com_relacao_nao_auto: set[str] = set()
    com_autorrelacao: set[str] = set()
    com_qualquer_relacao: set[str] = set()
    for r in relacoes_normativas:
        origem, destino = r["id_origem"], r["id_destino"]
        com_qualquer_relacao.update((origem, destino))
        if origem == destino:
            com_autorrelacao.add(origem)
        else:
            com_relacao_nao_auto.update((origem, destino))
    apenas_auto = com_autorrelacao - com_relacao_nao_auto
    sem_relacao = todos - com_qualquer_relacao
    return {
        "com_relacao_nao_autorrelativa": len(com_relacao_nao_auto & todos),
        "apenas_autorrelacao": len(apenas_auto & todos),
        "sem_relacao_normativa": len(sem_relacao),
        "extremos_fora_do_conjunto": len(com_qualquer_relacao - todos),
        "total": len(todos),
        "criterio": "isolado no subgrafo = sem relação normativa não autorrelativa, em qualquer direção (regras.md §15)",
    }


def _identificadores_nulos(bruto: BrutoRetrato) -> list[str]:
    """Posição de cada identificador ou tipo ausente ou nulo nas linhas brutas, antes de qualquer conversão."""
    achados = []
    for atributo, campos in CAMPOS_IDENTIFICADORES_BRUTOS:
        for posicao, linha in enumerate(getattr(bruto, atributo)):
            for campo in campos:
                if linha.get(campo) is None:
                    achados.append(f"{atributo}[{posicao}].{campo}")
    return achados


def montar_registros(bruto: BrutoRetrato) -> RegistrosRetrato:
    """Transforma as linhas brutas nos registros do retrato. Lança RetratoInconsistente se `split` for inválido
    ou se algum identificador for nulo (C12), que nunca é convertido em texto."""
    nulos = _identificadores_nulos(bruto)
    if nulos:
        raise RetratoInconsistente(
            [
                Verificacao(
                    "C12",
                    "tipos_declarados",
                    "falhou",
                    "identificador ou tipo nulo recusado antes da conversão para texto: " + ", ".join(nulos[:5]),
                )
            ]
        )
    normas = []
    for linha in sorted(bruto.normas, key=lambda r: str(r["id_norma"])):
        id_norma = str(linha["id_norma"])
        tipo = linha.get("tipo")
        normas.append(
            {
                "id_norma": id_norma,
                "tipo": tipo,  # tipo bruto: a checagem C12 nomeia valor de tipo errado
                "numero": None,
                "ano": None,
                "orgao": linha.get("orgao"),
                "data": json_seguro(linha.get("data")),
                "ementa": linha.get("ementa"),
                "full_text": linha.get("full_text"),
                "origem": {
                    "id_norma": "Norma.id_norma",
                    "tipo": "Norma.tipo",
                    "numero": "pendente:auditoria_2.1",
                    "ano": "pendente:auditoria_2.1",
                    "orgao": "Norma.orgao",
                    "data": "Norma.data (corroboração)",
                    "ementa": "Norma.ementa",
                    "full_text": "Norma.full_text",
                    "chunks": "Chunk-[:BELONGS_TO]->Norma",
                },
                "chunks": [],
            }
        )

    ids_normas = {n["id_norma"] for n in normas}
    falhas_split: list[str] = []
    por_norma: dict[str, list[dict]] = defaultdict(list)
    norma_do_chunk: dict[str, str] = {}
    chunks_orfaos: list[str] = []
    for linha in bruto.chunks:
        id_norma = str(linha["id_norma"])
        chunk_id = str(linha["chunk_id"])
        try:
            split = normalizar_split(linha["split"])
        except ValueError as exc:
            falhas_split.append(f"{chunk_id}: {exc}")
            continue
        norma_do_chunk[chunk_id] = id_norma
        if id_norma not in ids_normas:
            chunks_orfaos.append(chunk_id)
            continue
        por_norma[id_norma].append(
            {
                "chunk_id": chunk_id,
                "split": split,
                "split_bruto": json_seguro(linha["split"]),
                "tipo_split_bruto": tipo_bruto(linha["split"]),
                "texto": linha.get("texto"),
            }
        )
    if falhas_split:
        raise RetratoInconsistente(
            [Verificacao("C9", "ordem_dos_chunks", "falhou", "; ".join(falhas_split[:5]))]
        )

    pares_next = {(str(r["origem"]), str(r["destino"])) for r in bruto.next_chunk}
    pares_por_norma: dict[str, set[tuple[str, str]]] = defaultdict(set)
    divergencias: list[dict] = []
    for origem, destino in sorted(pares_next):
        na, nb = norma_do_chunk.get(origem), norma_do_chunk.get(destino)
        if na is None or nb is None or na != nb:
            divergencias.append(
                {"origem": origem, "destino": destino, "motivo": "NEXT_CHUNK entre chunks de normas diferentes ou não vinculados"}
            )
        else:
            pares_por_norma[na].add((origem, destino))

    normas_por_id: dict[str, list[dict]] = defaultdict(list)
    for norma in normas:
        normas_por_id[norma["id_norma"]].append(norma)

    for id_norma in sorted(por_norma):
        lista = sorted(por_norma[id_norma], key=lambda c: chave_ordem_chunk(id_norma, c["chunk_id"], c["split"]))
        for ordem, chunk in enumerate(lista):
            chunk["ordem"] = ordem
        posicao = {c["chunk_id"]: i for i, c in enumerate(lista)}
        pares_da_norma = pares_por_norma.get(id_norma, set())
        for origem, destino in sorted(pares_da_norma):
            if origem in posicao and destino in posicao and posicao[destino] != posicao[origem] + 1:
                divergencias.append(
                    {"norma": id_norma, "origem": origem, "destino": destino, "motivo": "NEXT_CHUNK fora da ordem declarada"}
                )
        ids_ordenados = [c["chunk_id"] for c in lista]
        for origem, destino in zip(ids_ordenados, ids_ordenados[1:]):
            if (origem, destino) not in pares_da_norma:
                divergencias.append({"norma": id_norma, "origem": origem, "destino": destino, "motivo": "ausente em NEXT_CHUNK"})
        for norma in normas_por_id[id_norma]:
            norma["chunks"] = lista

    relacoes_normativas = []
    for linha in bruto.relacoes_normativas:
        relacoes_normativas.append(
            {
                "id_origem": str(linha["id_origem"]),
                "id_destino": str(linha["id_destino"]),
                "tipo": str(linha["tipo"]),
                "rotulo_origem": ROTULO_NORMA,
                "rotulo_destino": ROTULO_NORMA,
                "rotulos_origem": sorted(linha.get("rotulos_origem") or []),
                "rotulos_destino": sorted(linha.get("rotulos_destino") or []),
                "propriedades": json_seguro(linha.get("propriedades") or {}),
                "fonte": FONTE_RELACAO,
            }
        )
    relacoes_normativas.sort(key=_chave_relacao)

    relacoes_tema = []
    for linha in bruto.relacoes_tema:
        relacoes_tema.append(
            {
                "id_origem": str(linha["id_origem"]),
                "tipo": str(linha["tipo"]),
                "id_destino_no": str(linha["id_destino_no"]),
                "rotulos_origem": [ROTULO_NORMA],
                "rotulos_destino": sorted(linha.get("rotulos_destino") or []),
                "propriedades": json_seguro(linha.get("propriedades") or {}),
                "fonte": FONTE_RELACAO,
            }
        )
    relacoes_tema.sort(key=_chave_relacao)

    ids_com_barra = _ids_nao_canonicos(
        [n["id_norma"] for n in normas]
        + [r["id_origem"] for r in relacoes_normativas]
        + [r["id_destino"] for r in relacoes_normativas]
    )
    registros = RegistrosRetrato(
        normas=normas,
        chunks_orfaos=sorted(chunks_orfaos),
        relacoes_normativas=relacoes_normativas,
        relacoes_tema=relacoes_tema,
        inventario=sorted(
            (
                {"tipo": str(r["tipo"]), "origem": str(r["origem"]), "destino": str(r["destino"]), "total": int(r["total"])}
                for r in bruto.inventario
            ),
            key=lambda r: (r["tipo"], r["origem"], r["destino"]),
        ),
        rotulos={str(r["rotulo"]): int(r["total"]) for r in bruto.rotulos},
        prefixos={str(r["prefixo"]): int(r["total"]) for r in bruto.prefixos},
        constraints=[json_seguro(c) for c in bruto.constraints],
        versao_servidor=json_seguro(bruto.versao[0]) if bruto.versao else None,
        bancos=sorted(str(b["name"]) for b in bruto.bancos),
        privilegios=sorted(str(p["command"]) for p in bruto.privilegios),
        divergencias_next_chunk=divergencias,
        ids_nao_canonicos=ids_com_barra,
    )
    registros.snapshot_id = calcular_snapshot_id(registros)
    return registros


def calcular_snapshot_id(registros: RegistrosRetrato) -> str:
    """Identificador determinístico do conteúdo: mesmo conteúdo, mesmo snapshot_id."""
    conteudo = {
        "normas": registros.normas,
        "relacoes_normativas": registros.relacoes_normativas,
        "relacoes_tema": registros.relacoes_tema,
    }
    return "snap-" + sha256_bytes(canonico(conteudo).encode("utf-8"))[:16]


def serializar_jsonl(registros: Sequence[Mapping[str, Any]]) -> bytes:
    linhas = [canonico(r) for r in registros]
    return ("\n".join(linhas) + ("\n" if linhas else "")).encode("utf-8")


def checar_tipos_declarados(registros: "RegistrosRetrato") -> list[str]:
    """Tipo de cada valor presente, segundo regras.md §10. Um `null` não é julgado aqui.

    A aceitação de nulo em tipo, ementa, full_text, orgao, data e numero é decisão de contrato pendente
    (revisão M4, F1 e M5, para o planejador). Por isso os nulos são só contados em
    contagens.nulos_por_campo do manifesto, sem falhar a verificação. Valor presente de tipo errado
    continua reprovando (C12).
    """
    problemas: list[str] = []

    def exige_texto_ou_nulo(valor: Any, rotulo: str) -> None:
        if valor is not None and not isinstance(valor, str):
            problemas.append(f"{rotulo} deve ser string ou nulo, veio {type(valor).__name__}")

    for norma in registros.normas:
        ident = norma["id_norma"]
        if not isinstance(ident, str):
            problemas.append(f"id_norma de tipo {type(ident).__name__}")
        # tipo nulo é aceito e contado em contagens.nulos_por_campo, como ementa nula (F1, ratificação pendente)
        if norma["tipo"] is not None and not isinstance(norma["tipo"], str):
            problemas.append(f"{ident}: tipo deve ser string ou nulo, veio {type(norma['tipo']).__name__}")
        for campo in ("orgao", "ementa", "full_text", "data", "numero"):
            exige_texto_ou_nulo(norma[campo], f"{ident}: {campo}")
        if norma["ano"] is not None and (not isinstance(norma["ano"], int) or isinstance(norma["ano"], bool)):
            problemas.append(f"{ident}: ano deve ser inteiro ou nulo")
        for chunk in norma["chunks"]:
            if not isinstance(chunk["chunk_id"], str):
                problemas.append(f"{ident}: chunk_id deve ser string")
            exige_texto_ou_nulo(chunk["texto"], f"{ident}: texto de chunk")
            if not isinstance(chunk["split"], int) or isinstance(chunk["split"], bool):
                problemas.append(f"{ident}: split deve ser inteiro")
    for relacao in registros.relacoes_normativas + registros.relacoes_tema:
        for campo in ("id_origem", "tipo"):
            if not isinstance(relacao[campo], str):
                problemas.append(f"relação {campo} deve ser string")
    return problemas


def verificar_registros(
    registros: RegistrosRetrato,
    *,
    usuario: list[dict],
    modos_de_sessao: Sequence[str],
    consultas_executadas: Sequence[str],
    modo_leitura: str,
) -> list[Verificacao]:
    """Checks C1 a C10 sobre os registros (sem gravar nada). A C3 de hash é feita após a escrita."""
    verificacoes: list[Verificacao] = []
    ids = [n["id_norma"] for n in registros.normas]
    ids_set = set(ids)

    # C1: identificadores únicos e constraint UNIQUE confirmada por leitura
    duplicados = sorted(i for i, n in Counter(ids).items() if n > 1)
    tem_constraint = any(
        c.get("type") == "UNIQUENESS"
        and c.get("entityType") == "NODE"
        and ROTULO_NORMA in (c.get("labelsOrTypes") or [])
        and list(c.get("properties") or []) == ["id_norma"]
        for c in registros.constraints
    )
    if duplicados:
        verificacoes.append(Verificacao("C1", "identificadores_unicos", "falhou", "id_norma duplicados: " + ", ".join(duplicados)))
    elif not tem_constraint:
        verificacoes.append(Verificacao("C1", "identificadores_unicos", "falhou", "constraint UNIQUE em Norma.id_norma não confirmada por SHOW CONSTRAINTS"))
    else:
        verificacoes.append(Verificacao("C1", "identificadores_unicos", "ok", f"{len(ids)} identificadores únicos; constraint UNIQUE confirmada"))

    # C2: contagens conferidas entre consulta de contagem, extração e inventário
    divergencias_contagem: list[str] = []
    if registros.rotulos.get(ROTULO_NORMA, 0) != len(ids):
        divergencias_contagem.append(f"nós Norma: contagem {registros.rotulos.get(ROTULO_NORMA, 0)} != extraídos {len(ids)}")
    inv = {(r["tipo"], r["origem"], r["destino"]): r["total"] for r in registros.inventario}
    tipos_norm = _contar_por_tipo(registros.relacoes_normativas)
    for tipo in sorted(set(tipos_norm) | {t for (t, o, d) in inv if o == "Norma" and d == "Norma"}):
        if inv.get((tipo, "Norma", "Norma"), 0) != tipos_norm.get(tipo, 0):
            divergencias_contagem.append(f"relações normativas {tipo}: inventário {inv.get((tipo, 'Norma', 'Norma'), 0)} != arquivo {tipos_norm.get(tipo, 0)}")
    tipos_tema = _contar_por_tipo(registros.relacoes_tema)
    for tipo in sorted(set(tipos_tema) | {t for (t, o, d) in inv if o == "Norma" and d == "outro"}):
        if inv.get((tipo, "Norma", "outro"), 0) != tipos_tema.get(tipo, 0):
            divergencias_contagem.append(f"relações temáticas {tipo}: inventário {inv.get((tipo, 'Norma', 'outro'), 0)} != arquivo {tipos_tema.get(tipo, 0)}")
    total_chunks = sum(len(n["chunks"]) for n in registros.normas) + len(registros.chunks_orfaos)
    if inv.get(("BELONGS_TO", "Chunk", "Norma"), 0) != total_chunks:
        divergencias_contagem.append(f"chunks BELONGS_TO: inventário {inv.get(('BELONGS_TO', 'Chunk', 'Norma'), 0)} != extraídos {total_chunks}")
    if divergencias_contagem:
        verificacoes.append(Verificacao("C2", "contagens_conferidas", "falhou", "; ".join(divergencias_contagem)))
    else:
        verificacoes.append(Verificacao("C2", "contagens_conferidas", "ok", f"nós Norma={len(ids)}; relações normativas={len(registros.relacoes_normativas)}; temáticas={len(registros.relacoes_tema)}"))

    # C4: toda relação aponta para nós existentes no retrato (alvos normativos) e chunks para normas do retrato
    pendencias = []
    for r in registros.relacoes_normativas:
        for campo in ("id_origem", "id_destino"):
            if r[campo] not in ids_set:
                pendencias.append(f"{r['tipo']} {r['id_origem']}->{r['id_destino']} ({campo} fora do retrato)")
    for r in registros.relacoes_tema:
        if r["id_origem"] not in ids_set:
            pendencias.append(f"{r['tipo']} origem {r['id_origem']} fora do retrato")
    for chunk_id in registros.chunks_orfaos:
        pendencias.append(f"chunk {chunk_id} aponta para norma fora do retrato")
    if pendencias:
        verificacoes.append(Verificacao("C4", "alvos_existem_no_retrato", "falhou", "; ".join(pendencias[:5])))
    else:
        verificacoes.append(Verificacao("C4", "alvos_existem_no_retrato", "ok", f"{len(registros.relacoes_normativas)} relações normativas com extremos no retrato"))

    # C5: relacoes_normativas não tem alvo com rótulo diferente de Norma
    fora_de_norma = [
        f"{r['id_origem']}->{r['id_destino']}"
        for r in registros.relacoes_normativas
        if ROTULO_NORMA not in r["rotulos_origem"] or ROTULO_NORMA not in r["rotulos_destino"]
        or ROTULO_CHUNK in r["rotulos_origem"] or ROTULO_CHUNK in r["rotulos_destino"]
    ]
    temas_com_norma_destino = [
        f"{r['id_origem']}->{r['id_destino_no']}"
        for r in registros.relacoes_tema
        if ROTULO_NORMA in r["rotulos_destino"] or ROTULO_CHUNK in r["rotulos_destino"]
    ]
    if fora_de_norma or temas_com_norma_destino:
        verificacoes.append(Verificacao("C5", "alvo_com_rotulo_norma", "falhou", "; ".join((fora_de_norma + temas_com_norma_destino)[:5])))
    else:
        verificacoes.append(Verificacao("C5", "alvo_com_rotulo_norma", "ok", "todo alvo de relacoes_normativas tem rótulo Norma e nenhum Chunk"))

    # C6: ids em formato não canônico listados (listagem, não recusa)
    verificacoes.append(
        Verificacao("C6", "ids_nao_canonicos_listados", "ok", f"{len(registros.ids_nao_canonicos)} id(s) com barra listados no manifesto")
    )

    # C7: todas as sessões em modo de leitura e só consultas da lista fechada
    fora_da_lista = sorted(set(consultas_executadas) - set(CONSULTAS))
    modos_errados = sorted({m for m in modos_de_sessao if m != modo_leitura})
    if not modos_de_sessao or modos_errados or fora_da_lista:
        verificacoes.append(
            Verificacao(
                "C7",
                "escrita_inalcancavel",
                "falhou",
                f"modos fora de leitura: {modos_errados or 'nenhuma sessão registrada'}; consultas fora da lista: {fora_da_lista or 'nenhuma'}",
            )
        )
    else:
        verificacoes.append(
            Verificacao(
                "C7",
                "escrita_inalcancavel",
                "ok",
                f"{len(modos_de_sessao)} sessão(ões) solicitadas em modo {modo_leitura} (o servidor não confirma); consultas dentro da lista fechada",
            )
        )

    # C8: snapshot coerente dentro da transação (prefixos = contagem de Norma = extraídos)
    soma_prefixos = sum(registros.prefixos.values())
    rotulo_norma = registros.rotulos.get(ROTULO_NORMA, 0)
    if soma_prefixos != rotulo_norma or rotulo_norma != len(ids):
        verificacoes.append(
            Verificacao(
                "C8",
                "snapshot_coerente",
                "falhou",
                f"prefixos={soma_prefixos}, contagem Norma={rotulo_norma}, extraídos={len(ids)}: o estado mudou durante a leitura ou a extração está incompleta",
            )
        )
    else:
        verificacoes.append(Verificacao("C8", "snapshot_coerente", "ok", f"prefixos somam {soma_prefixos}, igual à contagem de Norma e aos extraídos"))

    # C9: ordem dos chunks reconferida; divergências com NEXT_CHUNK são registradas, não corrigidas
    reordenados_ok = True
    for norma in registros.normas:
        esperada = sorted(norma["chunks"], key=lambda c: chave_ordem_chunk(norma["id_norma"], c["chunk_id"], c["split"]))
        if esperada != norma["chunks"]:
            reordenados_ok = False
    if reordenados_ok:
        verificacoes.append(
            Verificacao("C9", "ordem_dos_chunks", "ok", f"{len(registros.divergencias_next_chunk)} divergência(s) com NEXT_CHUNK registradas sem reordenar")
        )
    else:
        verificacoes.append(Verificacao("C9", "ordem_dos_chunks", "falhou", "chunks fora da ordem declarada"))

    # C12: tipos declarados em regras.md §10 (checagem com falha nomeada, review M4)
    problemas_tipo = checar_tipos_declarados(registros)
    if problemas_tipo:
        verificacoes.append(Verificacao("C12", "tipos_declarados", "falhou", "; ".join(problemas_tipo[:5])))
    else:
        verificacoes.append(Verificacao("C12", "tipos_declarados", "ok", "campos de normas, chunks e relações com o tipo declarado"))

    # C11: decomposição do isolamento fecha no total de normas (regras.md §15: 159 + 16 + 26.310 = 26.485)
    iso = isolamento_no_subgrafo_normativo(ids, registros.relacoes_normativas)
    soma = iso["com_relacao_nao_autorrelativa"] + iso["apenas_autorrelacao"] + iso["sem_relacao_normativa"]
    problemas_c11 = []
    if soma != iso["total"]:
        problemas_c11.append(f"parcelas somam {soma}, total {iso['total']}")
    contagem_rotulo = registros.rotulos.get(ROTULO_NORMA)
    if contagem_rotulo != iso["total"]:
        problemas_c11.append(f"contagem independente de Norma={contagem_rotulo}, extraídos={iso['total']}")
    if iso["extremos_fora_do_conjunto"]:
        problemas_c11.append(f"{iso['extremos_fora_do_conjunto']} extremo(s) de relação fora do conjunto de normas")
    if problemas_c11:
        verificacoes.append(Verificacao("C11", "isolamento_subgrafo_normativo", "falhou", "; ".join(problemas_c11)))
    else:
        verificacoes.append(
            Verificacao(
                "C11",
                "isolamento_subgrafo_normativo",
                "ok",
                f"{iso['com_relacao_nao_autorrelativa']} + {iso['apenas_autorrelacao']} + {iso['sem_relacao_normativa']} = {iso['total']}",
            )
        )

    # C10: perfil de leitura sem privilégio além do verificado
    try:
        info = verificar_perfil(usuario)
        verificacoes.append(Verificacao("C10", "privilegio_somente_leitura", "ok", f"perfil {info['usuario']} com papéis {', '.join(info['papeis'])}"))
    except PrivilegioInsuficiente as exc:
        verificacoes.append(Verificacao("C10", "privilegio_somente_leitura", "falhou", str(exc)))
    return verificacoes


def verificar_arquivos_gravados(conteudos: Mapping[str, bytes], arquivos: Mapping[str, Mapping[str, Any]]) -> list[Verificacao]:
    """C3: o que foi lido de volta do disco confere com o sha256 e o número de registros do manifesto."""
    problemas = []
    for nome, esperado in arquivos.items():
        dados = conteudos.get(nome)
        if dados is None:
            problemas.append(f"{nome} ausente")
            continue
        if sha256_bytes(dados) != esperado["sha256"]:
            problemas.append(f"{nome} com sha256 divergente")
        linhas = len([linha for linha in dados.split(b"\n") if linha]) if nome.endswith(".jsonl") else None
        if linhas is not None and linhas != esperado["registros"]:
            problemas.append(f"{nome} com {linhas} linha(s), esperado {esperado['registros']}")
    if problemas:
        return [Verificacao("C3", "hash_dos_arquivos", "falhou", "; ".join(problemas))]
    return [Verificacao("C3", "hash_dos_arquivos", "ok", f"{len(arquivos)} arquivo(s) conferidos por sha256 e contagem de registros")]


def contar_nulos(registros: "RegistrosRetrato") -> dict[str, int]:
    """Quantos valores nulos há por campo. Registrado para ratificação, não julgado (M4 e M5)."""
    campos = ("tipo", "orgao", "ementa", "full_text", "data", "numero", "ano")
    contagem = {campo: 0 for campo in campos}
    contagem["chunks.texto"] = 0
    for norma in registros.normas:
        for campo in campos:
            if norma[campo] is None:
                contagem[campo] += 1
        contagem["chunks.texto"] += sum(1 for c in norma["chunks"] if c["texto"] is None)
    return contagem


def contagens_para_manifesto(registros: RegistrosRetrato) -> dict[str, Any]:
    return {
        "nulos_por_campo": contar_nulos(registros),
        "nos_norma": len(registros.normas),
        "chunks_vinculados": sum(len(n["chunks"]) for n in registros.normas),
        "rotulos": dict(sorted(registros.rotulos.items())),
        "prefixos": dict(sorted(registros.prefixos.items())),
        "relacoes_normativas_por_tipo": _contar_por_tipo(registros.relacoes_normativas),
        "relacoes_tema_por_tipo": _contar_por_tipo(registros.relacoes_tema),
        # regras §10 deixa Conceito, Artigo e Orgao no inventário; o filtro de relacoes_tema é decisão
        # do planejador (review M6). Aqui só se registra a distribuição por rótulo de destino.
        "relacoes_tema_por_rotulo_destino": dict(
            sorted(Counter("|".join(sorted(r["rotulos_destino"])) for r in registros.relacoes_tema).items())
        ),
        "inventario_relacoes": registros.inventario,
        "isolamento_subgrafo_normativo": isolamento_no_subgrafo_normativo(
            [n["id_norma"] for n in registros.normas], registros.relacoes_normativas
        ),
    }
