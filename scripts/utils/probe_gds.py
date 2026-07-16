#!/usr/bin/env python3
"""
Probe de capacidades do Neo4j para a avaliação do GraphRAG.

Verifica:
    1. Versão do Neo4j e do plugin GDS (Graph Data Science), se instalado
    2. Lista de procedures GDS disponíveis (PageRank, Louvain, Betweenness, etc.)
    3. Estatísticas topológicas básicas do grafo (densidade, componentes,
       distribuição de grau por label)

Uso:
    python scripts/utils/probe_gds.py

Saída:
    Relatório legível em stdout. Sem efeitos colaterais (apenas leitura).

Dependências:
    Apenas neo4j (já no requirements.txt) + python-dotenv.
"""

from __future__ import annotations

import logging
import os
import sys
from collections import Counter
from typing import Any

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from neo4j import GraphDatabase

logging.basicConfig(level=logging.WARNING)
log = logging.getLogger("probe_gds")


def _require(var: str) -> str:
    v = os.getenv(var)
    if not v:
        sys.exit(f"❌ Variável {var} ausente no .env")
    return v


def _run(session, cypher: str, **params) -> Any:
    return session.run(cypher, **params)


def check_gds(session) -> dict:
    """Verifica disponibilidade do GDS e suas procedures."""
    info: dict[str, Any] = {"installed": False, "version": None, "algorithms": []}

    try:
        rec = _run(session, "RETURN gds.version() AS v").single()
        if rec and rec["v"]:
            info["installed"] = True
            info["version"] = rec["v"]
    except Exception as e:
        info["error"] = str(e)[:200]
        return info

    wanted = [
        "gds.pageRank",
        "gds.betweenness",
        "gds.louvain",
        "gds.wcc",
        "gds.scc",
        "gds.degree",
        "gds.closeness",
        "gds.eigenvector",
        "gds.nodeSimilarity",
        "gds.knn",
    ]
    try:
        result = _run(
            session,
            "SHOW PROCEDURES YIELD name WHERE name STARTS WITH 'gds.' RETURN name",
        )
        available = {r["name"] for r in result}
        info["algorithms"] = [a for a in wanted if a in available]
        info["total_procedures"] = len(available)
    except Exception as e:
        info["algorithm_query_error"] = str(e)[:200]

    return info


def graph_stats(session) -> dict:
    """Estatísticas topológicas básicas via Cypher puro (corrigido)."""
    stats: dict[str, Any] = {}

    # Total de nós (query simples, sem agregação ambígua)
    try:
        rec = _run(session, "MATCH (n) RETURN count(n) AS total")
        stats["total_nodes"] = rec.single()["total"]
    except Exception as e:
        stats["nodes_error"] = str(e)[:200]

    # Contagem por label (UNWIND para nodes com múltiplos labels)
    try:
        rec = _run(
            session,
            "MATCH (n) UNWIND labels(n) AS label "
            "RETURN label, count(*) AS cnt "
            "ORDER BY cnt DESC",
        )
        stats["nodes_by_label"] = {r["label"]: r["cnt"] for r in rec}
    except Exception as e:
        stats["nodes_by_label_error"] = str(e)[:200]

    # Total de relacionamentos
    try:
        rec = _run(session, "MATCH ()-[r]->() RETURN count(r) AS total")
        stats["total_relationships"] = rec.single()["total"]
    except Exception as e:
        stats["rels_error"] = str(e)[:200]

    # Contagem por tipo de relacionamento
    try:
        rec = _run(
            session,
            "MATCH ()-[r]->() RETURN type(r) AS t, count(r) AS cnt "
            "ORDER BY cnt DESC",
        )
        stats["rels_by_type"] = {r["t"]: r["cnt"] for r in rec}
    except Exception as e:
        stats["rels_by_type_error"] = str(e)[:200]

    # Densidade (direcionada)
    if stats.get("total_nodes") and stats.get("total_relationships"):
        n = stats["total_nodes"]
        max_rels = n * (n - 1)
        stats["density_directed"] = (
            stats["total_relationships"] / max_rels if max_rels else 0
        )

    # Diagnóstico de Normas: esquema de propriedades e amostra de id_norma
    try:
        rec = _run(
            session,
            "MATCH (n:Norma) RETURN keys(n) AS props, count(*) AS cnt "
            "ORDER BY cnt DESC LIMIT 5",
        )
        stats["norma_property_schemas"] = [
            {"props": r["props"], "count": r["cnt"]} for r in rec
        ]
    except Exception as e:
        stats["norma_props_error"] = str(e)[:200]

    try:
        rec = _run(
            session,
            "MATCH (n:Norma) RETURN n.id_norma AS id LIMIT 5",
        )
        stats["sample_norma_ids"] = [r["id"] for r in rec]
    except Exception as e:
        stats["norma_sample_error"] = str(e)[:200]

    # Top-5 Normas por out-degree
    try:
        rec = _run(
            session,
            "MATCH (n:Norma) "
            "OPTIONAL MATCH (n)-[r]->() "
            "RETURN n.id_norma AS id, count(r) AS out_degree "
            "ORDER BY out_degree DESC LIMIT 5",
        )
        stats["top_normas_out_degree"] = [
            {"id": r["id"], "out_degree": r["out_degree"]} for r in rec
        ]
    except Exception as e:
        stats["top_normas_error"] = str(e)[:200]

    # Diagnóstico HAS_ARTIGO: média de (Norma)-[:HAS_ARTIGO]-> por Artigo
    # Se for ~500k, é produto cartesiano (bug); se for ~1, é normal
    try:
        rec = _run(
            session,
            "MATCH (a:Artigo)<-[r:HAS_ARTIGO]-() "
            "WITH a, count(r) AS degree "
            "RETURN avg(degree) AS avg_has_artigo_in, "
            "max(degree) AS max_has_artigo_in",
        )
        row = rec.single()
        if row:
            stats["has_artigo_diagnostic"] = {
                "avg_per_artigo": row["avg_has_artigo_in"],
                "max_per_artigo": row["max_has_artigo_in"],
            }
    except Exception as e:
        stats["has_artigo_diag_error"] = str(e)[:200]

    return stats


