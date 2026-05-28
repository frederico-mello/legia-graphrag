#!/usr/bin/env python3
"""
Migração de dados OpenSearch leg20 para Neo4j.
Adaptado para funcionar com chunks pré-processados do índice leg20.

O índice leg20 contém:
- text: texto do chunk
- vector: embedding do texto
- metadata: {split, data, idDocumento, update, idConteudo}
"""

from __future__ import annotations

import argparse
import logging
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dotenv import load_dotenv
from neo4j import GraphDatabase
from opensearchpy import OpenSearch

from src.constants import require_env

# Carregar variáveis de ambiente
load_dotenv()

# Configuração
OPENSEARCH_URI = os.getenv("OPENSEARCH_URI")
OPENSEARCH_USER = os.getenv("OPENSEARCH_USER")
OPENSEARCH_PASSWORD = os.getenv("OPENSEARCH_PASSWORD")
OPENSEARCH_INDEX = "leg20"
OPENSEARCH_VERIFY_CERTS = os.getenv("OPENSEARCH_VERIFY_CERTS", "true").lower() not in (
    "false",
    "0",
    "no",
)

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

EMBEDDING_DIMENSION = 1024
BATCH_SIZE = 50

# Logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@dataclass
class MigrationStats:
    """Estatísticas da migração."""

    normas_created: int = 0
    chunks_created: int = 0
    artigos_created: int = 0
    temas_created: int = 0
    orgaos_created: int = 0
    relationships_created: int = 0
    batches_processed: int = 0
    errors: int = 0


class OpenSearchClient:
    """Cliente OpenSearch para extração de dados do índice leg20."""

    def __init__(self, uri: str, user: str, password: str, index: str):
        self.client = OpenSearch(
            [uri],
            http_auth=(user, password),
            use_ssl=True,
            verify_certs=OPENSEARCH_VERIFY_CERTS,
        )
        self.index = index
        logger.info(f"Conectado ao OpenSearch: {uri}/{index}")

    def get_total_docs(self) -> int:
        """Retorna o total de documentos no índice."""
        result = self.client.count(index=self.index)
        return result["count"]

    def scroll_all(self, batch_size: int = 100, scroll_timeout: str = "2m"):
        """Itera sobre todos os documentos usando scroll API."""
        scroll_id = None
        try:
            while True:
                if scroll_id is None:
                    result = self.client.search(
                        index=self.index,
                        body={"query": {"match_all": {}}, "size": batch_size},
                        params={"scroll": scroll_timeout},
                    )
                else:
                    result = self.client.scroll(
                        scroll_id=scroll_id, params={"scroll": scroll_timeout}
                    )

                hits = result["hits"]["hits"]
                if not hits:
                    break

                for hit in hits:
                    yield hit["_source"], hit.get("_score", 0)

                scroll_id = result["_scroll_id"]

        finally:
            if scroll_id:
                try:
                    self.client.clear_scroll(scroll_id=scroll_id)
                except Exception as e:
                    logger.warning("Falha ao limpar scroll %s: %s", scroll_id, e)


