"""
Enriquecimento: Normas e relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS).
"""

import logging
import re
import unicodedata

from src.constants import RELATION_WEIGHTS
from src.evaluation.metrics import parse_citations

from .patterns import extract_norma_references
from .progress import ProgressBar

logger = logging.getLogger(__name__)


def _is_canonical_id_format(ref_id: str) -> bool:
    """Verifica se ref_id parece com um id_norma canonico (OpenSearch _id).

    O id_norma real vem do _id do OpenSearch e tem formato:
      - Numerico puro: "106298", "114525"
      - pag-prefix: "pag-6550", "pag-3037"

    O regex de extracao produz "X/AAAA" (ex: "74/1983") que NAO bate
    com nenhum id_norma real. Esta funcao identifica esse caso para
    evitar criar nos Norma fantasma via MERGE.
    """
    if not ref_id:
        return False
    if ref_id.isdigit():
        return True
    if ref_id.startswith("pag-"):
        return True
    return False


def _normalize_tipo(tipo: str) -> str:
    """Normaliza tipo para forma canonica (NFKD + lower + strip)."""
    text = unicodedata.normalize("NFKD", tipo)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower().strip()


def _parse_norma_number(raw: str) -> tuple[str, int | None]:
    """'74/1983' -> ('74', 1983).  '10.261' -> ('10.261', None)."""
    m = re.match(r"^(\d+(?:\.\d+)?)(?:/(\d{2,4}))?$", raw)
    if not m:
        return raw, None
    num = m.group(1)
    ano_str = m.group(2)
    if ano_str:
        n = int(ano_str)
        if n < 100:
            n = 2000 + n if n < 90 else 1900 + n
        ano = n
    else:
        ano = None
    return num, ano


def _resolve_ref(tipo: str, numero_raw: str, reverse_lookup: dict) -> str | None:
    """Resolve (tipo, numero_raw) para id_norma real via reverse lookup.

    Returns:
        id_norma se encontrado, None se nao resolvido.
    """
    if not tipo or not numero_raw:
        return None
    tipo_norm = _normalize_tipo(tipo)
    num, ano = _parse_norma_number(numero_raw)
    if ano is None:
        return None
    num_norm = num.lstrip("0") or "0"
    return reverse_lookup.get((tipo_norm, num_norm, ano))


def _build_reverse_lookup(session) -> dict:
    """Constroi reverse lookup (tipo, numero, ano) -> id_norma

    Lê o primeiro chunk (split=0) de cada Norma Legislação, extrai a
    auto-identidade via parse_citations e mapeia para o id_norma real.

    Exclui notícias (id_norma prefixado com 'not-') e páginas ('pag-').
    """
    query = """
    MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
    WHERE c.split = 0 OR c.split = '0'
    WITH n.id_norma AS id_norma, c.content AS content
    ORDER BY id_norma
    RETURN id_norma, content
    """
    lookup: dict = {}
    collisions = 0
    excluded = 0
    no_parse = 0
    seen_normas: set = set()

    for row in session.run(query):
        id_norma = row["id_norma"]

        if id_norma in seen_normas:
            continue
        seen_normas.add(id_norma)

        if id_norma.startswith("not-") or id_norma.startswith("pag-") or id_norma.startswith("grad-"):
            excluded += 1
            continue

        content = row["content"]
        if not content:
            no_parse += 1
            continue

        cits = parse_citations(content)
        if not cits:
            no_parse += 1
            continue

        cit = cits[0]
        key = (cit.tipo, cit.numero.lstrip("0") or "0", cit.ano)

        if key in lookup:
            if lookup[key] != id_norma:
                collisions += 1
                logger.warning(
                    "Colisao reverse lookup: %s -> %s (existente) e %s (nova)",
                    key, lookup[key], id_norma,
                )
            continue

        lookup[key] = id_norma

    logger.info(
        "Reverse lookup: %d entradas, %d colisoes, %d excluidas, %d sem parse",
        len(lookup), collisions, excluded, no_parse,
    )
    return lookup


def enrich_normas(driver):
    """
    Verifica e relata normas ja existentes no grafo.

    As normas ja foram criadas pelo migrate_opensearch_to_neo4j.py.
    """
    print("\n⚖️  Verificando nos Norma existentes no grafo...")

    with driver.session() as session:
        query = """
        MATCH (n:Norma)
        WHERE n.id_norma IS NOT NULL
        RETURN count(n) AS total
        """
        result = session.run(query)
        records = list(result)
        count = records[0]["total"] if records else 0

        print(f"  ✅ {count} normas encontradas no grafo")
        return count


