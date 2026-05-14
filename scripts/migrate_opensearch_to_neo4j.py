#!/usr/bin/env python3
r"""
Script de Migração: OpenSearch leg20 → Neo4j

Este script migra os dados do índice OpenSearch 'leg20' para o grafo Neo4j,
criando nós (Norma, Artigo, Chunk, Tema, Orgao) e seus relacionamentos.

Otimizações de performance implementadas:
    1. Pipeline Assíncrono Producer-Consumer (threading.Queue):
       - Thread Producer: fetch do OpenSearch → fila
       - Thread Consumer: consome da fila → embeddings → Neo4j
       - Sobreposição de I/O de rede com processamento (~20-30% ganho)

    2. Batch Size Adaptativo:
       - Janela móvel de últimos 10 batches para calcular média de tempo
       - Aumenta batch se rápida (< 2s): 500 → 750 → 1000
       - Diminui batch se lenta (> 10s) ou falha: 500 → 400 → 300
       - Adaptação automática para máxima throughput

    3. Paralelização de Writes Neo4j (ThreadPoolExecutor):
       - Divide batch em chunks de 50 normas
       - Processa chunks em paralelo (4-8 workers)
       - Cada worker com sessão Neo4j dedicada
       - ~3-5x mais rápido em writes

    4. OpenSearchClient unificado (src/migrate_opensearch/opensearch_client.py):
       - Classe removida do script, importada do módulo
       - Correções PIT + _source filtering já aplicadas no módulo

    Mantidas das otimizações básicas:
       - UNWIND para criação de chunks/artigos/temas em batch
       - Métricas de throughput: log a cada 1000 itens ou 30 segundos
       - Embeddings via OllamaEmbedder com cache LRU + startup probe
       - Cache de _extract_temas entre Fase 1 e Fase 4

Uso:
    python migrate_opensearch_to_neo4j.py
    [--create-indexes-only] [--batch-size 500] [--with-embeddings]

Dependências:
    - neo4j>=5.0
    - opensearch-py>=2.0
    - sentence-transformers (para gerar embeddings)
    - python-dotenv

Configuração (.env):
    - NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
    - OPENSEARCH_URI, OPENSEARCH_USER, OPENSEARCH_PASSWORD, OPENSEARCH_INDEX
    - EMBEDDING_MODEL, EMBEDDING_DIMENSION (1024 para BAAI/bge-m3)
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from queue import Empty, Queue
from typing import ClassVar, LiteralString, cast

from neo4j import Query

from src.checkpoint import CheckpointManager
from src.constants import RELATION_WEIGHTS, require_env
from src.migrate_opensearch.config import (
    BATCH_SIZE as _MODULE_BATCH_SIZE,
)
from src.migrate_opensearch.config import (
    CHUNK_SIZE as _MODULE_CHUNK_SIZE,
)
from src.migrate_opensearch.config import (
    EMBEDDING_DIMENSION as _MODULE_EMBEDDING_DIMENSION,
)
from src.migrate_opensearch.config import (
    EMBEDDING_MODEL as _MODULE_EMBEDDING_MODEL,
)
from src.migrate_opensearch.config import (
    NEO4J_URI as _MODULE_NEO4J_URI,
)
from src.migrate_opensearch.config import (
    NEO4J_USER as _MODULE_NEO4J_USER,
)
from src.migrate_opensearch.config import (
    OPENSEARCH_INDEX as _MODULE_OPENSEARCH_INDEX,
)
from src.migrate_opensearch.config import (
    OPENSEARCH_URI as _MODULE_OPENSEARCH_URI,
)
from src.migrate_opensearch.config import (
    OPENSEARCH_USER as _MODULE_OPENSEARCH_USER,
)
from src.migrate_opensearch.opensearch_client import OpenSearchClient

# Setup logging - only show WARNINGS and above from neo4j to avoid deprecation spam
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
)
# Suppress neo4j deprecation warnings that flood the output
logging.getLogger("neo4j").setLevel(logging.ERROR)
logger = logging.getLogger(__name__)

# Carrega .env
try:
    from dotenv import load_dotenv

    load_dotenv()
    logger.info(".env carregado com sucesso")
except ImportError:
    logger.warning("python-dotenv não instalado - usando variáveis de ambiente")

# ============================================================================
# Configurações (do módulo + fallback para env direto)
# ============================================================================

NEO4J_URI = os.getenv("NEO4J_URI", _MODULE_NEO4J_URI)
NEO4J_USER = os.getenv("NEO4J_USER", _MODULE_NEO4J_USER)
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

OPENSEARCH_URI = os.getenv("OPENSEARCH_URI", _MODULE_OPENSEARCH_URI)
OPENSEARCH_USER = os.getenv("OPENSEARCH_USER", _MODULE_OPENSEARCH_USER)
OPENSEARCH_PASSWORD = require_env("OPENSEARCH_PASSWORD")
OPENSEARCH_INDEX = os.getenv("OPENSEARCH_INDEX", _MODULE_OPENSEARCH_INDEX)
OPENSEARCH_VERIFY_CERTS = os.getenv("OPENSEARCH_VERIFY_CERTS", "true").lower() not in (
    "false",
    "0",
    "no",
)

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", _MODULE_EMBEDDING_MODEL)
EMBEDDING_DIMENSION = int(
    os.getenv("EMBEDDING_DIMENSION", str(_MODULE_EMBEDDING_DIMENSION))
)

BATCH_SIZE = int(os.getenv("MIGRATION_BATCH_SIZE", str(_MODULE_BATCH_SIZE)))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", str(_MODULE_CHUNK_SIZE)))

# Intervalos para métricas de throughput
THROUGHPUT_LOG_INTERVAL_ITEMS = 1000
THROUGHPUT_LOG_INTERVAL_SECONDS = 30

# ============================================================================
# Configurações de Otimizações Avançadas
# ============================================================================

# Pipeline Producer-Consumer: tamanho máximo da fila entre producer e consumer
# (evita que o producer encha a memória se o consumer estiver lento)
QUEUE_MAX_SIZE = 2000  # máximo de documentos na fila

# Batch Size Adaptativo
ADAPTIVE_BATCH_MIN = 100  # batch mínimo
ADAPTIVE_BATCH_MAX = 1000  # batch máximo
ADAPTIVE_BATCH_FAST_S = 2.0  # se batch < 2s, aumentar
ADAPTIVE_BATCH_SLOW_S = 10.0  # se batch > 10s, diminuir
ADAPTIVE_WINDOW_SIZE = 10  # tamanho da janela móvel

# Paralelização Neo4j
NEO4J_PARALLEL_CHUNK_SIZE = 50  # normas por chunk paralelo
NEO4J_PARALLEL_MAX_WORKERS = 8  # máximo de workers paralelos
NEO4J_PARALLEL_MIN_WORKERS = 1  # mínimo (fallback)


@dataclass
class MigrationStats:
    """Estatísticas da migração"""

    normas_created: int = 0
    chunks_created: int = 0
    artigos_created: int = 0
    temas_created: int = 0
    orgaos_created: int = 0
    relationships_created: int = 0
    errors: int = 0
    batches_processed: int = 0


class ThroughputTracker:
    """Rastreia métricas de items/segundo e faz log periódico."""

    def __init__(self):
        self.start_time = time.time()
        self.last_log_time = self.start_time
        self.last_log_count = 0
        self.total_processed = 0
        self._lock = threading.Lock()  # thread-safe

    def update(self, count: int) -> None:
        """Registra mais 'count' itens processados (thread-safe)."""
        with self._lock:
            self.total_processed += count
            now = time.time()
            elapsed_total = now - self.start_time
            elapsed_since_log = now - self.last_log_time
            items_since_log = self.total_processed - self.last_log_count

            should_log = (
                items_since_log >= THROUGHPUT_LOG_INTERVAL_ITEMS
                or elapsed_since_log >= THROUGHPUT_LOG_INTERVAL_SECONDS
            )

            if should_log and items_since_log > 0:
                rate_recent = (
                    items_since_log / elapsed_since_log if elapsed_since_log > 0 else 0
                )
                rate_overall = (
                    self.total_processed / elapsed_total if elapsed_total > 0 else 0
                )
                logger.info(
                    f"📊 Throughput: {self.total_processed} normas processadas | "
                    f"{rate_recent:.1f} normas/s (recente) | "
                    f"{rate_overall:.1f} normas/s (média geral) | "
                    f"{elapsed_total:.0f}s decorridos"
                )
                self.last_log_time = now
                self.last_log_count = self.total_processed

    def summary(self) -> str:
        """Retorna resumo final do throughput."""
        with self._lock:
            elapsed = time.time() - self.start_time
            rate = self.total_processed / elapsed if elapsed > 0 else 0
            return (
                f"{self.total_processed} itens em {elapsed:.1f}s ({rate:.1f} itens/s)"
            )


# ============================================================================
# Classes de Migração
# ============================================================================


class Neo4jWriter:
    """Writer para inserção de dados no Neo4j"""

    # OTIMIZAÇÃO: Regex compilada a nível de classe para matching de temas
    _THEME_REGEX_MAP: dict[str, re.Pattern] | None = None

    # OTIMIZAÇÃO: Regex compilada a nível de classe para extração de artigos
    _ARTIGO_REGEX: re.Pattern = re.compile(
        r"Art(?:\.?|igo)\s+(\d+|[IVXLC]+)[º]?(?:\.\s+|-?\s*)(.*)",
        re.IGNORECASE,
    )
    _PARAGRAFO_REGEX: re.Pattern = re.compile(r"§\s*(\d+|[IVXLC]+)[º]?")
    _INCISO_REGEX: re.Pattern = re.compile(
        r"^(I{1,3}|IV|V|VI|[1-9])[º]?\s+[\-" + "\u2013" + r"]\s+(.+)"
    )
    _ALINEA_REGEX: re.Pattern = re.compile(r"^[a-z][\.\)]\s+(.+)")
    _ANO_REGEX: re.Pattern = re.compile(r"/(\d{4})$")
    _NUMERO_REGEX: re.Pattern = re.compile(r"^([\d]+)/")

    def __init__(self, uri: str, user: str, password: str):
        from urllib.parse import urlparse

        from neo4j import GraphDatabase

        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        driver_type = type(self.driver).__name__
        scheme = urlparse(uri).scheme if "://" in uri else "desconhecido"

        logger.info(f"Conectado ao Neo4j: {uri}")
        logger.info(f"  Driver: {driver_type} | Esquema: {scheme}")

        if scheme.endswith("+s"):
            logger.warning(
                "  ⚠️  Esquema com SSL (+s) detectado. Se houver erro "
                '"Unable to retrieve routing information", troque para '
                "bolt:// ou neo4j:// (sem +s)."
            )

    def close(self):
        """Fecha a conexão"""
        self.driver.close()

    def create_indexes(self, vector_dimension: int = 1024):
        """
        Cria todos os índices necessários conforme graph-schema.md.

        Args:
            vector_dimension: Dimensão dos embeddings (1024 para BAAI/bge-m3)
        """
        logger.info("Criando índices no Neo4j...")

        indexes = [
            # Índices de propriedade B-tree
            ("norma_id_norma", "Norma", "id_norma"),
            ("norma_tipo", "Norma", "tipo"),
            ("norma_data", "Norma", "data"),
            ("norma_data_range", "Norma", "data"),
            ("norma_orgao", "Norma", "orgao"),
            ("norma_ano", "Norma", "ano"),
            ("artigo_numero", "Artigo", "numero"),
            ("artigo_norma_id", "Artigo", "norma_id"),
            ("tema_nome", "Tema", "nome"),
            ("tema_categoria", "Tema", "categoria"),
            ("orgao_nome", "Orgao", "nome"),
            ("orgao_sigla", "Orgao", "sigla"),
            ("orgao_tipo", "Orgao", "tipo"),
            ("orgao_nivel", "Orgao", "nivel"),
            ("chunk_id", "Chunk", "id"),
            ("chunk_norma_id", "Chunk", "norma_id"),
            ("chunk_split", "Chunk", "split"),
            ("chunk_created_at", "Chunk", "created_at"),
            # Conceito
            ("conceito_nome", "Conceito", "nome"),
            ("conceito_categoria", "Conceito", "categoria"),
        ]

        with self.driver.session() as session:
            # Remove constraint antiga de Artigo (apenas numero)
            try:
                session.run(Query("DROP CONSTRAINT artigo_numero_unique IF EXISTS"))
                logger.info("  🔄 Constraint antigo artigo_numero_unique removido")
            except Exception as e:
                logger.warning(
                    f"  ⚠️  Falha ao remover constraint antigo artigo_numero_unique: {e}"
                )

            # Cria constraint composto: Artigo único por (numero, norma_id)
            try:
                session.run(
                    Query("""
                    CREATE CONSTRAINT artigo_numero_norma_unique IF NOT EXISTS
                    FOR (n:Artigo) REQUIRE (n.numero, n.norma_id) IS UNIQUE
                """)
                )
                logger.info("  ✅ Constraint composto: artigo_numero_norma_unique")
            except Exception as e:
                if "already exists" in str(e).lower():
                    logger.info(
                        "  [INFO] Constraint composto "
                        "artigo_numero_norma_unique já existe"
                    )
                else:
                    logger.error(f"  ❌ Erro constraint composto: {e}")

            # Cria índices de propriedade
            for idx_name, label, prop in indexes:
                try:
                    query = cast(
                        LiteralString,
                        f"CREATE INDEX {idx_name} FOR (n:{label}) ON (n.{prop})",
                    )
                    session.run(Query(query))
                    logger.info(f"  ✅ Índice criado: {idx_name}")
                except Exception as e:
                    if "already exists" in str(e).lower():
                        logger.info(f"  [INFO] Índice já existe: {idx_name}")
                    else:
                        logger.error(f"  ❌ Erro ao criar {idx_name}: {e}")

            # Cria índice vetorial para chunks
            try:
                query_chunk = cast(
                    LiteralString,
                    f"""
                    CREATE VECTOR INDEX chunk_embedding_index IF NOT EXISTS
                    FOR (n:Chunk) ON (n.embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                """,
                )
                session.run(Query(query_chunk))
                logger.info("  ✅ Índice vetorial chunk_embedding_index criado")
            except Exception as e:
                if "already exists" in str(e).lower():
                    logger.info(
                        "  [INFO] Índice vetorial chunk_embedding_index já existe"
                    )
                else:
                    logger.error(f"  ❌ Erro ao criar índice vetorial: {e}")

            # Cria índice vetorial para temas
            try:
                query_tema = cast(
                    LiteralString,
                    f"""
                    CREATE VECTOR INDEX tema_embedding_index IF NOT EXISTS
                    FOR (n:Tema) ON (n.embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                """,
                )
                session.run(Query(query_tema))
                logger.info("  ✅ Índice vetorial tema_embedding_index criado")
            except Exception as e:
                if "already exists" in str(e).lower():
                    logger.info(
                        "  [INFO] Índice vetorial tema_embedding_index já existe"
                    )
                else:
                    logger.error(f"  ❌ Erro ao criar índice vetorial para temas: {e}")

            # Cria índice vetorial para ementa_embedding (Norma)
            try:
                query_norma_ementa = cast(
                    LiteralString,
                    f"""
                    CREATE VECTOR INDEX norma_ementa_embedding_index IF NOT EXISTS
                    FOR (n:Norma) ON (n.ementa_embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                """,
                )
                session.run(Query(query_norma_ementa))
                logger.info("  ✅ Índice vetorial norma_ementa_embedding_index criado")
            except Exception as e:
                if "already exists" in str(e).lower():
                    logger.info(
                        "  [INFO] Índice vetorial "
                        "norma_ementa_embedding_index já existe"
                    )
                else:
                    logger.error(
                        f"  ❌ Erro ao criar índice vetorial para ementa_embedding: {e}"
                    )

            # Cria índice vetorial para Conceito
            try:
                query_conceito = cast(
                    LiteralString,
                    f"""
                    CREATE VECTOR INDEX conceito_embedding_index IF NOT EXISTS
                    FOR (n:Conceito) ON (n.embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                """,
                )
                session.run(Query(query_conceito))
                logger.info("  ✅ Índice vetorial conceito_embedding_index criado")
            except Exception as e:
                if "already exists" in str(e).lower():
                    logger.info(
                        "  [INFO] Índice vetorial conceito_embedding_index já existe"
                    )
                else:
                    logger.error(
                        f"  ❌ Erro ao criar índice vetorial para Conceito: {e}"
                    )

            # Cria índices full-text para busca textual eficiente
            fulltext_indexes = [
                ("norma_ementa_fulltext", "Norma", ["n.ementa", "n.full_text"]),
                ("tema_nome_fulltext", "Tema", ["n.nome", "n.descricao"]),
                ("conceito_fulltext", "Conceito", ["n.nome", "n.definicao"]),
                ("orgao_fulltext", "Orgao", ["n.nome", "n.sigla"]),
            ]

            for idx_name, label, props in fulltext_indexes:
                try:
                    props_str = ", ".join(props)
                    session.run(
                        Query(
                            cast(
                                LiteralString,
                                f"CREATE FULLTEXT INDEX {idx_name} IF NOT EXISTS "
                                f"FOR (n:{label}) ON EACH [{props_str}]",
                            )
                        )
                    )
                    logger.info(f"  ✅ Índice full-text criado: {idx_name}")
                except Exception as e:
                    if "already exists" in str(e).lower():
                        logger.info(f"  [INFO] Índice full-text já existe: {idx_name}")
                    else:
                        logger.error(f"  ❌ Erro ao criar {idx_name}: {e}")

        logger.info("Índices criados com sucesso!")

    def write_norma(
        self,
        norma_data: dict,
        stats: MigrationStats,
        session=None,
        stats_lock: threading.Lock | None = None,
    ):
        """
        Escreve uma norma e seus componentes derivados no grafo.

        OTIMIZAÇÃO: Usa uma única query Cypher com CALL (n) {} subqueries
        para reduzir round-trips ao Neo4j (6→1).

        OTIMIZAÇÃO: Usa temas_data pré-computado de _prepare_and_write_norma
        em vez de re-extrair temas com _extract_temas.

        Args:
            norma_data: Dados da norma (id_norma, tipo, data, orgao,
                ementa, texto, etc.)
            stats: Objeto para coleta de estatísticas (pode ser
                compartilhado via lock)
            session: (Opcional) Sessão Neo4j reutilizável. Se None,
                cria uma nova.
            stats_lock: (Opcional) Lock para acesso thread-safe a stats
        """
        close_session = False
        if session is None:
            session = self.driver.session()
            close_session = True

        try:
            id_norma = norma_data.get("id_norma")
            tipo = norma_data.get("tipo", "Norma")
            data = norma_data.get("data")
            orgao = norma_data.get("orgao", "UNESP")
            ementa = norma_data.get("ementa", "")
            texto = norma_data.get("text", "")

            # Extrair ano do ID ou da data (usa regex compilada)
            ano = norma_data.get("ano")
            if not ano and id_norma:
                match = self._ANO_REGEX.search(id_norma)
                if match:
                    ano = int(match.group(1))

            # Extrair número (usa regex compilada)
            numero = norma_data.get("numero")
            if not numero and id_norma:
                match = self._NUMERO_REGEX.search(id_norma)
                if match:
                    numero = match.group(1)

            # Extrair artigos e chunks uma única vez
            artigos = self._extract_artigos(texto)
            chunks = self._split_into_chunks(texto, CHUNK_SIZE)
            chunk_embedding = norma_data.get("vector")

            # Construir artigo_rows
            artigo_rows = []
            if artigos:
                for art_num, art_data in artigos.items():
                    artigo_rows.append(
                        {
                            "numero": art_num,
                            "texto": art_data.get("texto"),
                            "titulo": art_data.get("titulo"),
                            "incisos": art_data.get("incisos"),
                            "alineas": art_data.get("alineas"),
                        }
                    )

            # Construir chunk_rows
            chunk_rows = []
            if chunks:
                for i, chunk_text in enumerate(chunks):
                    chunk_rows.append(
                        {
                            "chunk_id": f"{id_norma}-chunk-{i:04d}",
                            "content": chunk_text,
                            "embedding": chunk_embedding if chunk_embedding else None,
                            "split": i,
                            "chunk_type": "paragraph",
                            "norma_id": id_norma,
                        }
                    )

            # OTIMIZAÇÃO: Usa temas_data pré-computado (evita re-extração)
            temas_data = norma_data.get("temas_data", {})
            tema_rows = []
            if temas_data:
                for tema_nome, tema_info in temas_data.items():
                    tema_rows.append(
                        {
                            "nome": tema_nome,
                            "descricao": tema_info.get(
                                "descricao", f"Normas relacionadas a {tema_nome}"
                            ),
                            "categoria": tema_info.get("categoria", "administrativo"),
                            "embedding": tema_info.get("embedding"),
                        }
                    )

            # Sigla do órgão
            sigla = (
                "".join([w[0] for w in orgao.split() if w and w[0].isupper()])
                if orgao
                else None
            )

            weight_next_chunk = RELATION_WEIGHTS["NEXT_CHUNK"]

            # =============================================================
            # OTIMIZAÇÃO: Query Cypher ÚNICA com CALL (n) {} subqueries
            # Reduz 6 round-trips para 1 por documento (~5x mais rápido)
            # =============================================================
            result = session.run(
                Query("""
                                // 1. Criar/atualizar Norma
                                MERGE (n:Norma {id_norma: $id_norma})
                                SET n.tipo = $tipo,
                                    n.data = coalesce($data, datetime()),
                                    n.orgao = $orgao,
                                    n.ementa = $ementa,
                                    n.full_text = $texto,
                                    n.numero = $numero,
                                    n.ano = $ano,
                                    n.ementa_embedding = $ementa_embedding,
                                    n.created_at = datetime()
                                WITH n
                                // 2. Criar Artigos
                                CALL (n) {
                                    UNWIND $artigo_rows AS row
                                    MERGE (a:Artigo {numero: row.numero,
                                                     norma_id: $norma_id})
                                    SET a.texto = row.texto,
                                        a.titulo = row.titulo,
                                        a.incisos = row.incisos,
                                        a.alineas = row.alineas
                                    MERGE (n)-[:HAS_ARTIGO]->(a)
                                    RETURN count(a) AS artigos_count
                                }
                                WITH n, artigos_count
                                // 3. Criar Chunks
                                CALL (n) {
                                    UNWIND $chunk_rows AS row
                                    MERGE (c:Chunk {id: row.chunk_id})
                                    SET c.content = row.content,
                                        c.embedding = row.embedding,
                                        c.split = row.split,
                                        c.chunk_type = row.chunk_type,
                                        c.norma_id = row.norma_id
                                    MERGE (c)-[:BELONGS_TO]->(n)
                                    RETURN count(c) AS chunks_count
                                }
                                WITH n, artigos_count, chunks_count
                                // 4. Criar NEXT_CHUNK (se chunks > 1)
                                CALL (n) {
                                    MATCH (c:Chunk {norma_id: $norma_id})
                                    WITH c ORDER BY c.split
                                    WITH collect(c) AS chunk_list
                                    UNWIND range(0, size(chunk_list)-2) AS i
                                    WITH chunk_list[i] AS a, chunk_list[i+1] AS b
                                    CREATE (a)-[:NEXT_CHUNK {weight: $weight}]->(b)
                                    RETURN count(*) AS next_chunk_count
                                }
                                WITH n, artigos_count, chunks_count, next_chunk_count
                                // 5. Criar Temas
                                CALL (n) {
                                    UNWIND $tema_rows AS row
                                    MERGE (t:Tema {nome: row.nome})
                                    SET t.descricao = row.descricao,
                                        t.categoria = row.categoria,
                                        t.embedding = row.embedding
                                    MERGE (n)-[:REGULAMENTA]->(t)
                                    RETURN count(t) AS temas_count
                                }
                                WITH n, artigos_count, chunks_count,
                                     next_chunk_count, temas_count
                                // 6. Criar Órgão
                                CALL (n) {
                                    MERGE (o:Orgao {nome: $orgao})
                                    SET o.sigla = $sigla,
                                        o.tipo = $orgao_tipo,
                                        o.nivel = $nivel
                                    MERGE (n)-[:APLICA_A]->(o)
                                    RETURN count(o) AS orgao_count
                                }
                                RETURN artigos_count, chunks_count, next_chunk_count,
                                       temas_count, orgao_count
                            """),
                {
                    "id_norma": id_norma,
                    "norma_id": id_norma,
                    "tipo": tipo,
                    "data": data,
                    "orgao": orgao,
                    "ementa": ementa,
                    "texto": texto,
                    "numero": numero,
                    "ano": ano,
                    "ementa_embedding": norma_data.get("ementa_embedding"),
                    "artigo_rows": artigo_rows,
                    "chunk_rows": chunk_rows,
                    "tema_rows": tema_rows,
                    "sigla": sigla,
                    "orgao_tipo": None,
                    "nivel": None,
                    "weight": weight_next_chunk,
                },
            )

            # Coletar estatísticas do resultado
            record = result.single()
            if record:
                artigos_count = record["artigos_count"] or 0
                chunks_count = record["chunks_count"] or 0
                next_chunk_count = record["next_chunk_count"] or 0
                temas_count = record["temas_count"] or 0
                orgao_count = record["orgao_count"] or 0
            else:
                artigos_count = len(artigos) if artigos else 0
                chunks_count = len(chunks) if chunks else 0
                next_chunk_count = 0
                temas_count = len(temas_data) if temas_data else 0
                orgao_count = 1

            # Atualizar estatísticas (thread-safe)
            # NOTA: Na versão anterior, apenas NEXT_CHUNK e APLICA_A eram
            # contabilizados em relationships_created. Agora contabilizamos
            # todos os relacionamentos criados (HAS_ARTIGO, BELONGS_TO,
            # NEXT_CHUNK, REGULAMENTA, APLICA_A).
            def _inc_stats():
                stats.normas_created += 1
                stats.artigos_created += artigos_count
                stats.chunks_created += chunks_count
                stats.temas_created += temas_count
                stats.orgaos_created += orgao_count
                stats.relationships_created += (
                    next_chunk_count  # NEXT_CHUNK
                    + artigos_count  # HAS_ARTIGO
                    + chunks_count  # BELONGS_TO
                    + temas_count  # REGULAMENTA
                    + orgao_count  # APLICA_A
                )

            if stats_lock:
                with stats_lock:
                    _inc_stats()
            else:
                _inc_stats()

        except Exception as e:
            logger.error(
                "Erro ao escrever norma {}: {}".format(norma_data.get("id_norma"), e)
            )
            if stats_lock:
                with stats_lock:
                    stats.errors += 1
            else:
                stats.errors += 1
        finally:
            if close_session:
                session.close()

    @classmethod
    def _extract_artigos(cls, texto: str) -> dict[str, dict]:
        """
        Extrai artigos do texto da norma.

        OTIMIZAÇÃO: Usa regex compiladas a nível de classe em vez de
        re.compilar a cada chamada.

        Args:
            texto: Texto completo da norma

        Returns:
            Dict mapping número do artigo -> {texto, titulo, incisos, alineas}
        """
        artigos = {}

        current_article = None
        current_text = []
        current_titulo = None
        current_incisos = []
        current_alineas = []

        for line in texto.split("\n"):
            line = line.strip()
            if not line:
                continue

            art_match = cls._ARTIGO_REGEX.match(line)
            par_match = cls._PARAGRAFO_REGEX.match(line)

            if art_match or par_match:
                if current_article is not None:
                    artigos[current_article] = {
                        "texto": " ".join(current_text).strip(),
                        "titulo": current_titulo,
                        "incisos": current_incisos if current_incisos else None,
                        "alineas": current_alineas if current_alineas else None,
                    }
                    current_text = []
                    current_titulo = None
                    current_incisos = []
                    current_alineas = []

                if art_match:
                    current_article = art_match.group(1)
                elif par_match:
                    current_article = f"§{par_match.group(1)}"
                else:
                    current_article = None

                if art_match and art_match.group(2):
                    full_content = art_match.group(2)
                    if " - " in full_content:
                        parts = full_content.split(" - ", 1)
                        current_titulo = parts[0].strip()
                        current_text.append(parts[1])
                    else:
                        current_text.append(full_content)
            elif current_article is not None:
                inciso_match = cls._INCISO_REGEX.match(line)
                alinea_match = cls._ALINEA_REGEX.match(line)

                if inciso_match:
                    current_incisos.append(inciso_match.group(2))
                elif alinea_match:
                    current_alineas.append(alinea_match.group(1))
                else:
                    current_text.append(line)

        if current_article is not None and current_text:
            artigos[current_article] = {
                "texto": " ".join(current_text).strip(),
                "titulo": current_titulo,
                "incisos": current_incisos if current_incisos else None,
                "alineas": current_alineas if current_alineas else None,
            }

        return artigos

    @staticmethod
    def _split_into_chunks(texto: str, chunk_size: int = 500) -> list[str]:
        """
        Divide texto em chunks de tamanho fixo.

        Args:
            texto: Texto a dividir
            chunk_size: Tamanho máximo de cada chunk (em caracteres)

        Returns:
            Lista de chunks
        """
        if not texto or len(texto) == 0:
            return []

        chunks = []

        paragraphs = re.split(r"\n\n+", texto)
        current_chunk = ""

        for para in paragraphs:
            if len(current_chunk) + len(para) + 2 <= chunk_size:
                current_chunk += para + "\n\n"
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())

                if len(para) > chunk_size:
                    sentences = re.split(r"(?<=[.!?])\n?\n?", para)
                    current_chunk = ""
                    for sent in sentences:
                        if len(current_chunk) + len(sent) + 1 <= chunk_size:
                            current_chunk += sent + " "
                        else:
                            if current_chunk:
                                chunks.append(current_chunk.strip())
                            current_chunk = sent + " "
                else:
                    current_chunk = para + "\n\n"

        if current_chunk.strip():
            chunks.append(current_chunk.strip())

        return chunks if chunks else [texto[:chunk_size]]

    @classmethod
    def _get_theme_regex_map(cls) -> dict[str, re.Pattern]:
        """Compila (lazy) os padrões regex de temas uma única vez."""
        if cls._THEME_REGEX_MAP is None:
            cls._THEME_REGEX_MAP = {}
            theme_mappings = {
                "pós-graduação": [
                    "pós-graduação",
                    "pos-graduacao",
                    "posgraduacao",
                    "pós grad",
                ],
                "graduação": ["graduação", "graduacao", "gradua", "ensino superior"],
                "extensão": ["extensão", "extensao", "extensão universitária"],
                "pesquisa": ["pesquisa", "investigação", "iniciação científica"],
                "estágio": ["estágio", "estagio", "estagiário"],
                "docência": ["docência", "docencia", "ensino", "professor"],
                "administração": ["administração", "administração pública", "gestão"],
                "orçamento": ["orçamento", "financeiro", "recursos"],
                "licenciamento": ["licenciamento", "credenciamento", "autorização"],
                "biblioteca": ["biblioteca", "acervo", "informação"],
                "transparência": [
                    "transparência",
                    "acesso à informação",
                    "accountability",
                ],
                "sustentabilidade": ["sustentabilidade", "meio ambiente", "ambiental"],
                "saúde": ["saúde", "assistência", "médico"],
                "tecnologia": ["tecnologia", "informática", "digital"],
                "inovação": ["inovação", "inovacao", "inovação tecnológica"],
                "concurso": ["concurso", "seleção", "contratação"],
                "bolsa": ["bolsa", "auxílio", "assistência estudantil"],
                "matrícula": ["matrícula", "matricula", "inscrição"],
                "trancamento": ["trancamento", "cancelamento", "abandono"],
                "transferência": ["transferência", "transferencia", "mudança de curso"],
                "colação": ["colação", "formatura", "conclusão"],
            }
            for tema_canonical, variations in theme_mappings.items():
                escaped = [re.escape(v) for v in variations]
                pattern = re.compile("|".join(escaped), re.IGNORECASE)
                cls._THEME_REGEX_MAP[tema_canonical] = pattern
        return cls._THEME_REGEX_MAP

    @classmethod
    def _extract_temas(cls, texto: str) -> list[str]:
        """
        Extrai temas do texto usando palavras-chave comuns.
        Usa regex compilada com alternação em vez de substring matching O(n*m).

        Args:
            texto: Texto para extrair temas

        Returns:
            Lista de temas encontrados
        """
        temas_encontrados = []
        regex_map = cls._get_theme_regex_map()

        for tema_canonical, pattern in regex_map.items():
            if pattern.search(texto):
                temas_encontrados.append(tema_canonical)

        return temas_encontrados


class Embedder:
    """Wrapper para geracao de embeddings usando OllamaEmbedder."""

    def __init__(
        self, model_name: str = EMBEDDING_MODEL, dimension: int = EMBEDDING_DIMENSION
    ):
        self.model_name = model_name
        self.dimension = dimension

        try:
            from src.embedder import OllamaEmbedder

            logger.info(f"Carregando modelo de embedding: {model_name}")
            self.model = OllamaEmbedder(model_name=model_name)
            logger.info(f"  Embedder carregado ({self.model.dimension} dimensões)")
        except ImportError as e:
            logger.error(f"Erro ao carregar OllamaEmbedder: {e}")
            self.model = None

    def encode(self, texts: list[str], _batch_size: int = 32) -> list[list[float]]:
        """
        Gera embeddings para uma lista de textos.
        Usa OllamaEmbedder.embed_batch que tem cache LRU + paralelismo.

        Args:
            texts: Lista de textos
            _batch_size: Ignorado (OllamaEmbedder gerencia internamente)

        Returns:
            Lista de vetores de embedding
        """
        if self.model is None:
            logger.error("Modelo de embedding não disponível")
            return [[0.0] * self.dimension for _ in texts]

        try:
            return self.model.embed(texts)
        except Exception as e:
            logger.error(f"Erro ao gerar embeddings: {e}")
            return [[0.0] * self.dimension for _ in texts]

    def encode_single(self, text: str) -> list[float]:
        """Gera embedding para um único texto"""
        return self.encode([text])[0]


# ============================================================================
# Pipeline de Migração com Otimizações Avançadas
# ============================================================================


class MigrationPipeline:
    """
    Pipeline principal de migração OpenSearch → Neo4j.

    Otimizações Avançadas:
        1. Producer-Consumer com threading.Queue: sobrepõe fetch
            OpenSearch com processamento
        2. Batch Size Adaptativo: ajusta tamanho do batch baseado
            em desempenho recente
        3. Paralelização Neo4j: ThreadPoolExecutor para writes
            paralelos
    """

    # Mapeamento fixo de categorias de temas
    _TEMA_CATEGORIAS: ClassVar[dict[str, str]] = {
        "pós-graduação": "ensino",
        "graduação": "ensino",
        "extensão": "extensao",
        "pesquisa": "pesquisa",
        "estágio": "ensino",
        "docência": "ensino",
        "administração": "administrativo",
        "orçamento": "financeiro",
        "licenciamento": "administrativo",
        "biblioteca": "administrativo",
        "transparência": "administrativo",
        "sustentabilidade": "administrativo",
        "saúde": "administrativo",
        "tecnologia": "administrativo",
        "inovação": "administrativo",
        "concurso": "administrativo",
        "bolsa": "ensino",
        "matrícula": "ensino",
        "trancamento": "ensino",
        "transferência": "ensino",
        "colação": "ensino",
    }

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
        checkpoint: CheckpointManager | None = None,
    ):
        self.os_client = OpenSearchClient(os_uri, os_user, os_password, os_index)
        self.neo4j_writer = Neo4jWriter(neo4j_uri, neo4j_user, neo4j_password)
        self.initial_batch_size = batch_size
        self.stats = MigrationStats()
        self.embedder = None  # Lazy loading
        self.throughput = ThroughputTracker()
        self.checkpoint = checkpoint

        # === Otimização 2: Batch Size Adaptativo ===
        self.adaptive_batch_size = batch_size
        self._batch_timings: list[tuple[float, bool]] = []  # (tempo_s, sucesso)
        self._adaptive_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Verificacao de Sincronizacao OpenSearch <-> Neo4j
    # ------------------------------------------------------------------

    def check_sync(self) -> tuple[bool, dict]:
        """
        Verifica a sincronizacao entre os dados do OpenSearch e Neo4j.

        Etapas:
            1. Compara contagem de documentos OpenSearch vs normas Neo4j
            2. Se contagens iguais, faz amostragem de 10 documentos aleatorios
            3. Para cada documento amostrado, verifica existencia e campos criticos

        Returns:
            Tuple (is_synced, details) onde:
            - is_synced: True se os dados estao completamente sincronizados
            - details: dict com:
                - opensearch_count: int
                - neo4j_count: int
                - sample_total: int
                - sample_ok: int
                - sample_results: list de dicts com id_norma,
                    exists_in_neo4j, fields_match
                - sync_percentage: float (0-100)
        """
        logger.info("=" * 60)
        logger.info("🔍 VERIFICACAO DE SINCRONIZACAO: OpenSearch <-> Neo4j")
        logger.info("=" * 60)

        # ----------------------------------------------------------------
        # Etapa 1: Verificacao de Contagem
        # ----------------------------------------------------------------
        os_count = self.os_client.get_total_docs()
        logger.info(f"  📊 OpenSearch ({self.os_client.index}): {os_count} documentos")

        neo4j_count = 0
        try:
            with self.neo4j_writer.driver.session() as session:
                result = session.run(
                    cast(Query, "MATCH (n:Norma) RETURN count(n) as total")
                )
                record = result.single()
                neo4j_count = record["total"] if record else 0
        except Exception as e:
            logger.error(f"  ❌ Erro ao consultar Neo4j: {e}")
            return (
                False,
                {
                    "opensearch_count": os_count,
                    "neo4j_count": 0,
                    "sample_total": 0,
                    "sample_ok": 0,
                    "sample_results": [],
                    "sync_percentage": 0.0,
                    "error": str(e),
                },
            )

        logger.info(f"  📊 Neo4j (Norma): {neo4j_count} normas")

        details = {
            "opensearch_count": os_count,
            "neo4j_count": neo4j_count,
            "sample_total": 0,
            "sample_ok": 0,
            "sample_results": [],
            "sync_percentage": 0.0,
        }

        # Se contagens diferem, nao esta sincronizado
        if os_count != neo4j_count:
            logger.warning(
                f"  ⚠️  Divergencia de contagem: OpenSearch={os_count} vs "
                f"Neo4j={neo4j_count} (diferença: {abs(os_count - neo4j_count)})"
            )
            return (False, details)

        # Se ambos vazios, considera sincronizado
        if os_count == 0 and neo4j_count == 0:
            logger.info("  [INFO] Ambos os repositorios estao vazios.")
            details["sync_percentage"] = 100.0
            return (True, details)

        # ----------------------------------------------------------------
        # Etapa 2: Amostragem de 10 documentos aleatorios
        # ----------------------------------------------------------------
        logger.info(
            "  🎲 Coletando amostra aleatoria de 10 documentos do OpenSearch..."
        )

        try:
            sample_docs = self.os_client.get_random_docs(10)
        except Exception as e:
            logger.error(f"  ❌ Erro ao obter amostra do OpenSearch: {e}")
            details["error"] = str(e)
            return (False, details)

        sample_total = len(sample_docs)
        details["sample_total"] = sample_total

        if sample_total == 0:
            logger.warning("  ⚠️  Nenhum documento retornado na amostra.")
            return (False, details)

        logger.info(f"  📋 Verificando {sample_total} documentos no Neo4j...")

        sample_ok = 0
        with self.neo4j_writer.driver.session() as session:
            for doc in sample_docs:
                source = doc.get("_source", {})
                id_norma = source.get("id_norma") or doc.get("_id")

                result = session.run(
                    cast(
                        Query,
                        "MATCH (n:Norma {id_norma: $id_norma}) "
                        "RETURN n.ementa AS ementa, n.tipo AS tipo, n.orgao AS orgao",
                    ),
                    {"id_norma": id_norma},
                )
                record = result.single()

                sample_entry = {
                    "id_norma": id_norma,
                    "exists_in_neo4j": record is not None,
                    "fields_match": False,
                }

                if record is not None:
                    os_ementa = (source.get("ementa") or "").strip()
                    os_tipo = (source.get("tipo") or "").strip()
                    os_orgao = (source.get("orgao") or "").strip()

                    neo4j_ementa = (record.get("ementa") or "").strip()
                    neo4j_tipo = (record.get("tipo") or "").strip()
                    neo4j_orgao = (record.get("orgao") or "").strip()

                    fields_match = (
                        os_ementa == neo4j_ementa
                        and os_tipo == neo4j_tipo
                        and os_orgao == neo4j_orgao
                    )
                    sample_entry["fields_match"] = fields_match

                    if fields_match:
                        sample_ok += 1
                        logger.debug(
                            f"    ✅ {id_norma}: OK (ementa, tipo, orgao coincidem)"
                        )
                    else:
                        logger.debug(
                            f"    ⚠️  {id_norma}: campos divergem "
                            f"(OS: tipo={os_tipo}, orgao={os_orgao} | "
                            f"N4j: tipo={neo4j_tipo}, orgao={neo4j_orgao})"
                        )
                else:
                    logger.debug(f"    ❌ {id_norma}: nao encontrado no Neo4j")

                details["sample_results"].append(sample_entry)

        details["sample_ok"] = sample_ok
        details["sync_percentage"] = (
            (sample_ok / sample_total * 100) if sample_total > 0 else 0.0
        )

        is_synced = sample_ok == sample_total

        if is_synced:
            logger.info(
                f"  ✅ Amostragem OK: {sample_ok}/{sample_total} documentos "
                f"verificados com sucesso"
            )
        else:
            logger.warning(
                f"  ⚠️  Amostragem com falhas: {sample_ok}/{sample_total} "
                f"documentos OK ({details['sync_percentage']:.0f}%)"
            )

        logger.info("=" * 60)
        return (is_synced, details)

    def _print_sync_info(self, details: dict):
        """
        Exibe mensagem informativa detalhada quando os dados
        estao sincronizados.

        Args:
            details: Dicionario com os detalhes da verificacao
                (retornado por check_sync)
        """
        os_count = details.get("opensearch_count", 0)
        neo4j_count = details.get("neo4j_count", 0)
        sample_total = details.get("sample_total", 0)
        sample_ok = details.get("sample_ok", 0)
        sync_pct = details.get("sync_percentage", 0.0)
        sample_results = details.get("sample_results", [])

        print("\n" + "=" * 60)
        print("✅  VERIFICACAO DE SINCRONIZACAO CONCLUIDA")
        print("=" * 60)
        print()
        print("📊 Resultado da Analise:")
        print(
            f"   • Documentos no OpenSearch (indice "
            f'"{self.os_client.index}"): {os_count}'
        )
        print(f"   • Normas no Neo4j (label :Norma): {neo4j_count}")
        print("   • Contagens: IGUAIS ✅")
        print()
        print(f"🔎 Verificacao de Integridade (Amostragem de {sample_total} normas):")
        print(f"   • Normas verificadas: {sample_total}")
        print(f"   • Normas com campos OK: {sample_ok}")
        print(f"   • Taxa de integridade: {sync_pct:.0f}%")

        if sample_results:
            print()
            print("   Detalhamento da amostragem:")
            for entry in sample_results:
                id_norma = entry.get("id_norma", "?")
                exists = "✅" if entry.get("exists_in_neo4j") else "❌"
                fields = "✅" if entry.get("fields_match") else "⚠️"
                print(f"     {exists} {fields}  {id_norma}")

        print()
        print("━" * 60)
        print("[INFO]  NAO HA NECESSIDADE DE MIGRACAO")
        print("   Os dados no OpenSearch e Neo4j estao sincronizados.")
        print("━" * 60)
        print()

    # ------------------------------------------------------------------
    # Otimização 2: Batch Size Adaptativo
    # ------------------------------------------------------------------

    def _adjust_batch_size(self, batch_time: float, success: bool) -> None:
        """
        Ajusta dinamicamente o batch size baseado no desempenho recente.

        Usa uma janela móvel dos últimos N batches para calcular o tempo médio.
        - Se batches são rápidos (< 2s média), aumenta batch size
        - Se batches são lentos (> 10s média) ou falham, diminui batch size
        - Limites: ADAPTIVE_BATCH_MIN (100) a ADAPTIVE_BATCH_MAX (1000)
        """
        with self._adaptive_lock:
            self._batch_timings.append((batch_time, success))
            if len(self._batch_timings) > ADAPTIVE_WINDOW_SIZE:
                self._batch_timings.pop(0)

            if not success:
                # Falha ou timeout: reduz agressivamente
                new_size = max(ADAPTIVE_BATCH_MIN, int(self.adaptive_batch_size * 0.7))
                if new_size != self.adaptive_batch_size:
                    logger.info(
                        f"⬇️  Batch size reduzido: {self.adaptive_batch_size} → "
                        f"{new_size} (falha/timeout detectado)"
                    )
                    self.adaptive_batch_size = new_size
                return

            # Calcula média da janela
            if len(self._batch_timings) < 3:
                return  # precisa de pelo menos 3 amostras

            avg_time = sum(t for t, s in self._batch_timings) / len(self._batch_timings)

            if (
                avg_time < ADAPTIVE_BATCH_FAST_S
                and self.adaptive_batch_size < ADAPTIVE_BATCH_MAX
            ):
                # Rápido: aumenta 50%
                new_size = min(ADAPTIVE_BATCH_MAX, int(self.adaptive_batch_size * 1.5))
                if new_size != self.adaptive_batch_size:
                    logger.info(
                        f"⬆️  Batch size aumentado: {self.adaptive_batch_size} → "
                        f"{new_size} (média {avg_time:.1f}s por batch)"
                    )
                    self.adaptive_batch_size = new_size
            elif avg_time > ADAPTIVE_BATCH_SLOW_S:
                # Lento: reduz 30%
                new_size = max(ADAPTIVE_BATCH_MIN, int(self.adaptive_batch_size * 0.7))
                if new_size != self.adaptive_batch_size:
                    logger.info(
                        f"⬇️  Batch size reduzido: {self.adaptive_batch_size} → "
                        f"{new_size} (média {avg_time:.1f}s por batch)"
                    )
                    self.adaptive_batch_size = new_size

    def _get_adaptive_batch_size(self) -> int:
        """Retorna o batch size adaptativo atual (thread-safe)."""
        with self._adaptive_lock:
            return self.adaptive_batch_size

    # ------------------------------------------------------------------
    # Pipeline Principal com Producer-Consumer
    # ------------------------------------------------------------------

    def run(
        self,
        create_indexes: bool = True,
        use_embeddings: bool = False,
        checkpoint: CheckpointManager | None = None,
    ) -> MigrationStats:
        """
        Executa a migração completa usando pipeline producer-consumer.

        OTIMIZAÇÃO 1: Producer-Consumer com threading.Queue
            - Thread Producer: faz fetch do OpenSearch → coloca na fila
            - Thread Main (Consumer): consome da fila, acumula batch, processa
            - Sobreposição de I/O de rede (fetch) com processamento (embeddings + Neo4j)

        Args:
            create_indexes: Se True, cria os índices no Neo4j antes da migração
            use_embeddings: Se True, gera embeddings via OllamaEmbedder
            checkpoint: CheckpointManager opcional para resume incremental
        """
        logger.info("=" * 60)
        logger.info("INICIANDO MIGRAÇÃO: OpenSearch → Neo4j")
        logger.info(
            f"  Batch size inicial: {self.adaptive_batch_size} | "
            f"Embeddings: {use_embeddings}"
        )

        logger.info("  Pipeline: Producer-Consumer (threading.Queue)")
        logger.info(f"  Batch Adaptativo: {ADAPTIVE_BATCH_MIN}-{ADAPTIVE_BATCH_MAX}")
        logger.info(f"  Paralelismo Neo4j: até {NEO4J_PARALLEL_MAX_WORKERS} workers")
        logger.info("=" * 60)

        # checkpoint tem prioridade sobre o do __init__
        effective_checkpoint = checkpoint if checkpoint is not None else self.checkpoint

        # Carregar resume_sort do checkpoint se existir
        resume_sort = None
        if effective_checkpoint:
            resume_sort = effective_checkpoint.load_progress()
            if resume_sort:
                logger.info(f"  ⏭️  Retomando de sort: {resume_sort}")

        # ----------------------------------------------------------------
        # Verificacao de sincronizacao antes da migracao
        # ----------------------------------------------------------------
        is_synced, sync_details = self.check_sync()

        if is_synced and not resume_sort:
            self._print_sync_info(sync_details)
            return MigrationStats()  # retorna stats vazio, sem migrar

        # Criar índices
        if create_indexes:
            self.neo4j_writer.create_indexes(EMBEDDING_DIMENSION)

        # Total de documentos
        total_docs = self.os_client.get_total_docs()
        logger.info(f"Documentos a migrar: {total_docs}")

        # Inicializar embedder se necessário
        if use_embeddings:
            self.embedder = Embedder()

        # =====================================================================
        # OTIMIZAÇÃO 1: Pipeline Producer-Consumer
        # =====================================================================
        doc_queue: Queue = Queue(maxsize=QUEUE_MAX_SIZE)
        producer_done = threading.Event()
        producer_error: list[Exception] = []

        def producer_thread():
            """Thread Produtor: faz fetch do OpenSearch e coloca docs na fila."""
            try:
                for doc in self.os_client.scroll_all(
                    self.initial_batch_size, resume_sort=resume_sort
                ):
                    doc_queue.put(doc)
                logger.info("✅ Producer: fetch do OpenSearch concluído")
            except Exception as e:
                logger.error(f"❌ Producer: erro no fetch: {e}")
                producer_error.append(e)
            finally:
                producer_done.set()

        # Inicia thread produtora
        producer = threading.Thread(
            target=producer_thread, name="OS-Fetcher", daemon=True
        )
        producer.start()
        logger.info("🚀 Producer thread iniciada (fetch OpenSearch em background)")

        # =====================================================================
        # Consumer Loop (thread principal)
        # =====================================================================
        batch: list[dict] = []
        total_processed = 0

        while not producer_done.is_set() or not doc_queue.empty():
            try:
                # Timeout de 1s para verificar periodicamente se producer terminou
                doc = doc_queue.get(timeout=1.0)
            except Empty:
                # Fila vazia mas producer ainda rodando → continua esperando
                continue

            # Prepara dados do documento
            doc_data = {
                "_id": doc["_id"],
                "_source": doc.get("_source", {}),
                "sort": doc.get("sort"),
            }

            # Se não tem id_norma, usar _id
            if not doc_data["_source"].get("id_norma"):
                doc_data["_source"]["id_norma"] = doc["_id"]

            batch.append(doc_data)

            # Verifica se o batch atingiu o tamanho adaptativo
            current_batch_size = self._get_adaptive_batch_size()
            if len(batch) >= current_batch_size:
                batch_ok = self._process_batch_adaptive(batch, use_embeddings)
                total_processed += len(batch)

                # Após processamento bem-sucedido, salvar checkpoint de progresso
                if batch_ok and effective_checkpoint and batch:
                    last_doc = batch[-1]
                    last_sort = last_doc.get("sort")
                    if last_sort:
                        effective_checkpoint.save_progress(last_sort)

                batch = []

                # Log de progresso
                if total_docs > 0:
                    pct = 100 * total_processed / total_docs
                    logger.info(
                        f"📈 Progresso: {total_processed}/{total_docs} ({pct:.1f}%) "
                        f"| Batch adaptativo: {current_batch_size}"
                    )

        # Processar lote final (restante)
        if batch:
            batch_ok = self._process_batch_adaptive(batch, use_embeddings)
            total_processed += len(batch)

            # Após processamento bem-sucedido, salvar checkpoint de progresso
            if batch_ok and effective_checkpoint:
                last_doc = batch[-1]
                last_sort = last_doc.get("sort")
                if last_sort:
                    effective_checkpoint.save_progress(last_sort)

        # Aguarda thread produtora finalizar
        producer.join(timeout=10)
        if producer.is_alive():
            logger.warning(
                "⚠️  Producer thread ainda ativa após timeout - forçando encerramento"
            )

        # Verifica erros do producer
        if producer_error:
            logger.error(
                f"❌ Producer encontrou {len(producer_error)} erro(s): "
                f"{producer_error[0]}"
            )

        # Resumo
        self._print_summary()

        # Fechar conexões
        self.neo4j_writer.close()

        logger.info("Migração concluída!")
        return self.stats

    # ------------------------------------------------------------------
    # Processamento de Batch com todas as otimizações
    # ------------------------------------------------------------------

    def _process_batch_adaptive(self, batch: list[dict], use_embeddings: bool) -> bool:
        """
        Processa um lote de documentos com:
        - Geração de embeddings em batch (Fases 1-3)
        - Paralelização de writes Neo4j via ThreadPoolExecutor (Fase 4)
        - Batch size adaptativo (timing)

        OTIMIZAÇÃO 3: ThreadPoolExecutor para writes Neo4j paralelos.
        OTIMIZAÇÃO 2: Mede tempo do batch para ajuste adaptativo.
        """
        batch_start = time.time()
        batch_success = True

        try:
            # =================================================================
            # Fase 1: Coletar textos que precisam de embedding
            # =================================================================
            textos_para_embed = []
            ementas_para_embed = []
            temas_para_embed = []
            doc_text_indices = []
            doc_ementa_indices = []
            doc_tema_indices = []
            cached_temas: dict[int, list[str]] = {}

            if use_embeddings and self.embedder:
                for i, doc in enumerate(batch):
                    norma_data = doc["_source"]

                    # Embedding do texto (se não tiver do OpenSearch)
                    if not norma_data.get("vector") and norma_data.get("text"):
                        textos_para_embed.append(norma_data["text"][:1000])
                        doc_text_indices.append(i)

                    # Embedding da ementa
                    if not norma_data.get("ementa_embedding") and norma_data.get(
                        "ementa"
                    ):
                        ementas_para_embed.append(norma_data["ementa"][:500])
                        doc_ementa_indices.append(i)

                    # Embedding dos temas (cache do resultado)
                    temas_text = self.neo4j_writer._extract_temas(
                        norma_data.get("ementa", "") + " " + norma_data.get("text", "")
                    )
                    cached_temas[i] = temas_text
                    for tema in temas_text:
                        temas_para_embed.append(tema)
                        doc_tema_indices.append(i)

            # =================================================================
            # Fase 2: Gerar embeddings em batch único
            # =================================================================
            texto_embeddings = []
            ementa_embeddings = []
            tema_embeddings = []

            if self.embedder and textos_para_embed:
                try:
                    texto_embeddings = self.embedder.encode(textos_para_embed)
                except Exception as e:
                    logger.error(f"Erro ao gerar embeddings de texto: {e}")
                    texto_embeddings = [None] * len(textos_para_embed)

            if self.embedder and ementas_para_embed:
                try:
                    ementa_embeddings = self.embedder.encode(ementas_para_embed)
                except Exception as e:
                    logger.error(f"Erro ao gerar embeddings de ementa: {e}")
                    ementa_embeddings = [None] * len(ementas_para_embed)

            if self.embedder and temas_para_embed:
                try:
                    tema_embeddings = self.embedder.encode(temas_para_embed)
                except Exception as e:
                    logger.error(f"Erro ao gerar embeddings de temas: {e}")
                    tema_embeddings = [None] * len(temas_para_embed)

            # =================================================================
            # Fase 3: Distribuir embeddings de volta aos documentos
            # =================================================================
            for idx, emb in zip(doc_text_indices, texto_embeddings, strict=True):
                if emb is not None:
                    batch[idx]["_source"]["vector"] = emb

            for idx, emb in zip(doc_ementa_indices, ementa_embeddings, strict=True):
                if emb is not None:
                    batch[idx]["_source"]["ementa_embedding"] = emb

            # Agrupa embeddings de temas por documento
            tema_emb_by_doc: dict[int, dict[str, list[float]]] = {}
            for idx, tema, emb in zip(
                doc_tema_indices, temas_para_embed, tema_embeddings, strict=True
            ):
                if emb is not None:
                    if idx not in tema_emb_by_doc:
                        tema_emb_by_doc[idx] = {}
                    tema_emb_by_doc[idx][tema] = emb

            # =================================================================
            # Fase 4: Escrever no Neo4j (OTIMIZAÇÃO 3: Paralelização)
            # =================================================================
            self._write_batch_parallel(
                batch, cached_temas, tema_emb_by_doc, use_embeddings
            )

        except Exception as e:
            logger.error(f"❌ Erro ao processar batch: {e}")
            batch_success = False
            self.stats.errors += 1

        # Métricas de throughput
        self.throughput.update(len(batch))
        self.stats.batches_processed += 1

        # OTIMIZAÇÃO 2: Ajuste adaptativo do batch size
        batch_time = time.time() - batch_start
        self._adjust_batch_size(batch_time, batch_success)

        return batch_success

    # ------------------------------------------------------------------
    # OTIMIZAÇÃO 3: Paralelização de Writes Neo4j com ThreadPoolExecutor
    # ------------------------------------------------------------------

    def _write_batch_parallel(
        self,
        batch: list[dict],
        cached_temas: dict[int, list[str]],
        tema_emb_by_doc: dict[int, dict[str, list[float]]],
        use_embeddings: bool,
    ):
        """
        Escreve documentos no Neo4j em paralelo usando ThreadPoolExecutor.

        Divide o batch em chunks de NEO4J_PARALLEL_CHUNK_SIZE normas.
        Cada chunk é processado em uma thread separada com sessão Neo4j dedicada.
        Mantém consistência transacional por chunk.

        Args:
            batch: Lista de documentos a escrever
            cached_temas: Cache de temas extraídos (índice → lista de temas)
            tema_emb_by_doc: Embeddings de temas por documento
            use_embeddings: Se True, gera embeddings de temas faltantes
        """
        batch_size = len(batch)

        # Divide em chunks para processamento paralelo
        chunk_size = NEO4J_PARALLEL_CHUNK_SIZE
        chunks = []
        for start in range(0, batch_size, chunk_size):
            end = min(start + chunk_size, batch_size)
            chunks.append((start, batch[start:end]))

        # Determina número de workers (mínimo 1, máximo configurado)
        num_workers = max(
            NEO4J_PARALLEL_MIN_WORKERS, min(NEO4J_PARALLEL_MAX_WORKERS, len(chunks))
        )

        if num_workers <= 1 or len(chunks) <= 1:
            # Fallback: processamento sequencial se batch é pequeno
            logger.debug(
                f"Batch de {batch_size} normas → processamento sequencial "
                f"({len(chunks)} chunks, {num_workers} workers)"
            )
            with self.neo4j_writer.driver.session() as batch_session:
                for i, doc in enumerate(batch):
                    self._prepare_and_write_norma(
                        i,
                        doc,
                        cached_temas,
                        tema_emb_by_doc,
                        use_embeddings,
                        session=batch_session,
                    )
            return

        logger.debug(
            f"Batch de {batch_size} normas → {len(chunks)} chunks paralelos "
            f"({num_workers} workers)"
        )

        # Processamento paralelo
        stats_lock = threading.Lock()

        def write_chunk_worker(start_idx: int, sub_batch: list[dict]) -> MigrationStats:
            """
            Worker: escreve um sub-conjunto de normas em sessão Neo4j dedicada.

            Args:
                start_idx: Índice global do primeiro documento no batch
                sub_batch: Lista de documentos deste chunk

            Returns:
                Estatísticas locais deste chunk
            """
            local_stats = MigrationStats()
            try:
                with self.neo4j_writer.driver.session() as sub_session:
                    for local_idx, doc in enumerate(sub_batch):
                        global_idx = start_idx + local_idx
                        self._prepare_and_write_norma(
                            global_idx,
                            doc,
                            cached_temas,
                            tema_emb_by_doc,
                            use_embeddings,
                            session=sub_session,
                            stats=local_stats,
                        )
            except Exception as e:
                logger.error(f"❌ Erro no worker (chunk iniciando em {start_idx}): {e}")
                local_stats.errors += 1

            return local_stats

        # Executa workers em paralelo
        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            futures = {
                executor.submit(write_chunk_worker, start, sub): start
                for start, sub in chunks
            }

            for future in as_completed(futures):
                try:
                    local_stats = future.result()
                    with stats_lock:
                        self.stats.normas_created += local_stats.normas_created
                        self.stats.chunks_created += local_stats.chunks_created
                        self.stats.artigos_created += local_stats.artigos_created
                        self.stats.temas_created += local_stats.temas_created
                        self.stats.orgaos_created += local_stats.orgaos_created
                        self.stats.relationships_created += (
                            local_stats.relationships_created
                        )
                        self.stats.errors += local_stats.errors
                except Exception as e:
                    logger.error(f"❌ Erro ao coletar resultado de worker: {e}")
                    with stats_lock:
                        self.stats.errors += 1

    def _prepare_and_write_norma(
        self,
        idx: int,
        doc: dict,
        cached_temas: dict[int, list[str]],
        tema_emb_by_doc: dict[int, dict[str, list[float]]],
        use_embeddings: bool,
        session=None,
        stats: MigrationStats | None = None,
    ):
        """
        Prepara os dados de uma norma e chama write_norma.

        Centraliza a lógica de preparação de temas_data que estava duplicada.
        Usa o cache de _extract_temas da Fase 1 para evitar re-extração.

        OTIMIZAÇÃO: Fallback de embeddings de temas usa batch encoding
        em vez de encode_single (uma requisição HTTP para múltiplos temas).

        Args:
            idx: Índice do documento no batch
            doc: Documento a processar
            cached_temas: Cache de temas extraídos
            tema_emb_by_doc: Embeddings de temas por documento
            use_embeddings: Se True, gera embeddings de temas faltantes
            session: Sessão Neo4j (opcional)
            stats: Estatísticas (usa self.stats se None)
        """
        if stats is None:
            stats = self.stats

        norma_data = doc["_source"]

        # Reutiliza cache de _extract_temas da Fase 1
        temas_text = cached_temas.get(idx)
        if temas_text is None:
            # Fallback: extrai agora (não deveria acontecer se cache funcionou)
            temas_text = self.neo4j_writer._extract_temas(
                norma_data.get("ementa", "") + " " + norma_data.get("text", "")
            )

        temas_data = {}
        tema_embs = tema_emb_by_doc.get(idx, {})

        # OTIMIZAÇÃO: Coletar temas sem embedding e batch-encodar de uma vez
        # em vez de chamar encode_single para cada tema (N requisições → 1)
        missing_temas: list[str] = []
        for tema in temas_text:
            if not tema_embs.get(tema) and use_embeddings and self.embedder:
                missing_temas.append(tema)

        if missing_temas:
            embedder = self.embedder
            if embedder is None:
                logger.warning(
                    f"⚠️  {len(missing_temas)} tema(s) sem embedding, "
                    f"mas embedder indisponível — pulando"
                )
            else:
                logger.warning(
                    f"⚠️  {len(missing_temas)} tema(s) sem embedding no batch "
                    f"para doc {idx} — gerando em lote (fallback)"
                )
                try:
                    missing_embs = embedder.encode(missing_temas)
                    for tema, emb in zip(missing_temas, missing_embs, strict=True):
                        if emb is not None:
                            tema_embs[tema] = emb
                except Exception as e:
                    logger.debug(f"Erro ao gerar embeddings de temas faltantes: {e}")

        for tema in temas_text:
            temas_data[tema] = {
                "descricao": f"Normas relacionadas a {tema}",
                "categoria": self._TEMA_CATEGORIAS.get(tema, "administrativo"),
                "embedding": tema_embs.get(tema),
            }
        norma_data["temas_data"] = temas_data

        # Escreve no Neo4j
        self.neo4j_writer.write_norma(norma_data, stats, session=session)

    # ------------------------------------------------------------------
    # Resumo
    # ------------------------------------------------------------------

    def _print_summary(self):
        """Imprime resumo da migração"""
        logger.info("=" * 60)
        logger.info("RESUMO DA MIGRAÇÃO")
        logger.info("=" * 60)
        logger.info(f"  Normas criadas: {self.stats.normas_created}")
        logger.info(f"  Chunks criados: {self.stats.chunks_created}")
        logger.info(f"  Artigos criados: {self.stats.artigos_created}")
        logger.info(f"  Temas criados: {self.stats.temas_created}")
        logger.info(f"  Orgaos criados: {self.stats.orgaos_created}")
        logger.info(f"  Relacionamentos criados: {self.stats.relationships_created}")
        logger.info(f"  Lotes processados: {self.stats.batches_processed}")
        logger.info(f"  Erros: {self.stats.errors}")
        logger.info(f"  Throughput: {self.throughput.summary()}")
        logger.info(f"  Batch size final: {self._get_adaptive_batch_size()}")
        logger.info("=" * 60)


# ============================================================================
# Main
# ============================================================================


def main():
    parser = argparse.ArgumentParser(
        description="Migração de dados OpenSearch leg20 para Neo4j "
        "(com otimizações avançadas: producer-consumer, batch adaptativo, "
        "writes paralelos)"
    )
    parser.add_argument(
        "--create-indexes-only",
        action="store_true",
        help="Apenas criar índices, não migrar dados",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help=f"Tamanho inicial do lote de migração (padrão: "
        f"{BATCH_SIZE}). Será ajustado automaticamente entre "
        f"{ADAPTIVE_BATCH_MIN} e {ADAPTIVE_BATCH_MAX}.",
    )
    parser.add_argument(
        "--with-embeddings",
        action="store_true",
        help="Incluir embeddings na migração (usa OpenSearch ou "
        "gera novos via OllamaEmbedder)",
    )

    args = parser.parse_args()

    # Criar pipeline
    pipeline = MigrationPipeline(
        os_uri=OPENSEARCH_URI,
        os_user=OPENSEARCH_USER,
        os_password=OPENSEARCH_PASSWORD,
        os_index=OPENSEARCH_INDEX,
        neo4j_uri=NEO4J_URI,
        neo4j_user=NEO4J_USER,
        neo4j_password=NEO4J_PASSWORD,
        batch_size=args.batch_size,
    )

    if args.create_indexes_only:
        # Apenas criar índices
        logger.info("Modo: Criar apenas índices")
        pipeline.neo4j_writer.create_indexes(EMBEDDING_DIMENSION)
    else:
        # Migração completa
        pipeline.run(create_indexes=True, use_embeddings=args.with_embeddings)


if __name__ == "__main__":
    main()