class Neo4jWriter:
    """Writer para inserção de dados no Neo4j."""

    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        logger.info(f"Conectado ao Neo4j: {uri}")

    def close(self):
        self.driver.close()

    def create_indexes(self):
        """Cria índices e constraints no Neo4j."""
        unique_constraints = [
            ("norma_id_unique", "Norma", "id_norma"),
            ("tema_nome_unique", "Tema", "nome"),
            ("orgao_nome_unique", "Orgao", "nome"),
            ("chunk_id_unique", "Chunk", "id"),
            ("conceito_nome_unique", "Conceito", "nome"),
        ]

        btree_indexes = [
            ("norma_tipo", "Norma", "tipo"),
            ("norma_data", "Norma", "data"),
            ("norma_orgao", "Norma", "orgao"),
            ("artigo_numero", "Artigo", "numero"),
            ("artigo_norma_id", "Artigo", "norma_id"),
            ("tema_categoria", "Tema", "categoria"),
            ("orgao_sigla", "Orgao", "sigla"),
            ("chunk_norma_id", "Chunk", "norma_id"),
        ]

        with self.driver.session() as session:
            self._drop_old_constraint(session)
            self._create_unique_constraints(session, unique_constraints)
            self._create_composite_constraint(session)
            self._create_btree_indexes(session, btree_indexes)
            self._create_vector_index(session)

    # ------------------------------------------------------------------
    # Index creation helpers
    # ------------------------------------------------------------------

    def _drop_old_constraint(self, session) -> None:
        """Remove constraint antiga de Artigo (apenas numero)."""
        try:
            session.run("DROP CONSTRAINT artigo_numero_unique IF EXISTS")
            logger.info("  🔄 Constraint antigo artigo_numero_unique removido")
        except Exception:
            logger.warning("Constraint não existia, ignorando")

    def _create_unique_constraints(self, session, constraints: list) -> None:
        """Cria constraints de unicidade simples."""
        for idx_name, label, prop in constraints:
            try:
                query = (
                    f"CREATE CONSTRAINT {idx_name} IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE"
                )
                session.run(query)  # type: ignore[arg-type]
                logger.info(f"  ✅ Constraint criado: {idx_name}")
            except Exception as e:
                if "AlreadyExists" in str(e) or "already exists" in str(e).lower():
                    logger.info(f"  [INFO]  Constraint já existe: {idx_name}")
                else:
                    logger.exception(f"  ❌ Erro ao criar {idx_name}")

    def _create_composite_constraint(self, session) -> None:
        """Cria constraint composto: Artigo único por (numero, norma_id)."""
        try:
            session.run("""
                CREATE CONSTRAINT artigo_numero_norma_unique IF NOT EXISTS
                FOR (n:Artigo) REQUIRE (n.numero, n.norma_id) IS UNIQUE
            """)
            logger.info("  ✅ Constraint composto criado: artigo_numero_norma_unique")
        except Exception as e:
            error_str = str(e).lower()
            if "alreadyexists" in error_str or "already exists" in error_str:
                logger.info(
                    "  [INFO]  Constraint composto já existe: "
                    "artigo_numero_norma_unique"
                )
            else:
                logger.exception(
                    "  ❌ Erro ao criar constraint composto artigo_numero_norma_unique"
                )

    def _create_btree_indexes(self, session, indexes: list) -> None:
        """Cria índices B-tree."""
        for idx_name, label, prop in indexes:
            try:
                query = (
                    f"CREATE INDEX {idx_name} IF NOT EXISTS "
                    f"FOR (n:{label}) ON (n.{prop})"
                )
                session.run(query)  # type: ignore[arg-type]
                logger.info(f"  ✅ Índice criado: {idx_name}")
            except Exception as e:
                if "AlreadyExists" in str(e) or "already exists" in str(e).lower():
                    logger.info(f"  [INFO]  Índice já existe: {idx_name}")
                else:
                    logger.exception(f"  ❌ Erro ao criar {idx_name}")

    def _create_vector_index(self, session) -> None:
        """Cria índice vetorial para chunks."""
        try:
            session.run("""
                CREATE VECTOR INDEX chunk_embedding_index IF NOT EXISTS
                FOR (n:Chunk) ON (n.embedding)
                OPTIONS {indexConfig: {
                    `vector.dimensions`: 1024,
                    `vector.similarity_function`: "cosine"
                }}
            """)
            logger.info("  ✅ Índice vetorial criado: chunk_embedding_index")
        except Exception as e:
            if "already exists" in str(e).lower():
                logger.info("  [INFO]  Índice vetorial já existe")
            else:
                logger.exception("  ❌ Erro ao criar índice vetorial")

    def create_norma(
        self,
        norma_id: str,
        metadata: dict[str, Any],
        stats: MigrationStats,
    ) -> None:
        """Cria um nó Norma e seus chunks associados."""
        with self.driver.session() as session:
            try:
                id_documento = metadata.get("idDocumento", norma_id)
                data_timestamp = metadata.get("data")

                # Converter timestamp para data legível se possível
                data_str = None
                if data_timestamp:
                    try:
                        data_int = int(data_timestamp)
                        data_dt = datetime.fromtimestamp(data_int / 1000)
                        data_str = data_dt.isoformat()
                    except (ValueError, TypeError, OSError):
                        data_str = str(data_timestamp)

                session.run(
                    """
                    MERGE (n:Norma {id_norma: $id_norma})
                    SET n.tipo = 'Norma',
                        n.data = $data,
                        n.orgao = 'UNESP',
                        n.id_documento = $id_documento,
                        n.created_at = datetime()
                """,
                    {
                        "id_norma": norma_id,
                        "data": data_str,
                        "id_documento": id_documento,
                    },
                )
                stats.normas_created += 1

            except Exception:
                logger.exception(f"Erro ao criar norma {norma_id}")
                stats.errors += 1

    def create_chunk(
        self,
        norma_id: str,
        chunk_data: dict[str, Any],
        stats: MigrationStats,
    ) -> None:
        """Cria um nó Chunk associado a uma Norma."""
        with self.driver.session() as session:
            try:
                text = chunk_data.get("text", "")
                vector = chunk_data.get("vector")
                metadata = chunk_data.get("metadata", {})
                split = metadata.get("split", 0)
                id_conteudo = metadata.get("idConteudo", "")

                # Usar id_conteudo para tornar o chunk_id único
                chunk_id = (
                    f"{id_conteudo}"
                    if id_conteudo
                    else f"{norma_id}-chunk-{int(split):04d}"
                )

                session.run(
                    """
                    MATCH (n:Norma {id_norma: $norma_id})
                    CREATE (c:Chunk {
                        id: $chunk_id,
                        content: $content,
                        embedding: $embedding,
                        split: $split,
                        norma_id: $norma_id,
                        id_conteudo: $id_conteudo
                    })
                    CREATE (c)-[:BELONGS_TO]->(n)
                """,
                    {
                        "norma_id": norma_id,
                        "chunk_id": chunk_id,
                        "content": text,
                        "embedding": vector,
                        "split": int(split) if split else 0,
                        "id_conteudo": id_conteudo,
                    },
                )
                stats.chunks_created += 1

            except Exception:
                logger.exception("Erro ao criar chunk")
                stats.errors += 1

    def create_orgao(self, orgao_nome: str, stats: MigrationStats):
        """Cria um nó Órgão."""
        with self.driver.session() as session:
            try:
                sigla = "".join(
                    [w[0] for w in orgao_nome.split() if w and w[0].isupper()]
                )

                session.run(
                    """
                    MERGE (o:Orgao {nome: $nome})
                    SET o.sigla = $sigla,
                        o.tipo = 'instituicao'
                """,
                    {"nome": orgao_nome, "sigla": sigla},
                )
                stats.orgaos_created += 1

            except Exception:
                logger.exception("Erro ao criar orgão")
                stats.errors += 1

    def create_norma_orgao_relationship(
        self, norma_id: str, orgao_nome: str, stats: MigrationStats
    ):
        """Cria relacionamento APLICA_A entre Norma e Órgão."""
        with self.driver.session() as session:
            try:
                session.run(
                    """
                    MATCH (n:Norma {id_norma: $norma_id})
                    MATCH (o:Orgao {nome: $orgao_nome})
                    MERGE (n)-[:APLICA_A]->(o)
                """,
                    {"norma_id": norma_id, "orgao_nome": orgao_nome},
                )
                stats.relationships_created += 1

            except Exception:
                logger.exception("Erro ao criar relacionamento")
                stats.errors += 1

    def create_next_chunk_relationships(self, norma_id: str, stats: MigrationStats):
        """Cria relacionamentos NEXT_CHUNK entre chunks consecutivos de uma norma."""
        with self.driver.session() as session:
            try:
                result = session.run(
                    """
                    MATCH (c:Chunk {norma_id: $norma_id})
                    WITH c ORDER BY c.split
                    WITH collect(c) AS chunks
                    UNWIND range(0, size(chunks)-2) AS i
                    WITH chunks[i] AS a, chunks[i+1] AS b
                    CREATE (a)-[:NEXT_CHUNK]->(b)
                    RETURN size(chunks) - 1 AS relationships_created
                """,
                    {"norma_id": norma_id},
                )
                record = result.single()
                if record:
                    stats.relationships_created += record["relationships_created"]
            except Exception:
                logger.exception("Erro ao criar NEXT_CHUNK")
                stats.errors += 1