def _batch_create_relationships(
    session, rel_type, pairs, weight, reverse_lookup, existing_ids, stats, stats_key,
):
    """
    Cria relacionamentos em batch usando UNWIND.

    Cada pair e uma tupla (norma_id, (tipo, numero_raw)). Resolve via
    reverse lookup antes do MERGE para evitar criar nos fantasma.

    O fallback canonical so aceita refs cujo id_norma alvo exista no
    grafo (verificado via existing_ids).
    """
    if not pairs:
        return 0

    unique_pairs = list(dict.fromkeys(pairs))
    resolved_pairs = []

    for nid, (tipo, numero_raw) in unique_pairs:
        resolved = _resolve_ref(tipo, numero_raw, reverse_lookup)
        if resolved is not None:
            resolved_pairs.append((nid, resolved))
            stats[f"{stats_key}_resolved_via_lookup"] += 1
        elif _is_canonical_id_format(numero_raw) and numero_raw in existing_ids:
            resolved_pairs.append((nid, numero_raw))
            stats[f"{stats_key}_fallback_canonical"] += 1
        else:
            stats[f"{stats_key}_unresolved_skipped"] += 1

    if not resolved_pairs:
        return 0

    unique_resolved = list(dict.fromkeys(resolved_pairs))

    try:
        result = session.run(
            f"""
            UNWIND $pairs AS pair
            MATCH (n1:Norma {{id_norma: pair.norma_id}})
            MERGE (n2:Norma {{id_norma: pair.ref_id}})
            MERGE (n1)-[r:{rel_type}]->(n2)
            SET r.weight = $weight
            RETURN count(r) AS created
        """,
            pairs=[{"norma_id": nid, "ref_id": rid} for nid, rid in unique_resolved],
            weight=weight,
        )
        record = list(result)
        return record[0]["created"] if record else len(unique_resolved)
    except Exception as e:
        logger.debug("Erro no batch UNWIND %s: %s", rel_type, e)
        return 0


def _count_normas(session):
    """Conta o total de normas no grafo."""
    result = session.run(
        "MATCH (n:Norma) WHERE n.id_norma IS NOT NULL RETURN count(n) AS total"
    )
    return list(result)[0]["total"]


def _fetch_norma_texts(session, offset, batch_size):
    """Busca um batch de normas com ementa e full_text."""
    result = session.run(
        """
        MATCH (n:Norma)
        WHERE n.id_norma IS NOT NULL
        RETURN n.id_norma AS norma_id,
               n.ementa AS ementa,
               n.full_text AS full_text
        ORDER BY n.id_norma
        SKIP $offset
        LIMIT $batch_size
        """,
        offset=offset,
        batch_size=batch_size,
    )
    return list(result)


def _fetch_chunk_contents(session, batch_ids):
    """Busca conteudos dos chunks de um batch de normas."""
    result = session.run(
        """
        MATCH (c:Chunk)-[:BELONGS_TO]->(n:Norma)
        WHERE n.id_norma IN $batch_ids
        RETURN n.id_norma AS norma_id, collect(c.content) AS contents
        """,
        batch_ids=batch_ids,
    )
    return {row["norma_id"]: row["contents"] for row in result}


def _extract_refs_from_batch(records, chunks_map, stats):
    """Extrai referencias ALTERA, REVOGA, SUPERSEEDS de um batch de normas.

    Returns:
        Tuple de tres listas: (altera_pairs, revoga_pairs, superseeds_pairs).
    """
    altera_pairs = []
    revoga_pairs = []
    superseeds_pairs = []

    for record in records:
        norma_id = record["norma_id"]
        ementa = record.get("ementa", "") or ""
        full_text = record.get("full_text", "") or ""
        contents = chunks_map.get(norma_id, [])

        all_text = ementa + " " + full_text + " " + " ".join([t for t in contents if t])

        refs = extract_norma_references(all_text)

        stats["altera_refs_found"] += len(refs["altera"])
        stats["revoga_refs_found"] += len(refs["revoga"])
        stats["superseeds_refs_found"] += len(refs["superseeds"])

        for tipo, numero_raw in refs["altera"]:
            altera_pairs.append((norma_id, (tipo, numero_raw)))
        for tipo, numero_raw in refs["revoga"]:
            revoga_pairs.append((norma_id, (tipo, numero_raw)))
        for tipo, numero_raw in refs["superseeds"]:
            superseeds_pairs.append((norma_id, (tipo, numero_raw)))

    return altera_pairs, revoga_pairs, superseeds_pairs


def _create_batch_rels(session, stats, reverse_lookup, existing_ids):
    """Cria relacionamentos em sub-batches para um tipo."""

    def _do_create(pairs, rel_type, weight, stats_key):
        max_per_rel = 100
        for i in range(0, len(pairs), max_per_rel):
            stats[stats_key] += _batch_create_relationships(
                session,
                rel_type,
                pairs[i : i + max_per_rel],
                weight,
                reverse_lookup,
                existing_ids,
                stats,
                stats_key,
            )

    return _do_create


