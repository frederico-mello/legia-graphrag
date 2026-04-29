"""
Relacionamentos SIMILAR_TO (Chunk -> Chunk) via similaridade de embeddings.

Usa um embedder para calcular similaridade de cosseno entre
os textos dos chunks. Apenas relacionamentos com similaridade >= threshold
sao criados.
"""

import logging
from typing import Dict, List

from constants import RELATION_WEIGHTS

logger = logging.getLogger(__name__)

WEIGHT_SIMILAR_TO = RELATION_WEIGHTS.get("SIMILAR_TO", 0.6)

# Configuracoes padrao para SIMILAR_TO
DEFAULT_SIMILARITY_THRESHOLD = 0.8
DEFAULT_MAX_SIMILAR_PAIRS = 10000
DEFAULT_EMBEDDING_BATCH_SIZE = 100


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """
    Calcula similaridade de cosseno entre dois vetores.

    Args:
        a: Vetor embedding
        b: Vetor embedding

    Returns:
        Similaridade de cosseno (0.0 a 1.0)
    """
    if not a or not b or len(a) != len(b):
        return 0.0

    dot_product = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot_product / (norm_a * norm_b)


def create_similar_to_relationships(
    driver,
    embedder=None,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    max_pairs: int = DEFAULT_MAX_SIMILAR_PAIRS,
    batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE,
) -> int:
    """
    Cria relacionamentos SIMILAR_TO entre chunks similares via embedding.

    Usa o embedder fornecido para calcular similaridade de cosseno entre
    os textos dos chunks. Apenas relacionamentos com similaridade >= threshold
    sao criados.

    Args:
        driver: Driver do Neo4j
        embedder: Instancia de embedder (OpenRouter ou SentenceTransformer)
        threshold: Limiar minimo de similaridade (0.0 a 1.0)
        max_pairs: Numero maximo de pares SIMILAR_TO a criar
        batch_size: Tamanho do batch para geracao de embeddings

    Returns:
        Numero de relacionamentos criados
    """
    print(f"\n🔄 Criando relacionamentos SIMILAR_TO (Chunk → Chunk)...")
    print(f"  📊 Threshold de similaridade: {threshold}")

    total_created = 0

    # Se nao ha embedder, tenta usar sentence_transformers
    if embedder is None:
        try:
            from sentence_transformers_embedder import (  # type: ignore[import]
                SentenceTransformerEmbedder,
            )

            sentence_transformers_available = True
        except ImportError:
            sentence_transformers_available = False

        if not sentence_transformers_available:
            print("  ⚠️ sentence-transformers nao disponivel")
            print("  ⚠️ Para criar SIMILAR_TO, instale: pip install sentence-transformers")
            print("  ⚠️ Ou passe um embedder customizado")
            return 0

        try:
            print("  🧠 Carregando modelo sentence-transformers...")
            embedder = SentenceTransformerEmbedder("paraphrase-multilingual-MiniLM-L12-v2")
            print("  ✅ Modelo sentence-transformers carregado")
        except Exception as e:
            logger.error("Erro ao carregar modelo sentence-transformers: %s", e)
            return 0

    with driver.session() as session:
        # Verifica relacionamentos existentes
        try:
            result = session.run("MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS count")
            existing = list(result)
            existing_count = existing[0]["count"] if existing else 0
            print(f"  ℹ️  Relacionamentos SIMILAR_TO existentes: {existing_count}")
        except Exception:
            existing_count = 0

        # Busca todos os chunks com seus textos
        print("  📥 Buscando chunks...")
        chunks_query = """
        MATCH (c:Chunk)
        WHERE c.text IS NOT NULL AND c.text <> ''
        RETURN c.id AS chunk_id, c.text AS text
        """
        result = session.run(chunks_query)
        chunks = [(r["chunk_id"], r["text"]) for r in result]
        total_chunks = len(chunks)
        print(f"  🔍 Encontrados {total_chunks} chunks")

        if total_chunks < 2:
            print("  ⚠️ Necessario pelo menos 2 chunks para criar relacionamentos SIMILAR_TO")
            return 0

        # Processa em batches para nao sobrecarregar memoria
        processed = 0

        # Armazena embeddings dos chunks processados para comparacao
        all_embeddings: Dict[int, List[float]] = {}

        # Flag para controlar saida do loop externo
        exceeded_limit = False

        while processed < total_chunks and not exceeded_limit:
            batch_end = min(processed + batch_size, total_chunks)
            batch = chunks[processed:batch_end]

            # Gera embeddings para o batch atual
            texts = [chunk[1] for chunk in batch]
            try:
                embeddings = embedder.embed(texts)
            except Exception as e:
                logger.error("Erro ao gerar embeddings: %s", e)
                break

            # Calcula similaridades dentro do batch atual
            for i in range(len(batch)):
                chunk_id_i = batch[i][0]
                embedding_i = embeddings[i]

                # Compara com chunks anteriores (ja processados)
                for j_idx, embedding_j in all_embeddings.items():
                    chunk_id_j = chunks[j_idx][0]

                    try:
                        sim = cosine_similarity(embedding_i, embedding_j)

                        if sim >= threshold:
                            session.run(
                                """
                                MATCH (c1:Chunk {id: $id1})
                                MATCH (c2:Chunk {id: $id2})
                                MERGE (c1)-[r:SIMILAR_TO]->(c2)
                                SET r.weight = $weight
                                SET r.similarity = $sim
                                """,
                                id1=chunk_id_i,
                                id2=chunk_id_j,
                                weight=WEIGHT_SIMILAR_TO,
                                sim=sim,
                            )
                            total_created += 1
                    except Exception as e:
                        logger.debug("Erro ao criar SIMILAR_TO: %s", e)

                    # Verifica limite apos cada criacao
                    if total_created >= max_pairs:
                        exceeded_limit = True
                        break

                if exceeded_limit:
                    break

                # Compara com outros chunks no mesmo batch (apos i)
                for j in range(i + 1, len(batch)):
                    chunk_id_j = batch[j][0]
                    embedding_j = embeddings[j]

                    try:
                        sim = cosine_similarity(embedding_i, embedding_j)

                        if sim >= threshold:
                            session.run(
                                """
                                MATCH (c1:Chunk {id: $id1})
                                MATCH (c2:Chunk {id: $id2})
                                MERGE (c1)-[r:SIMILAR_TO]->(c2)
                                SET r.weight = $weight
                                SET r.similarity = $sim
                                """,
                                id1=chunk_id_i,
                                id2=chunk_id_j,
                                weight=WEIGHT_SIMILAR_TO,
                                sim=sim,
                            )
                            total_created += 1
                    except Exception as e:
                        logger.debug("Erro ao criar SIMILAR_TO: %s", e)

                    # Verifica limite apos cada criacao
                    if total_created >= max_pairs:
                        exceeded_limit = True
                        break

                if exceeded_limit:
                    break

            # So armazena embeddings se nao atingiu o limite
            if not exceeded_limit:
                # Armazena embeddings do batch atual para futuras comparacoes
                for i, (chunk_id, _) in enumerate(batch):
                    all_embeddings[processed + i] = embeddings[i]

                processed += batch_size

                if processed % 500 == 0 or processed >= total_chunks:
                    print(
                        f"  ⏳ Processados {processed}/{total_chunks} chunks, "
                        f"{total_created} relacionamentos"
                    )
            else:
                print(f"  ⚠️ Limite de {max_pairs} relacionamentos atingido")

        if exceeded_limit:
            print(f"  ⚠️ Limite de {max_pairs} relacionamentos atingido")

    print(f"  ✅ {total_created} relacionamentos SIMILAR_TO criados")
    return total_created
