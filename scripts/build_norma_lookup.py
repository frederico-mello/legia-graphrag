"""Constroi lookup table id_norma -> Citation a partir do primeiro chunk de cada Norma.

Para cada Norma no Neo4j, le o primeiro chunk (split=0 ou '0') e extrai
a citacao canonica (tipo, numero, ano) do cabecalho usando o parser
estendido que reconhece tanto formato curto ("Res 9/2024") quanto
formato longo ("RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982").

Persiste o resultado em data/eval/norma_lookup.json.

Uso:
    python scripts/build_norma_lookup.py           # skip se existe
    python scripts/build_norma_lookup.py --force   # regenera
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.legia_graphrag import get_neo4j_driver
from src.evaluation.metrics import parse_citations, Citation

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_OUTPUT = "data/eval/norma_lookup.json"
COVERAGE_OUTPUT = "data/eval/norma_lookup_coverage.txt"

QUERY = """
MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
WHERE c.split = 0 OR c.split = '0'
WITH n, c
ORDER BY c.split ASC
WITH n, head(collect(c)) AS first_chunk
RETURN n.id_norma AS id_norma, first_chunk.content AS content
"""


def build_lookup() -> dict[str, list[dict]]:
    """Constroi o lookup. Retorna dict {id_norma: [cit_dict, ...]}."""
    d = get_neo4j_driver()
    s = d.session()
    result: dict[str, list[dict]] = {}
    total = 0
    parsed = 0
    t0 = time.perf_counter()

    for row in s.run(QUERY):
        total += 1
        id_norma = row["id_norma"]
        content = row["content"]
        if not content:
            continue
        cits = parse_citations(content)
        if cits:
            parsed += 1
            result[id_norma] = [
                {"tipo": c.tipo, "numero": c.numero, "ano": c.ano}
                for c in cits
            ]
    s.close()
    d.close()

    elapsed = time.perf_counter() - t0
    return {
        "_data": result,
        "_stats": {
            "total_normas": total,
            "parsed_normas": parsed,
            "coverage_pct": round(100 * parsed / total, 2) if total else 0,
            "elapsed_seconds": round(elapsed, 2),
        },
    }


def write_coverage_report(stats: dict, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"Total normas: {stats['total_normas']}\n")
        f.write(f"Com citation: {stats['parsed_normas']}\n")
        f.write(f"Cobertura: {stats['coverage_pct']}%\n")
        f.write(f"Tempo: {stats['elapsed_seconds']}s\n")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--output", default=DEFAULT_OUTPUT)
    p.add_argument("--coverage-output", default=COVERAGE_OUTPUT)
    p.add_argument("--force", action="store_true", help="Regenerar mesmo se existir")
    args = p.parse_args()

    out = Path(args.output)
    if out.exists() and not args.force:
        logger.info("%s ja existe. Use --force para regenerar.", out)
        # Carregar e reportar stats mesmo assim
        data = json.loads(out.read_text(encoding="utf-8"))
        if "_stats" in data:
            write_coverage_report(data["_stats"], args.coverage_output)
            print(f"  Cobertura: {data['_stats']['coverage_pct']}%")
        return 0

    logger.info("Construindo lookup a partir de Neo4j...")
    payload = build_lookup()
    stats = payload["_stats"]
    data = payload["_data"]

    # Persiste com stats no topo
    out.parent.mkdir(parents=True, exist_ok=True)
    final = {"_stats": stats, **data}
    out.write_text(json.dumps(final, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    write_coverage_report(stats, args.coverage_output)

    print(f"✅ Lookup salvo em {out}")
    print(f"   Cobertura: {stats['parsed_normas']}/{stats['total_normas']} ({stats['coverage_pct']}%)")
    print(f"   Tempo: {stats['elapsed_seconds']}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
