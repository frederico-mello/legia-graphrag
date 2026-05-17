"""
Relacionamentos DISCUTE_SOBRE (Artigo -> Tema).

Um Artigo "discute sobre" um Tema quando o texto do chunk relacionado
ao artigo menciona o nome do tema.
"""

import logging

from src.constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

WEIGHT_DISCUTE_SOBRE = RELATION_WEIGHTS.get("DISCUTE_SOBRE", 0.7)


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
    BATCH_SIZE = 100  # Processa 100 artigos por batch

    # ---------------------------------------------------------------
    # 1. Obtem metadados (temas, total de artigos) — sessao rapida
    # ---------------------------------------------------------------
    with driver.session() as session:
        # Verifica relacionamentos existentes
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
            existing_count = 0

        # Busca todos os temas (poucos, cabe em memoria)
        temas_result = session.run("MATCH (t:Tema) RETURN t.nome AS nome")
        temas = [r["nome"] for r in temas_result]
        print(f"  🔍 Encontrados {len(temas)} temas")

        # Busca todos os artigos
        result = session.run("MATCH (a:Artigo) RETURN a.numero AS artigo_numero")
        artigos = [r["artigo_numero"] for r in result]
        print(f"  🔍 Processando {len(artigos)} artigos...")

    # ---------------------------------------------------------------
    # 2. Processa em batches — NOVA sessao por batch evita timeout
    # ---------------------------------------------------------------
    for batch_start in range(0, len(artigos), BATCH_SIZE):
        batch_artigos = artigos[batch_start : batch_start + BATCH_SIZE]

        with driver.session() as session:
            for artigo_numero in batch_artigos:
                # Busca ate 500 chunks do artigo (evita explosao de memoria
                # com artigos que tem milhoes de chunks)
                chunks_query = """
                MATCH (c:Chunk)-[:HAS_ARTIGO]->(a:Artigo)
                WHERE a.numero = $artigo_numero
                RETURN c.content AS content
                LIMIT 500
                """
                try:
                    chunks_result = session.run(
                        chunks_query, artigo_numero=artigo_numero
                    )

                    # Detecta temas por chunk, parando no primeiro match
                    # (evita concatenar todos os chunks em uma string gigante)
                    temas_pendentes = set(temas)
                    for r in chunks_result:
                        content = r["content"]
                        if not content or not temas_pendentes:
                            continue
                        content_lower = content.lower()
                        encontrados = []
                        for tema in list(temas_pendentes):
                            if tema.lower() in content_lower:
                                encontrados.append(tema)
                        for tema in encontrados:
                            temas_pendentes.discard(tema)
                            session.run(
                                """
                                MATCH (a:Artigo {numero: $artigo})
                                MATCH (t:Tema {nome: $tema})
                                MERGE (a)-[r:DISCUTE_SOBRE]->(t)
                                SET r.weight = $weight
                                """,
                                artigo=artigo_numero,
                                tema=tema,
                                weight=WEIGHT_DISCUTE_SOBRE,
                            )
                            total_created += 1
                except Exception as e:
                    logger.debug("Erro ao processar artigo %s: %s", artigo_numero, e)

        print(
            f"  ⏳ Processados {min(batch_start + BATCH_SIZE, len(artigos))}/{len(artigos)} artigos, "
            f"{total_created} relacionamentos\033[K",
            end="\r",
            flush=True,
        )

    print(f"  ✅ {total_created} relacionamentos DISCUTE_SOBRE criados")
    return total_created
