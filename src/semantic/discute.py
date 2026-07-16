"""
Relacionamentos DISCUTE_SOBRE (Artigo -> Tema).

Um Artigo "discute sobre" um Tema quando o texto do chunk relacionado
ao artigo menciona o nome do tema.
"""

import logging

from src.constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

WEIGHT_DISCUTE_SOBRE = RELATION_WEIGHTS.get("DISCUTE_SOBRE", 0.7)


def _load_discute_metadata(driver):
    """Carrega metadados iniciais: temas e artigos do banco.

    Args:
        driver: Driver do Neo4j.

    Returns:
        (temas, artigos) ou ([], []) se nao houver temas.
    """
    with driver.session() as session:
        try:
            result = session.run(
                "MATCH ()-[r:DISCUTE_SOBRE]->() RETURN count(r) AS count"
            )
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
            print(
                f"  [INFO]  Relacionamentos DISCUTE_SOBRE existentes: {existing_count}"
            )
        except Exception:
            pass

        temas_result = session.run("MATCH (t:Tema) RETURN t.nome AS nome")
        temas = [r["nome"] for r in temas_result]
        print(f"  🔍 Encontrados {len(temas)} temas")

        if not temas:
            return [], []

        result = session.run(
            "MATCH (a:Artigo) RETURN a.numero AS artigo_numero, a.id_norma AS id_norma"
        )
        artigos = [(r["artigo_numero"], r["id_norma"]) for r in result]
        print(f"  🔍 Processando {len(artigos)} artigos...")

    return temas, artigos


def _detect_and_insert_temas_for_artigo(session, artigo_numero, id_norma, temas):
    """Varre chunks de um artigo e insere relacionamentos DISCUTE_SOBRE.

    Para no primeiro match de cada tema (evita duplicatas).
    Limita a 500 chunks por artigo para evitar explosao de memoria.

    Args:
        session: Sessao Neo4j.
        artigo_numero: Numero do artigo.
        id_norma: id_norma do Artigo (identidade composta).
        temas: Lista de nomes de temas a buscar.

    Returns:
        Numero de relacionamentos criados para este artigo.
    """
    created = 0
    try:
        chunks_result = session.run(
            """
            MATCH (c:Chunk)-[:HAS_ARTIGO]->(a:Artigo)
            WHERE a.numero = $artigo_numero AND a.id_norma = $id_norma
            RETURN c.content AS content
            LIMIT 500
            """,
            artigo_numero=artigo_numero,
            id_norma=id_norma,
        )

        temas_pendentes = set(temas)
        for r in chunks_result:
            content = r["content"]
            if not content or not temas_pendentes:
                continue
            content_lower = content.lower()
            encontrados = [t for t in temas_pendentes if t.lower() in content_lower]
            for tema in encontrados:
                temas_pendentes.discard(tema)
                try:
                    session.run(
                        """
                        MATCH (a:Artigo {id_norma: $id_norma, numero: $artigo})
                        MATCH (t:Tema {nome: $tema})
                        MERGE (a)-[r:DISCUTE_SOBRE]->(t)
                        SET r.weight = $weight
                        """,
                        id_norma=id_norma,
                        artigo=artigo_numero,
                        tema=tema,
                        weight=WEIGHT_DISCUTE_SOBRE,
                    )
                    created += 1
                except Exception as e2:
                    logger.debug(
                        "Erro ao inserir DISCUTE_SOBRE artigo %s, tema %s: %s",
                        artigo_numero,
                        e2,
                    )
    except Exception as e:
        logger.debug("Erro ao processar artigo %s: %s", artigo_numero, e)

    return created


def create_discute_sobre_relationships(driver) -> int:
    """
    Cria relacionamentos DISCUTE_SOBRE entre Artigo e Tema.

    Processa artigos em batches de BATCH_SIZE com nova sessao a cada batch
    para evitar timeout de conexao. Cada artigo busca ate 500 chunks (evitando
    explosao de memoria em artigos com milhoes de chunks), detecta temas
    mencionados e insere cada relacionamento individualmente via MERGE.

    Args:
        driver: Driver do Neo4j.

    Returns:
        Numero de operacoes MERGE executadas (inclui relacionamentos ja existentes).
    """
    print("\n🔗 Criando relacionamentos DISCUTE_SOBRE (Artigo → Tema)...")

    total_created = 0
    BATCH_SIZE = 100

    temas, artigos = _load_discute_metadata(driver)

    if not temas:
        print("  ⚠️ Nenhum tema encontrado. Execute create_temas.py primeiro.")
        return 0

    for batch_start in range(0, len(artigos), BATCH_SIZE):
        batch_artigos = artigos[batch_start : batch_start + BATCH_SIZE]

        with driver.session() as session:
            for artigo_numero, id_norma in batch_artigos:
                total_created += _detect_and_insert_temas_for_artigo(
                    session, artigo_numero, id_norma, temas
                )

        print(
            f"  ⏳ Processados {min(batch_start + BATCH_SIZE, len(artigos))}/{len(artigos)} artigos, "
            f"{total_created} relacionamentos\033[K",
            end="\r",
            flush=True,
        )

    print(f"  ✅ {total_created} relacionamentos DISCUTE_SOBRE criados")
    return total_created
