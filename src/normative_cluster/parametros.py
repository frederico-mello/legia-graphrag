"""Parâmetros fixados do estudo (regras.md §2, §6 e §7), gravados no manifesto sem segredos.

Este módulo é a fonte única dos valores. Um teste confere cada valor contra o texto de
regras.md, para que uma mudança silenciosa apareça como falha. Parâmetros de etapas ainda
não implementadas (vetorização, k, comunidades) são registrados aqui como declarados, não
como resultados.
"""

from __future__ import annotations

PARAMETROS_DO_ESTUDO: dict[str, dict] = {
    "elegibilidade": {"tipos_elegiveis": ["ALTERA", "REVOGA"]},
    "viabilidade": {"min_u_cmp": 30, "min_arestas_elegiveis": 10},
    "vetorizacao": {
        "campo": "full_text",
        "fallback": "chunks",
        "token_pattern": r"(?u)\b\w{2,}\b",
        "ngram_range": [1, 2],
        "min_df": 1,
        "max_df": 1.0,
        "norm": "l2",
        "sublinear_tf": False,
        "use_idf": True,
    },
    "agrupamento": {
        "kmeans_random_state": 42,
        "kmeans_n_init": 10,
        "k_min": 2,
        "k_teto": 10,
        "silhouette_amostra_max": 2000,
        "amostra_rng_seed": 42,
    },
    "grafo": {"louvain_resolution": 1.0, "louvain_seed": 42, "weight": None},
    "amostragem": {"rng_seed": 42, "reposicao": False},
}