class MigrationPipeline:
    """Pipeline principal de migração."""

    def __init__(
        self,
        os_uri: str,
        os_user: str,
        os_password: str,
        os_index: str,
        neo4j_uri: str,
        neo4j_user: str,
        neo4j_password: str,
        batch_size: int = BATCH_SIZE,
    ):
        self.os_client = OpenSearchClient(os_uri, os_user, os_password, os_index)
        self.neo4j_writer = Neo4jWriter(neo4j_uri, neo4j_user, neo4j_password)
        self.batch_size = batch_size
        self.stats = MigrationStats()

    def run(self, create_indexes: bool = True):
        """Executa a migração completa."""
        if create_indexes:
            logger.info("Criando índices no Neo4j...")
            self.neo4j_writer.create_indexes()

        logger.info("=" * 60)
        logger.info("INICIANDO MIGRAÇÃO: OpenSearch → Neo4j")
        logger.info("=" * 60)

        # Agrupar chunks por idDocumento
        docs_by_norma = {}

        total_docs = self.os_client.get_total_docs()
        logger.info(f"Total de documentos no OpenSearch: {total_docs}")
        for i, (doc, _) in enumerate(
            self.os_client.scroll_all(batch_size=self.batch_size)
        ):
            metadata = doc.get("metadata", {})
            id_documento = metadata.get("idDocumento", "")

            if not id_documento:
                # Gerar ID se não houver
                id_documento = f"norma-{i}"

            if id_documento not in docs_by_norma:
                docs_by_norma[id_documento] = []

            docs_by_norma[id_documento].append(doc)

            if (i + 1) % 5000 == 0:
                logger.info(f"Processados {i + 1}/{total_docs} chunks...")
        logger.info(f"Agrupados {len(docs_by_norma)} normas únicas")

        # Criar normas e chunks
        logger.info("Criando nós e relacionamentos...")

        for norma_id, chunks in docs_by_norma.items():
            # Criar nó Norma
            first_chunk = chunks[0]
            first_metadata = first_chunk.get("metadata", {})

            self.neo4j_writer.create_norma(norma_id, first_metadata, self.stats)

            # Criar chunks
            for chunk in chunks:
                self.neo4j_writer.create_chunk(norma_id, chunk, self.stats)

            # Criar NEXT_CHUNK
            if len(chunks) > 1:
                self.neo4j_writer.create_next_chunk_relationships(norma_id, self.stats)

            # Criar Orgão UNESP
            self.neo4j_writer.create_orgao("UNESP", self.stats)

            # Relacionar norma ao orgão
            self.neo4j_writer.create_norma_orgao_relationship(
                norma_id, "UNESP", self.stats
            )

            if self.stats.normas_created % 100 == 0:
                logger.info(
                    f"Normas criadas: {self.stats.normas_created}, "
                    f"Chunks: {self.stats.chunks_created}"
                )

        self._print_summary()
        return self.stats

    def _print_summary(self) -> None:
        """Imprime o resumo da migração."""
        logger.info("=" * 60)
        logger.info("RESUMO DA MIGRAÇÃO")
        logger.info("=" * 60)
        logger.info(f"  Normas criadas: {self.stats.normas_created}")
        logger.info(f"  Chunks criados: {self.stats.chunks_created}")
        logger.info(f"  Artigos criados: {self.stats.artigos_created}")
        logger.info(f"  Temas criados: {self.stats.temas_created}")
        logger.info(f"  Orgãos criados: {self.stats.orgaos_created}")
        logger.info(f"  Relacionamentos criados: {self.stats.relationships_created}")
        logger.info(f"  Erros: {self.stats.errors}")
        logger.info("=" * 60)
        logger.info("Migração concluída!")


