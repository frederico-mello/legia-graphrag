"""Gerador do retrato sintético mínimo (tarefa 0.4): duas normas e uma relação, com semente fixa.

Os dados são fictícios e marcados como tal. Servem aos testes de integração (driver falso) e
nunca são resultado empírico. Com a mesma semente, o grafo gerado é idêntico byte a byte.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta

SEMENTE_PADRAO = 42
BANCO_SINTETICO = "estudo_sintetico"
VOCABULARIO = (
    "sintetico", "artigo", "servico", "dotacao", "regimento", "campus",
    "ensino", "pesquisa", "extensao", "conselho", "portaria", "orcamento",
)


@dataclass(frozen=True)
class GrafoSintetico:
    usuario: str
    papeis: tuple[str, ...]
    privilegios: tuple[str, ...]
    bancos: tuple[str, ...]
    versao_servidor: dict
    constraints: tuple[dict, ...]
    normas: tuple[dict, ...]
    chunks: tuple[dict, ...]
    next_chunk: tuple[tuple[str, str], ...]
    relacoes_normativas: tuple[dict, ...]
    relacoes_tema: tuple[dict, ...]


def gerar_grafo_sintetico(semente: int = SEMENTE_PADRAO) -> GrafoSintetico:
    rng = random.Random(semente)
    normas = []
    chunks = []
    next_chunk = []
    base_data = datetime(2000, 1, 1, 12, 0, 0)
    for indice, id_norma in enumerate(("9001", "9002"), start=1):
        ementa = "norma sintetica " + " ".join(rng.sample(VOCABULARIO, 4))
        corpo = " ".join(rng.choice(VOCABULARIO) for _ in range(40))
        full_text = f"NORMA SINTETICA Nº {indice} (dados de teste, sem valor jurídico). {ementa}. {corpo}."
        normas.append(
            {
                "id_norma": id_norma,
                "tipo": "Norma",
                "data": base_data + timedelta(days=rng.randint(0, 365)),
                "orgao": "ORGAO SINTETICO",
                "ementa": ementa,
                "full_text": full_text,
            }
        )
        meio = len(full_text) // 2
        ids_chunks = [f"{id_norma}-chunk-{idx:04d}" for idx in (0, 1)]
        for split, (chunk_id, trecho) in enumerate(zip(ids_chunks, (full_text[:meio], full_text[meio:]))):
            chunks.append({"chunk_id": chunk_id, "id_norma": id_norma, "split": split, "texto": trecho})
        next_chunk.append((ids_chunks[0], ids_chunks[1]))

    relacao = {
        "id_origem": "9002",
        "id_destino": "9001",
        "tipo": "REVOGA",
        "propriedades": {"weight": 1.0},
    }
    return GrafoSintetico(
        usuario="legia_leitura",
        papeis=("PUBLIC", "reader"),
        privilegios=("GRANT MATCH {*} ON GRAPH * NODE * (sintetico)",),
        bancos=(BANCO_SINTETICO,),
        versao_servidor={"name": "Neo4j Kernel (sintetico)", "versions": ["0.0.0-sintetico"], "edition": "sintetica"},
        constraints=(
            {
                "name": "constraint_norma_id_sintetica",
                "type": "UNIQUENESS",
                "entityType": "NODE",
                "labelsOrTypes": ["Norma"],
                "properties": ["id_norma"],
            },
        ),
        normas=tuple(normas),
        chunks=tuple(chunks),
        next_chunk=tuple(next_chunk),
        relacoes_normativas=(relacao,),
        relacoes_tema=(),
    )
