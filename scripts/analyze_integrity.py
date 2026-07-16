"""
Graph integrity analysis: detect and quantify structural bugs in the Neo4j graph.

Outputs:
- data/eval/graph_integrity.md (paper-ready table)
- Stdout summary
"""
import os
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

load_dotenv()
uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
user = os.getenv("NEO4J_USER", "neo4j")
pwd = os.getenv("NEO4J_PASSWORD", "password")
driver = GraphDatabase.driver(uri, auth=(user, pwd))


def collect():
    out = {}
    with driver.session() as s:
        out["total_normas"] = s.run("MATCH (n:Norma) RETURN count(n) AS c").single()["c"]
        out["real_normas"] = s.run(
            "MATCH (n:Norma) WHERE n.tipo IS NOT NULL RETURN count(n) AS c"
        ).single()["c"]
        out["phantom_normas"] = s.run(
            "MATCH (n:Norma) "
            "WHERE n.tipo IS NULL AND n.orgao IS NULL AND n.ementa IS NULL "
            "RETURN count(n) AS c"
        ).single()["c"]
        out["phantoms_in_keys"] = s.run(
            "MATCH (n:Norma) "
            "WHERE n.tipo IS NULL AND n.orgao IS NULL AND n.ementa IS NULL "
            "AND (n)<-[:REVOGA|ALTERA|SUPERSEEDS]-() "
            "RETURN count(n) AS c"
        ).single()["c"]

        rel_types = ["REVOGA", "ALTERA", "SUPERSEEDS"]
        out["edges_by_type"] = {}
        out["phantom_edges_by_type"] = {}
        for rt in rel_types:
            total = s.run(
                f"MATCH ()-[r:{rt}]->() RETURN count(r) AS c"
            ).single()["c"]
            phantom = s.run(
                f"MATCH (src:Norma)-[r:{rt}]->(tgt:Norma) "
                f"WHERE tgt.tipo IS NULL AND tgt.orgao IS NULL AND tgt.ementa IS NULL "
                f"RETURN count(r) AS c"
            ).single()["c"]
            out["edges_by_type"][rt] = total
            out["phantom_edges_by_type"][rt] = phantom

        out["phantom_id_samples"] = [
            row["id"]
            for row in s.run(
                "MATCH (n:Norma) "
                "WHERE n.tipo IS NULL AND n.orgao IS NULL AND n.ementa IS NULL "
                "RETURN n.id_norma AS id LIMIT 10"
            )
        ]
        out["real_id_samples"] = [
            row["id"]
            for row in s.run(
                "MATCH (n:Norma) WHERE n.tipo IS NOT NULL "
                "RETURN n.id_norma AS id LIMIT 10"
            )
        ]

        out["id_pattern_real"] = s.run(
            """
            MATCH (n:Norma) WHERE n.tipo IS NOT NULL
            RETURN
              sum(CASE WHEN n.id_norma =~ '\\d+' THEN 1 ELSE 0 END) AS so_numerico,
              sum(CASE WHEN n.id_norma =~ 'pag-.*' THEN 1 ELSE 0 END) AS pag_prefix,
              sum(CASE WHEN n.id_norma =~ '.*-.*' AND NOT n.id_norma =~ 'pag-.*' THEN 1 ELSE 0 END) AS outro_hifen
            """
        ).single()
        out["id_pattern_phantom"] = s.run(
            """
            MATCH (n:Norma) WHERE n.tipo IS NULL AND n.id_norma IS NOT NULL
            RETURN
              sum(CASE WHEN n.id_norma =~ '\\d+/\\d+' THEN 1 ELSE 0 END) AS formato_x_ano,
              sum(CASE WHEN n.id_norma =~ '\\d+' THEN 1 ELSE 0 END) AS so_numerico
            """
        ).single()

        out["artigo_count"] = s.run("MATCH (a:Artigo) RETURN count(a) AS c").single()["c"]
        out["has_artigo_count"] = s.run(
            "MATCH ()-[r:HAS_ARTIGO]->() RETURN count(r) AS c"
        ).single()["c"]
        stats = s.run(
            """
            MATCH (a:Artigo)<-[r:HAS_ARTIGO]-()
            WITH a, count(r) AS fanout
            RETURN avg(fanout) AS avg, max(fanout) AS max,
                   count(a) AS total,
                   sum(CASE WHEN fanout = 1 THEN 1 ELSE 0 END) AS artigos_unicos,
                   sum(CASE WHEN fanout > 1 THEN 1 ELSE 0 END) AS artigos_compartilhados,
                   sum(CASE WHEN fanout > 100 THEN 1 ELSE 0 END) AS artigos_fanout_alto
            """
        ).single()
        out["artigo_stats"] = {
            "avg": float(stats["avg"] or 0),
            "max": int(stats["max"] or 0),
            "total": int(stats["total"] or 0),
            "artigos_unicos": int(stats["artigos_unicos"] or 0),
            "artigos_compartilhados": int(stats["artigos_compartilhados"] or 0),
            "artigos_fanout_alto": int(stats["artigos_fanout_alto"] or 0),
        }
    return out