def main():
    parser = argparse.ArgumentParser(
        description="Migração de dados OpenSearch leg20 para Neo4j"
    )
    parser.add_argument(
        "--create-indexes-only",
        action="store_true",
        help="Apenas criar índices, não migrar dados",
    )

    args = parser.parse_args()

    # Validar variáveis de ambiente obrigatórias
    missing_vars = []
    if not OPENSEARCH_URI:
        missing_vars.append("OPENSEARCH_URI")
    if not OPENSEARCH_USER:
        missing_vars.append("OPENSEARCH_USER")
    if not OPENSEARCH_PASSWORD:
        missing_vars.append("OPENSEARCH_PASSWORD")
    if missing_vars:
        logger.error(
            "Variáveis de ambiente obrigatórias não definidas: %s",
            ", ".join(missing_vars),
        )
        raise SystemExit(1)

    # Type narrowing para Pylance: após validação, as vars são garantidamente str
    assert OPENSEARCH_URI is not None
    assert OPENSEARCH_USER is not None
    assert OPENSEARCH_PASSWORD is not None

    pipeline = MigrationPipeline(
        os_uri=OPENSEARCH_URI,
        os_user=OPENSEARCH_USER,
        os_password=OPENSEARCH_PASSWORD,
        os_index=OPENSEARCH_INDEX,
        neo4j_uri=NEO4J_URI,
        neo4j_user=NEO4J_USER,
        neo4j_password=NEO4J_PASSWORD,
    )

    if args.create_indexes_only:
        logger.info("Modo: Criar apenas índices")
        pipeline.neo4j_writer.create_indexes()
    else:
        pipeline.run(create_indexes=True)

    pipeline.neo4j_writer.close()


if __name__ == "__main__":
    main()