def main() -> None:
    uri = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = _require("NEO4J_PASSWORD")

    print(f"🔌 Conectando a {uri} ...")
    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        with driver.session() as session:
            try:
                v = _run(session, "RETURN dbms.components() AS c").single()
                print("\n📦 Neo4j:", v["c"] if v else "?")
            except Exception as e:
                print(f"\n⚠️ Não consegui obter versão do Neo4j: {e}")

            print("\n" + "=" * 60)
            print("🧠 GDS (Graph Data Science)")
            print("=" * 60)
            gds = check_gds(session)
            if gds["installed"]:
                print(f"  ✅ Instalado (versão {gds['version']})")
                print(
                    f"  📊 {gds.get('total_procedures', '?')} procedures, "
                    f"algoritmos de interesse:"
                )
                for alg in gds["algorithms"]:
                    print(f"     • {alg}")
                missing = [
                    a
                    for a in [
                        "gds.pageRank",
                        "gds.louvain",
                        "gds.betweenness",
                        "gds.wcc",
                    ]
                    if a not in gds["algorithms"]
                ]
                if missing:
                    print(f"  ⚠️ Ausentes (podem ser necessários): {missing}")
            else:
                print("  ❌ GDS NÃO instalado")
                print(
                    "     Para instalar: baixe o .jar em "
                    "https://neo4j.com/download-center/#gds"
                )
                print(
                    "     e coloque em $NEO4J_HOME/plugins/ (depois reinicie o Neo4j)."
                )
                print(
                    "     Alternativa: análise topológica via networkx "
                    "(exportando nós/arestas para Python)."
                )

            print("\n" + "=" * 60)
            print("📊 Estatísticas topológicas básicas (Cypher puro)")
            print("=" * 60)
            stats = graph_stats(session)
            print(f"  Nós totais: {stats.get('total_nodes', '?')}")
            if "nodes_by_label" in stats:
                for lbl, c in stats["nodes_by_label"].items():
                    print(f"    {lbl:<25} {c}")
            print(f"\n  Relacionamentos: {stats.get('total_relationships', '?')}")
            if "rels_by_type" in stats:
                for t, c in stats["rels_by_type"].items():
                    print(f"    {t:<25} {c}")
            if "density_directed" in stats:
                print(f"\n  Densidade (dir.): {stats['density_directed']:.6f}")

            print("\n  Diagnóstico Normas (propriedades):")
            for s in stats.get("norma_property_schemas", []):
                print(f"    props={s['props']}")
                print(f"    count={s['count']}")

            print("\n  Amostra de id_norma:")
            for sid in stats.get("sample_norma_ids", []):
                print(f"    {sid!r}")

            print("\n  Diagnóstico HAS_ARTIGO (procura cartesian bug):")
            diag = stats.get("has_artigo_diagnostic")
            if diag:
                print(
                    f"    Média HAS_ARTIGO por Artigo: "
                    f"{diag['avg_per_artigo']:.1f}"
                )
                print(f"    Máximo: {diag['max_per_artigo_in']}")
                if diag["avg_per_artigo"] > 100:
                    print(
                        "    ⚠️  MÉDIA ALTA — provável produto cartesiano "
                        "(Artigo conectado a múltiplas Normas)."
                    )

            if "top_normas_out_degree" in stats:
                print("\n  Top-5 Normas por out-degree:")
                for n in stats["top_normas_out_degree"]:
                    print(f"    {n['id']!r:<50} {n['out_degree']}")

    finally:
        driver.close()

    print("\n✅ Probe concluído (apenas leitura, sem alterações).")


if __name__ == "__main__":
    main()