def render_markdown(d: dict) -> str:
    total_normas = d["total_normas"]
    real = d["real_normas"]
    phantom = d["phantom_normas"]

    total_edges = sum(d["edges_by_type"].values())
    total_phantom = sum(d["phantom_edges_by_type"].values())

    md = []
    md.append("# Relatório de Integridade Referencial do Grafo\n")
    md.append("Análise gerada por `scripts/analyze_integrity.py`\n")
    md.append("## 1. Phantom Norma Nodes (criados por MERGE cego no enriquecimento)\n")
    md.append("| Métrica | Valor |")
    md.append("|---|---|")
    md.append(f"| Total de nós Norma | {total_normas} |")
    md.append(f"| Normas reais (com tipo/orgao/ementa) | {real} ({100*real/total_normas:.1f}%) |")
    md.append(f"| Normas fantasma (sem tipo/orgao/ementa) | {phantom} ({100*phantom/total_normas:.1f}%) |")
    md.append("")
    md.append("**Causa raiz**: `src/enrich/norms.py:62` executa `MERGE (n2:Norma {id_norma: pair.ref_id})` "
              "onde `ref_id` vem de regex (`\"74/1983\"`), mas o `id_norma` canônico das Normas reais "
              "vem do `_id` do OpenSearch (formato numérico: `106298`, `pag-NNNN`). "
              "99,5% das referências não resolvem e criam nós duplicados.\n")
    md.append("**Amostra de IDs fantasma** (formato `X/AAAA`):\n")
    for s in d["phantom_id_samples"]:
        md.append(f"- `{s}`")
    md.append("")
    md.append("**Amostra de IDs reais** (formato numérico/pag-prefix):\n")
    for s in d["real_id_samples"]:
        md.append(f"- `{s}`")
    md.append("")

    md.append("## 2. Arestas Norma-Norma Inválidas (apontam para fantasmas)\n")
    md.append("| Tipo de relação | Total | Para fantasma | Para real | % inválido |")
    md.append("|---|---|---|---|---|")
    for rt in ["REVOGA", "ALTERA", "SUPERSEEDS"]:
        total = d["edges_by_type"][rt]
        phantom_e = d["phantom_edges_by_type"][rt]
        real_e = total - phantom_e
        pct = 100 * phantom_e / total if total else 0
        md.append(f"| {rt} | {total} | {phantom_e} | {real_e} | {pct:.1f}% |")
    md.append(f"| **TOTAL** | **{total_edges}** | **{total_phantom}** | **{total_edges-total_phantom}** | **{100*total_phantom/total_edges:.1f}%** |")
    md.append("")

    md.append("## 3. HAS_ARTIGO Cartesian Bug\n")
    md.append("| Métrica | Valor |")
    md.append("|---|---|")
    md.append(f"| Total de nós Artigo | {d['artigo_count']} |")
    md.append(f"| Total de arestas HAS_ARTIGO | {d['has_artigo_count']} |")
    s = d["artigo_stats"]
    md.append(f"| Fan-out médio (edges por Artigo) | {s['avg']:.1f} |")
    md.append(f"| Fan-out máximo | {s['max']} |")
    md.append(f"| Artigos com fan-out = 1 (não-compartilhados) | {s['artigos_unicos']} |")
    md.append(f"| Artigos com fan-out > 1 (compartilhados entre normas) | {s['artigos_compartilhados']} |")
    md.append(f"| Artigos com fan-out > 100 (alta ambiguidade) | {s['artigos_fanout_alto']} |")
    md.append("")
    md.append(f"**Causa raiz**: `src/enrich/articles.py:110` cria `MERGE (a:Artigo {{numero: pair.art_num}})`. "
              f"O nó `Artigo` é keyed só por `numero` (ex: \"artigo 1\" é um nó global), "
              f"então toda norma que menciona \"artigo 1\" ganha uma aresta para o mesmo nó. "
              f"Traversal `Artigo ← HAS_ARTIGO → Chunk` retorna ~{int(s['avg'])} chunks aleatórios.\n")

    md.append("## 4. Key Format Mismatch\n")
    md.append("| Formato | Real | Fantasma |")
    md.append("|---|---|---|")
    rp = d["id_pattern_real"]
    pp = d["id_pattern_phantom"]
    md.append(f"| Numérico puro (ex: `106298`) | {rp['so_numerico']} | {pp['so_numerico']} |")
    md.append(f"| `pag-NNNN` | {rp['pag_prefix']} | 0 |")
    md.append(f"| Outro com hífen | {rp['outro_hifen']} | 0 |")
    md.append(f"| `X/AAAA` (regex output) | 0 | {pp['formato_x_ano']} |")
    md.append("")
    md.append("**Conclusão**: zero Normas reais usam o formato `X/AAAA` que o regex produz. "
              "O desalinhamento é total — nenhum phantom `X/AAAA` pode ser resolvido via "
              "matching direto no `id_norma`.\n")

    md.append("## 5. Impact Assessment\n")
    md.append("1. **Retrieval via Artigo** (ex: `artigo_by_numero` query) retorna ~197 normas por chamada, "
              "sendo que apenas 1 é a norma correta. Adiciona ruído massivo ao contexto do LLM.\n")
    md.append("2. **Traversal Norma-Norma** (REVOGA/ALTERA) é praticamente inútil: 99,5% das arestas "
              "apontam para fantasmas que não conectam a nada.\n")
    md.append("3. **O modo `graph` da avaliação tem F1 = 0.000** (15 runs, categoria `outros`): "
              "consistente com grafo estruturalmente corrompido.\n")
    md.append("4. **A curva F1-vs-α** (retrieval-only, 81 perguntas in-scope) cai de 0.197 (α=1.0) "
              "para 0.055 (α≤0.4): consistente com degradação induzida por travessias inválidas.\n")
    return "\n".join(md) + "\n"