def _build_existing_ids(session) -> set:
    """Constroi set com todos os id_norma existentes no grafo."""
    result = session.run(
        "MATCH (n:Norma) WHERE n.id_norma IS NOT NULL RETURN n.id_norma AS id"
    )
    return {row["id"] for row in result}


def create_norma_norma_relationships(driver):
    """
    Cria relacionamentos ALTERA, REVOGA e SUPERSEEDS entre normas.

    - Constroi reverse lookup (tipo, numero, ano) -> id_norma a partir
      do primeiro chunk de cada norma Legislacao.
    - Resolve cada citacao extraida pelo regex via lookup, evitando
      criar nos Norma fantasma no banco.
    - Fallback canonical so eh aceito se o id_norma alvo existir.
    """
    print("\n🔗 Criando relacionamentos Norma-Norma (ALTERA, REVOGA, SUPERSEEDS)...")

    stats = {
        "altera": 0,
        "revoga": 0,
        "superseeds": 0,
        "altera_refs_found": 0,
        "revoga_refs_found": 0,
        "superseeds_refs_found": 0,
        "altera_resolved_via_lookup": 0,
        "altera_fallback_canonical": 0,
        "altera_unresolved_skipped": 0,
        "revoga_resolved_via_lookup": 0,
        "revoga_fallback_canonical": 0,
        "revoga_unresolved_skipped": 0,
        "superseeds_resolved_via_lookup": 0,
        "superseeds_fallback_canonical": 0,
        "superseeds_unresolved_skipped": 0,
    }

    with driver.session() as session:
        total_normas = _count_normas(session)
        reverse_lookup = _build_reverse_lookup(session)
        existing_ids = _build_existing_ids(session)
        logger.info(
            "Reverse lookup pronto: %d entradas para %d normas (%d ids existentes)",
            len(reverse_lookup), total_normas, len(existing_ids),
        )

    batch_size = 10
    offset = 0

    pbar = ProgressBar(
        total=total_normas,
        description="Criando rels Norma-Norma",
        unit="norma",
    )

    with driver.session() as session:
        create_rels = _create_batch_rels(session, stats, reverse_lookup, existing_ids)

        while True:
            records = _fetch_norma_texts(session, offset, batch_size)
            if not records:
                break

            batch_ids = [r["norma_id"] for r in records]
            chunks_map = _fetch_chunk_contents(session, batch_ids)

            altera_pairs, revoga_pairs, superseeds_pairs = _extract_refs_from_batch(
                records, chunks_map, stats
            )

            create_rels(altera_pairs, "ALTERA", RELATION_WEIGHTS["ALTERA"], "altera")
            create_rels(revoga_pairs, "REVOGA", RELATION_WEIGHTS["REVOGA"], "revoga")
            create_rels(
                superseeds_pairs,
                "SUPERSEEDS",
                RELATION_WEIGHTS["SUPERSEEDS"],
                "superseeds",
            )

            offset += batch_size
            pbar.update(
                len(records),
                status=f"ALTERA:{stats['altera']} "
                f"REVOGA:{stats['revoga']} "
                f"SUP:{stats['superseeds']}",
            )

    pbar.close()

    print("\n  📊 Estatisticas de referencias encontradas:")
    print(f"     - ALTERA: {stats['altera_refs_found']} referencias")
    print(f"     - REVOGA: {stats['revoga_refs_found']} referencias")
    print(f"     - SUPERSEEDS: {stats['superseeds_refs_found']} referencias")
    print(f"\n  📈 Resolucao (ALTERA):")
    print(f"     - Lookup: {stats['altera_resolved_via_lookup']} | "
          f"Canonico: {stats['altera_fallback_canonical']} | "
          f"Pulado: {stats['altera_unresolved_skipped']}")
    print(f"  📈 Resolucao (REVOGA):")
    print(f"     - Lookup: {stats['revoga_resolved_via_lookup']} | "
          f"Canonico: {stats['revoga_fallback_canonical']} | "
          f"Pulado: {stats['revoga_unresolved_skipped']}")
    print(f"  📈 Resolucao (SUPERSEEDS):")
    print(f"     - Lookup: {stats['superseeds_resolved_via_lookup']} | "
          f"Canonico: {stats['superseeds_fallback_canonical']} | "
          f"Pulado: {stats['superseeds_unresolved_skipped']}")
    print("\n  ✅ Relacionamentos criados:")
    print(f"     - ALTERA: {stats['altera']}")
    print(f"     - REVOGA: {stats['revoga']}")
    print(f"     - SUPERSEEDS: {stats['superseeds']}")

    return stats