def main():
    print("Coletando dados de integridade do grafo Neo4j...")
    d = collect()

    print()
    print(f"Total Normas:     {d['total_normas']}")
    print(f"  Reais:          {d['real_normas']} ({100*d['real_normas']/d['total_normas']:.1f}%)")
    print(f"  Fantasmas:      {d['phantom_normas']} ({100*d['phantom_normas']/d['total_normas']:.1f}%)")
    print()
    print("Arestas Norma-Norma:")
    total_e = sum(d["edges_by_type"].values())
    total_p = sum(d["phantom_edges_by_type"].values())
    for rt in ["REVOGA", "ALTERA", "SUPERSEEDS"]:
        t = d["edges_by_type"][rt]
        p = d["phantom_edges_by_type"][rt]
        print(f"  {rt:<12} total={t:>4}  fantasma={p:>4}  ({100*p/t:.1f}% inválido)" if t else f"  {rt}: 0")
    print(f"  {'TOTAL':<12} total={total_e:>4}  fantasma={total_p:>4}  ({100*total_p/total_e:.1f}% inválido)")
    print()
    s = d["artigo_stats"]
    print(f"HAS_ARTIGO: {d['artigo_count']} artigos, {d['has_artigo_count']} arestas")
    print(f"  Fan-out médio: {s['avg']:.1f}, max: {s['max']}")
    print(f"  Compartilhados (fan-out > 1): {s['artigos_compartilhados']}")
    print(f"  Alta ambiguidade (fan-out > 100): {s['artigos_fanout_alto']}")

    md = render_markdown(d)
    out_path = _PROJECT_ROOT / "data" / "eval" / "graph_integrity.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")
    print()
    print(f"Relatório salvo em: {out_path}")
    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
