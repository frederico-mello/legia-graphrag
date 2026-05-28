#!/usr/bin/env python3
r"""
Script: Repopular ementa e full_text nas Normas do Neo4j a partir do OpenSearch.

Contexto:
    - 26.592 Normas no Neo4j sem os campos `ementa` e `full_text`
    - 274.905 chunks no OpenSearch (leg20) agrupados por metadata.idDocumento
    - Cada chunk contém cabeçalho + ementa + conteúdo de seção específica

Estratégia:
    1. Scroll OpenSearch, agrupa chunks por idDocumento
    2. Para cada documento: extrai ementa do prefixo comum e concatena full_text
    3. Atualiza Neo4j (MATCH por id_documento, SET ementa/full_text)
    4. Gera embeddings de ementa (Ollama bge-m3, 1024d) e popula índice vetorial

Uso:
    python repopulate_normas.py [--dry-run] [--no-embeddings] [--batch-size 100]

Dependências:
    - neo4j, opensearch-py, python-dotenv
    - Ollama com bge-m3:latest para embeddings
"""

import argparse
import logging
import os
import re
import time
import traceback
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from src.checkpoint import CheckpointManager
from src.constants import require_env

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Carrega .env
try:
    from dotenv import load_dotenv

    load_dotenv()
    logger.info(".env carregado com sucesso")
except ImportError:
    logger.warning("python-dotenv nao instalado - usando variaveis de ambiente")

# ============================================================================
# Configurações
# ============================================================================

NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = require_env("NEO4J_PASSWORD")

OPENSEARCH_URI = os.getenv("OPENSEARCH_URI", "https://localhost:9200")
OPENSEARCH_USER = os.getenv("OPENSEARCH_USER", "admin")
OPENSEARCH_PASSWORD = require_env("OPENSEARCH_PASSWORD")
OPENSEARCH_INDEX = os.getenv("OPENSEARCH_INDEX", "leg20")
OPENSEARCH_VERIFY_CERTS = os.getenv("OPENSEARCH_VERIFY_CERTS", "true").lower() not in (
    "false",
    "0",
    "no",
)

EMBEDDING_DIMENSION = int(os.getenv("EMBEDDING_DIMENSION", "1024"))

# ============================================================================
# Configurações de Retry
# ============================================================================

RETRY_MAX_ATTEMPTS = 3
RETRY_BACKOFF_BASE = 2.0  # segundos
RETRY_BACKOFF_MAX = 30.0  # segundos

# ============================================================================
# Padrões para extração de ementa
# ============================================================================

# Marcadores que indicam o fim da ementa e início do conteúdo estruturado
EMENTA_END_MARKERS = [
    r"\n\s*(?:SUBSE[ÇC][ÃA]O|SE[ÇC][ÃA]O|CAP[ÍI]TULO|T[ÍI]TULO)\s+[IVXLC\d]+",
    r"\n\s*(?:SUBSE[ÇC][ÃA]O|SE[ÇC][ÃA]O|CAP[ÍI]TULO|T[ÍI]TULO)\b",
    r"\n\s*Art(?:igo|\.)?\s+\d+",
    r"\n\s*§\s*\d+",
]

# Compila regex
_EMENTA_END_RE = re.compile("|".join(EMENTA_END_MARKERS), re.IGNORECASE)

# Cabeçalho comum que aparece em todo chunk (precisa ser removido para full_text)
# Ex: "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982.\n\nAprova o Regimento..."
# Detectamos como: primeira linha (título) + "\n\n" + texto da ementa
_HEADER_PATTERN = re.compile(
    r"^([A-ZÀ-Ú][A-ZÀ-Ú\s]+(?:N[º°]\s*[\d.]+)?[.,]\s*DE\s+\d+\s*DE\s+[A-ZÀ-Ú]+\s*DE\s+\d{4}[.,]?)",
    re.IGNORECASE,
)


# ============================================================================
# Estruturas de Dados para Tracking de Erros
# ============================================================================


@dataclass
class DocumentErrorRecord:
    """Registro de erro no processamento de um documento individual."""

    doc_id: str
    batch_index: int
    phase: str  # 'neo4j_update' | 'embedding_generation' | 'embedding_save'
    error_type: str
    error_message: str
    traceback: str
    timestamp: str
    retries_attempted: int = 0
    final_status: str = "failed"  # 'failed' | 'recovered'


@dataclass
class BatchErrorRecord:
    """Registro de erro no processamento de um batch de embeddings."""

    batch_id: int
    batch_size: int
    phase: str  # 'embedding_generation' | 'embedding_save'
    error_type: str
    error_message: str
    traceback: str
    timestamp: str
    retries_attempted: int = 0
    documents_affected: list[str] = field(default_factory=list)
    final_status: str = "failed"  # 'failed' | 'recovered'


def extract_ementa(text: str, max_length: int = 1000) -> str:
    """
    Extrai a ementa do início do texto de um chunk.

    A ementa é o texto antes do primeiro marcador estrutural
    (Seção, Capítulo, Título, Artigo, etc.).

    Args:
        text: Texto do chunk (inclui cabeçalho + ementa + conteúdo)
        max_length: Tamanho máximo da ementa extraída

    Returns:
        Texto da ementa
    """
    # Procura o primeiro marcador estrutural
    match = _EMENTA_END_RE.search(text)
    if match:
        ementa_text = text[: match.start()].strip()
    else:
        # Se não encontrar marcador, pega o texto inteiro
        # (documentos pequenos podem não ter seções)
        ementa_text = text.strip()

    # Remove o título (primeira linha) se for muito parecido com cabeçalho
    # Mantém a ementa mais limpa
    lines = ementa_text.split("\n")
    # Se a primeira linha parece um título formal (upper case, contém data)
    if lines and _HEADER_PATTERN.match(lines[0].strip()):
        # Remove a primeira linha (título) e linhas em branco seguintes
        ementa_lines = []
        skip_blank = True
        for i, line in enumerate(lines):
            if i == 0:
                continue  # pula título
            if skip_blank and not line.strip():
                continue  # pula blanks após título
            skip_blank = False
            ementa_lines.append(line)
        ementa_text = "\n".join(ementa_lines).strip()

    # Trunca se necessário
    if len(ementa_text) > max_length:
        ementa_text = ementa_text[:max_length].rsplit(" ", 1)[0] + "..."

    return ementa_text


def strip_common_header(text: str) -> tuple[str, str]:
    """
    Remove o cabeçalho comum (título + ementa) de um chunk,
    retornando apenas o conteúdo específico da seção.

    Args:
        text: Texto completo do chunk

    Returns:
        Tupla (cabecalho_prefixo, conteudo_secao)
    """
    # Encontra onde começa o conteúdo específico
    match = _EMENTA_END_RE.search(text)
    if match:
        header = text[: match.start()].strip()
        content = text[match.start() :].strip()
        return header, content
    # Documento sem seções - retorna tudo como conteúdo
    return "", text.strip()


def build_document_texts(chunks: list[str]) -> tuple[str, str]:
    """
    Constrói ementa e full_text a partir de uma lista de chunks.

    A ementa é extraída do primeiro chunk.
    O full_text é construído concatenando todos os chunks,
    removendo cabeçalhos duplicados.

    Args:
        chunks: Lista de textos dos chunks de um documento

    Returns:
        Tupla (ementa, full_text)
    """
    if not chunks:
        return "", ""

    # Extrai ementa do primeiro chunk
    ementa = extract_ementa(chunks[0])

    # Constrói full_text: cabeçalho do primeiro + seções únicas de todos
    header, first_section = strip_common_header(chunks[0])

    # O full_text começa com o cabeçalho + primeira seção
    sections = []
    if header:
        sections.append(header)
    if first_section:
        sections.append(first_section)

    # Para chunks subsequentes, extrai apenas o conteúdo específico
    seen_sections = set()
    if first_section:
        seen_sections.add(first_section[:100])  # usa prefixo como fingerprint

    for chunk in chunks[1:]:
        _, section_content = strip_common_header(chunk)
        if section_content:
            # Evita duplicação exata de seções
            section_fp = section_content[:100]
            if section_fp not in seen_sections:
                seen_sections.add(section_fp)
                sections.append(section_content)

    full_text = "\n\n".join(sections)

    return ementa, full_text


# ============================================================================
# CheckResult — Resultado da verificação prévia
# ============================================================================


@dataclass
class CheckResult:
    """Resultado da verificação prévia de sincronização Neo4j <-> OpenSearch."""

    synced: bool
    neo4j_norma_count: int
    opensearch_chunk_count: int
    normas_with_ementa: int
    normas_with_full_text: int
    normas_with_both: int
    normas_missing_data: int
    sample_analysis: dict | None = None
    reason: str = ""

    def display(self) -> str:
        """Retorna uma string formatada para exibição do resultado."""
        lines = [
            "=" * 60,
            "RESULTADO DA VERIFICAÇÃO PRÉVIA",
            "=" * 60,
            f"  Nós Norma no Neo4j:           {self.neo4j_norma_count:>6}",
            f"  Chunks no OpenSearch:          {self.opensearch_chunk_count:>6}",
            f"  Normas com ementa:             {self.normas_with_ementa:>6}",
            f"  Normas com full_text:          {self.normas_with_full_text:>6}",
            f"  Normas com ambos:              {self.normas_with_both:>6}",
            f"  Normas SEM dados (pendentes):  {self.normas_missing_data:>6}",
        ]
        if self.sample_analysis:
            sample = self.sample_analysis
            lines.extend(
                [
                    "",
                    "  [Análise por Amostragem]",
                    f"    Nós amostrados:              {sample.get('sampled', 0)}",
                    f"    Prop. com ementa:             {sample.get('pct_with_ementa', 0):.1f}%",
                    f"    Prop. com full_text:          {sample.get('pct_with_full_text', 0):.1f}%",
                ]
            )
        lines.extend(
            [
                "",
                f"  Status: {'✅ SINCRONIZADO' if self.synced else '⚠️  DESATUALIZADO'}",
                f"  Motivo: {self.reason}",
                "=" * 60,
            ]
        )
        return "\n".join(lines)


# ============================================================================
# Cliente OpenSearch
# ============================================================================


class OpenSearchChunkReader:
    """Lê chunks do OpenSearch e agrupa por idDocumento."""

    def __init__(self, uri: str, user: str, password: str, index: str):
        from opensearchpy import OpenSearch

        self.index = index
        self.client = OpenSearch(
            [uri],
            http_auth=(user, password),
            verify_certs=OPENSEARCH_VERIFY_CERTS,
            timeout=60,
        )
        logger.info(f"Conectado ao OpenSearch: {uri}/{index}")

    def get_total_docs(self) -> int:
        """Retorna o total de documentos no índice."""
        result = self.client.count(index=self.index)
        return result["count"]

    def scroll_all_chunks(self, batch_size: int = 1000):
        """
        Itera sobre todos os chunks usando PIT API.

        Yields:
            Tupla (idDocumento, text)
        """
        total_fetched = 0
        scroll_timeout = "5m"

        pit = self.client.create_pit(
            index=self.index, params={"keep_alive": scroll_timeout}
        )
        pit_id = pit["pit_id"]

        search_after = None

        try:
            while True:
                query = {
                    "query": {"match_all": {}},
                    "size": batch_size,
                    "pit": {"id": pit_id, "keep_alive": scroll_timeout},
                    "sort": [{"_doc": "asc"}],
                    "_source": ["text", "metadata.idDocumento"],
                }

                if search_after:
                    query["search_after"] = search_after

                result = self.client.search(body=query)
                hits = result["hits"]["hits"]

                if not hits:
                    break

                for hit in hits:
                    total_fetched += 1
                    source = hit.get("_source", {})
                    doc_id = source.get("metadata", {}).get("idDocumento", "")
                    text = source.get("text", "")
                    if doc_id and text:
                        yield doc_id, text
                    search_after = hit.get("sort")

                # Renovar PIT
                try:
                    self.client.delete_pit(body={"pit_id": pit_id})
                except Exception:
                    pass
                pit = self.client.create_pit(
                    index=self.index, params={"keep_alive": scroll_timeout}
                )
                pit_id = pit["pit_id"]

        finally:
            try:
                self.client.delete_pit(body={"pit_id": pit_id})
            except Exception:
                pass

        logger.info(f"Scroll concluido - total de {total_fetched} chunks processados")


# ============================================================================
# Embedder (Ollama)
# ============================================================================


class OllamaEmbedderWrapper:
    """Wrapper para OllamaEmbedder com suporte a batch."""

    def __init__(self):
        from src.embedder import OllamaEmbedder

        self.embedder = OllamaEmbedder()
        self.dimension = self.embedder.dimension
        logger.info(
            f"Embedder Ollama inicializado: {self.embedder.model_name}, {self.dimension}d"
        )

    def embed_batch(self, texts: list[str]) -> list[list[float] | None]:
        """
        Gera embeddings para uma lista de textos.

        Args:
            texts: Lista de textos para embedar

        Returns:
            Lista de embeddings (ou None para textos vazios)
        """
        if not texts:
            return []

        # Filtra textos vazios
        valid_texts = []
        valid_indices = []
        for i, text in enumerate(texts):
            if text and text.strip():
                valid_texts.append(text)
                valid_indices.append(i)

        if not valid_texts:
            return [None] * len(texts)

        try:
            embeddings = self.embedder.embed_batch(valid_texts)
        except Exception:
            logger.exception("Erro ao gerar embeddings")
            # Re-raise para permitir retry pelo chamador
            raise

        # Reconstrói lista com None para textos vazios
        result: list[list[float] | None] = [None] * len(texts)
        for idx, emb in zip(valid_indices, embeddings):
            result[idx] = emb

        return result


# ============================================================================
# Função Utilitária: Retry com Backoff
# ============================================================================


def _now_iso() -> str:
    """Retorna timestamp UTC no formato ISO 8601."""
    return datetime.now(UTC).isoformat()


def _format_exception(exc: Exception) -> str:
    """Formata uma exceção com traceback completo para log."""
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


# ============================================================================
# Pipeline de Repopulação
# ============================================================================


class RepopulatePipeline:
    """Pipeline para repopular ementa e full_text nas Normas."""

    def __init__(
        self, batch_size: int = 100, checkpoint: CheckpointManager | None = None
    ):
        self.batch_size = batch_size
        self.checkpoint = checkpoint
        self.os_reader = OpenSearchChunkReader(
            OPENSEARCH_URI, OPENSEARCH_USER, OPENSEARCH_PASSWORD, OPENSEARCH_INDEX
        )
        self.embedder = None  # lazy init

        # Tracking de erros para relatório final
        self.document_errors: list[DocumentErrorRecord] = []
        self.batch_errors: list[BatchErrorRecord] = []
        self._batch_error_counter: int = 0

    # ------------------------------------------------------------------
    # Verificação Prévia (check)
    # ------------------------------------------------------------------

    def check(self, sample_size: int = 100) -> CheckResult:
        """
        Verifica se há necessidade real de repopulação comparando o estado
        do Neo4j com a fonte de dados no OpenSearch.

        Estratégia:
            1. Conta nós Norma no Neo4j e chunks no OpenSearch
            2. Verifica quantos nós Norma têm ementa/full_text preenchidos
            3. Para volumes grandes (> sample_size*2), complementa com
               amostragem aleatória de sample_size nós
            4. Determina se a repopulação é necessária com base na
               proporção de dados faltantes

        Args:
            sample_size: Quantidade de nós a amostrar para análise
                          detalhada (usado apenas se total > sample_size*2)

        Returns:
            CheckResult com diagnóstico completo e flag synced
        """
        logger.info("=" * 60)
        logger.info("VERIFICAÇÃO PRÉVIA: Estado Neo4j vs OpenSearch")
        logger.info(f"  Parâmetros: sample_size={sample_size}")
        logger.info("=" * 60)

        from neo4j import GraphDatabase

        # ------------------------------------------------------------------
        # Passo 1: Contagem no Neo4j
        # ------------------------------------------------------------------
        logger.info("[Check] Passo 1/4: Consultando contagens no Neo4j...")
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

        try:
            with driver.session() as session:
                # Contagem de Normas (total e com propriedades)
                result = session.run("""
                    MATCH (n:Norma)
                    RETURN
                        count(n) AS total,
                        count(CASE WHEN n.ementa IS NOT NULL AND n.ementa <> ''
                              THEN 1 END) AS with_ementa,
                        count(CASE WHEN n.full_text IS NOT NULL AND n.full_text <> ''
                              THEN 1 END) AS with_full_text,
                        count(CASE WHEN
                            (n.ementa IS NULL OR n.ementa = '') AND
                            (n.full_text IS NULL OR n.full_text = '')
                        THEN 1 END) AS missing_both,
                        count(CASE WHEN
                            n.ementa IS NOT NULL AND n.ementa <> '' AND
                            n.full_text IS NOT NULL AND n.full_text <> ''
                        THEN 1 END) AS with_both
                """)
                record = result.single()
                neo4j_total = record["total"] if record else 0
                with_ementa = record["with_ementa"] if record else 0
                with_full_text = record["with_full_text"] if record else 0
                with_both = record["with_both"] if record else 0
                missing_both = record["missing_both"] if record else 0

            logger.info(
                "[Check] Neo4j: total=%d, com_ementa=%d, com_full_text=%d, "
                "com_ambos=%d, sem_dados=%d",
                neo4j_total,
                with_ementa,
                with_full_text,
                with_both,
                missing_both,
            )
            logger.debug(
                "[Check] DEBUG: Proporção ementa=%.1f%%, full_text=%.1f%%, "
                "ambos=%.1f%%",
                100 * with_ementa / max(neo4j_total, 1),
                100 * with_full_text / max(neo4j_total, 1),
                100 * with_both / max(neo4j_total, 1),
            )

        finally:
            driver.close()

        # ------------------------------------------------------------------
        # Passo 2: Contagem no OpenSearch
        # ------------------------------------------------------------------
        logger.info("[Check] Passo 2/4: Consultando contagem no OpenSearch...")
        try:
            os_total = self.os_reader.get_total_docs()
            logger.info(
                "[Check] OpenSearch (índice %s): %d chunks",
                self.os_reader.index,
                os_total,
            )
        except Exception as e:
            logger.warning("[Check] Não foi possível consultar OpenSearch: %s", e)
            os_total = -1  # indisponível

        # ------------------------------------------------------------------
        # Passo 3: Amostragem (se volume for grande)
        # ------------------------------------------------------------------
        sample_data = None
        if neo4j_total > sample_size * 2:
            logger.info(
                "[Check] Passo 3/4: Amostragem de %d nós aleatórios "
                "(total=%d > limiar=%d)...",
                sample_size,
                neo4j_total,
                sample_size * 2,
            )
            driver2 = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
            try:
                with driver2.session() as session:
                    sample_result = session.run(
                        """
                        MATCH (n:Norma)
                        WITH n, rand() AS r
                        ORDER BY r
                        LIMIT $sample_size
                        RETURN
                            count(n) AS sampled,
                            count(CASE WHEN n.ementa IS NOT NULL AND n.ementa <> ''
                                  THEN 1 END) AS with_ementa,
                            count(CASE WHEN n.full_text IS NOT NULL
                                      AND n.full_text <> ''
                                  THEN 1 END) AS with_full_text,
                            count(CASE WHEN
                                n.ementa IS NOT NULL AND n.ementa <> '' AND
                                n.full_text IS NOT NULL AND n.full_text <> ''
                            THEN 1 END) AS with_both
                    """,
                        {"sample_size": sample_size},
                    )
                    srec = sample_result.single()
                    sampled = srec["sampled"] if srec else 0
                    s_with_ementa = srec["with_ementa"] if srec else 0
                    s_with_full_text = srec["with_full_text"] if srec else 0
                    s_with_both = srec["with_both"] if srec else 0

                sample_data = {
                    "sampled": sampled,
                    "with_ementa": s_with_ementa,
                    "with_full_text": s_with_full_text,
                    "with_both": s_with_both,
                    "pct_with_ementa": 100 * s_with_ementa / max(sampled, 1),
                    "pct_with_full_text": 100 * s_with_full_text / max(sampled, 1),
                }
                logger.info(
                    "[Check] Amostra: %d nós — ementa=%.1f%%, full_text=%.1f%%",
                    sampled,
                    sample_data["pct_with_ementa"],
                    sample_data["pct_with_full_text"],
                )
                logger.debug(
                    "[Check] DEBUG amostra: with_ementa=%d, with_full_text=%d, "
                    "with_both=%d",
                    s_with_ementa,
                    s_with_full_text,
                    s_with_both,
                )
            finally:
                driver2.close()
        else:
            logger.info(
                "[Check] Passo 3/4: Volume pequeno (%d <= %d), "
                "amostragem desnecessária — usando contagem completa",
                neo4j_total,
                sample_size * 2,
            )

        # ------------------------------------------------------------------
        # Passo 4: Decisão
        # ------------------------------------------------------------------
        logger.info("[Check] Passo 4/4: Avaliando necessidade de repopulação...")

        # Critérios para considerar "sincronizado":
        #   (a) Nenhum nó sem dados (missing_both == 0)
        #   (b) Se temos amostra, a proporção de faltantes é < 5%
        #   (c) Se temos OpenSearch, a diferença de contagem não é drástica
        synced = True
        reasons = []

        if neo4j_total == 0:
            synced = False
            reasons.append("Nenhum nó Norma encontrado no Neo4j — banco vazio")
        elif missing_both > 0:
            missing_pct = 100 * missing_both / neo4j_total
            if missing_pct > 5:
                synced = False
                reasons.append(
                    f"{missing_both} nós ({missing_pct:.1f}%) sem ementa e "
                    f"full_text — acima do limiar de 5%"
                )
            elif missing_both > 0:
                reasons.append(
                    f"{missing_both} nós ({missing_pct:.1f}%) sem ementa e "
                    f"full_text — dentro do limiar, mas recomendável atualizar"
                )
                # Não marca como não sincronizado se < 5%, mas avisa

        # Valida com amostra se disponível
        if sample_data and synced:
            if sample_data["pct_with_ementa"] < 95:
                synced = False
                reasons.append(
                    f"Amostra: apenas {sample_data['pct_with_ementa']:.1f}% "
                    f"com ementa (mínimo 95%)"
                )
            if sample_data["pct_with_full_text"] < 95:
                synced = False
                reasons.append(
                    f"Amostra: apenas {sample_data['pct_with_full_text']:.1f}% "
                    f"com full_text (mínimo 95%)"
                )

        if not reasons:
            reasons.append(
                "Todos os nós Norma estão com ementa e full_text preenchidos"
            )

        reason_str = "; ".join(reasons)

        logger.info(
            "[Check] Resultado: %s — %s",
            "SINCRONIZADO" if synced else "DESATUALIZADO",
            reason_str,
        )

        result = CheckResult(
            synced=synced,
            neo4j_norma_count=neo4j_total,
            opensearch_chunk_count=os_total,
            normas_with_ementa=with_ementa,
            normas_with_full_text=with_full_text,
            normas_with_both=with_both,
            normas_missing_data=missing_both,
            sample_analysis=sample_data,
            reason=reason_str,
        )

        logger.info("=" * 60)
        return result

    # ------------------------------------------------------------------
    # Métodos de Retry
    # ------------------------------------------------------------------

    def _retry_neo4j_update(
        self,
        session,
        doc_id: str,
        ementa: str,
        full_text: str,
    ) -> bool:
        """
        Atualiza um documento no Neo4j com retry e backoff exponencial.

        Args:
            session: Sessão Neo4j ativa
            doc_id: ID do documento
            ementa: Texto da ementa
            full_text: Texto completo

        Returns:
            True se atualizado com sucesso, False se falhou após todos os retries.
        """
        last_exception = None
        for attempt in range(1, RETRY_MAX_ATTEMPTS + 1):
            try:
                result = session.run(
                    """
                    MATCH (n:Norma {id_documento: $id_documento})
                    SET n.ementa = $ementa,
                        n.full_text = $full_text
                    RETURN count(n) AS updated
                """,
                    {"id_documento": doc_id, "ementa": ementa, "full_text": full_text},
                )
                record = result.single()
                updated = record["updated"] if record else 0

                if updated > 0:
                    if attempt > 1:
                        logger.info(
                            "  [RETRY] Doc %s recuperado na tentativa %d/%d (Neo4j update)",
                            doc_id,
                            attempt,
                            RETRY_MAX_ATTEMPTS,
                        )
                    return True
                # Documento não encontrado — não é erro de rede, não retry
                return False

            except Exception as e:
                last_exception = e
                if attempt < RETRY_MAX_ATTEMPTS:
                    backoff = min(RETRY_BACKOFF_BASE**attempt, RETRY_BACKOFF_MAX)
                    logger.warning(
                        "  [RETRY %d/%d] Falha ao atualizar Neo4j para doc %s: %s. "
                        "Backoff %.1fs...",
                        attempt,
                        RETRY_MAX_ATTEMPTS,
                        doc_id,
                        e,
                        backoff,
                    )
                    time.sleep(backoff)
                else:
                    logger.exception(
                        "  [FALHA FINAL] Neo4j update para doc %s esgotado após "
                        "%d tentativas: %s",
                        doc_id,
                        RETRY_MAX_ATTEMPTS,
                        e,
                    )
                    logger.exception(
                        "  [TRACEBACK] doc=%s: %s",
                        doc_id,
                        _format_exception(e),
                    )

        # Registra erro estruturado
        self.document_errors.append(
            DocumentErrorRecord(
                doc_id=doc_id,
                batch_index=0,
                phase="neo4j_update",
                error_type=type(last_exception).__name__
                if last_exception
                else "Unknown",
                error_message=str(last_exception)
                if last_exception
                else "Unknown error",
                traceback=_format_exception(last_exception) if last_exception else "",
                timestamp=_now_iso(),
                retries_attempted=RETRY_MAX_ATTEMPTS,
                final_status="failed",
            )
        )
        return False

    def _retry_embedding_generation(
        self,
        batch_id: int,
        ementas: list[str],
        doc_ids: list[str],
    ) -> list[list[float] | None] | None:
        """
        Gera embeddings em batch com retry e backoff exponencial.

        Args:
            batch_id: Identificador do batch para tracking
            ementas: Lista de textos para embedar
            doc_ids: Lista de IDs de documentos (para error tracking)

        Returns:
            Lista de embeddings ou None se falhou após todos os retries.
        """
        if not self.embedder:
            return None

        last_exception = None
        for attempt in range(1, RETRY_MAX_ATTEMPTS + 1):
            try:
                embeddings = self.embedder.embed_batch(ementas)
                if attempt > 1:
                    logger.info(
                        "  [RETRY] Batch %d recuperado na tentativa %d/%d (embedding generation)",
                        batch_id,
                        attempt,
                        RETRY_MAX_ATTEMPTS,
                    )
                return embeddings

            except Exception as e:
                last_exception = e
                if attempt < RETRY_MAX_ATTEMPTS:
                    backoff = min(
                        RETRY_BACKOFF_BASE
                        ** (attempt + 1),  # +1 para backoff maior em embedding
                        RETRY_BACKOFF_MAX,
                    )
                    logger.warning(
                        "  [RETRY %d/%d] Falha ao gerar embeddings do batch %d: %s. "
                        "Backoff %.1fs...",
                        attempt,
                        RETRY_MAX_ATTEMPTS,
                        batch_id,
                        e,
                        backoff,
                    )
                    time.sleep(backoff)
                else:
                    logger.exception(
                        "  [FALHA FINAL] Geração de embeddings do batch %d esgotado após "
                        "%d tentativas: %s",
                        batch_id,
                        RETRY_MAX_ATTEMPTS,
                        e,
                    )
                    logger.exception(
                        "  [TRACEBACK] batch=%d: %s",
                        batch_id,
                        _format_exception(e),
                    )

        # Registra erro estruturado
        self.batch_errors.append(
            BatchErrorRecord(
                batch_id=batch_id,
                batch_size=len(ementas),
                phase="embedding_generation",
                error_type=type(last_exception).__name__
                if last_exception
                else "Unknown",
                error_message=str(last_exception)
                if last_exception
                else "Unknown error",
                traceback=_format_exception(last_exception) if last_exception else "",
                timestamp=_now_iso(),
                retries_attempted=RETRY_MAX_ATTEMPTS,
                documents_affected=doc_ids.copy(),
                final_status="failed",
            )
        )
        return None

    def _retry_embedding_save(
        self,
        session,
        batch_id: int,
        doc_ids: list[str],
        embeddings: list[list[float] | None],
    ) -> int:
        """
        Salva embeddings no Neo4j em transação explícita com retry.
        Um batch de embeddings é salvo atomicamente: ou todos são commitados
        ou nenhum (rollback em caso de falha).

        Args:
            session: Sessão Neo4j ativa
            batch_id: Identificador do batch para tracking
            doc_ids: Lista de IDs de documentos
            embeddings: Lista de embeddings correspondentes

        Returns:
            Número de embeddings salvos com sucesso.
        """

        saved_count = 0
        last_exception = None
        docs_in_batch = [
            doc_id for doc_id, emb in zip(doc_ids, embeddings) if emb is not None
        ]

        for attempt in range(1, RETRY_MAX_ATTEMPTS + 1):
            tx = None
            try:
                # Transação explícita: todas as operações do batch são atômicas
                tx = session.begin_transaction()
                batch_saved = 0
                for doc_id, embedding in zip(doc_ids, embeddings):
                    if embedding is None:
                        continue
                    tx.run(
                        """
                        MATCH (n:Norma {id_documento: $id_documento})
                        SET n.ementa_embedding = $embedding
                    """,
                        {"id_documento": doc_id, "embedding": embedding},
                    )
                    batch_saved += 1

                tx.commit()
                saved_count = batch_saved

                if attempt > 1:
                    logger.info(
                        "  [RETRY] Batch %d recuperado na tentativa %d/%d (embedding save, %d docs)",
                        batch_id,
                        attempt,
                        RETRY_MAX_ATTEMPTS,
                        saved_count,
                    )
                return saved_count

            except Exception as e:
                last_exception = e
                if tx is not None:
                    try:
                        tx.rollback()
                    except Exception:
                        pass
                if tx is not None:
                    try:
                        tx.close()
                    except Exception:
                        pass

                if attempt < RETRY_MAX_ATTEMPTS:
                    backoff = min(RETRY_BACKOFF_BASE**attempt, RETRY_BACKOFF_MAX)
                    logger.warning(
                        "  [RETRY %d/%d] Falha ao salvar embeddings do batch %d: %s. "
                        "Backoff %.1fs...",
                        attempt,
                        RETRY_MAX_ATTEMPTS,
                        batch_id,
                        e,
                        backoff,
                    )
                    time.sleep(backoff)
                else:
                    logger.exception(
                        "  [FALHA FINAL] Salvamento de embeddings do batch %d esgotado após "
                        "%d tentativas: %s",
                        batch_id,
                        RETRY_MAX_ATTEMPTS,
                        e,
                    )
                    logger.exception(
                        "  [TRACEBACK] batch=%d: %s",
                        batch_id,
                        _format_exception(e),
                    )

        # Registra erro estruturado
        self.batch_errors.append(
            BatchErrorRecord(
                batch_id=batch_id,
                batch_size=len(docs_in_batch),
                phase="embedding_save",
                error_type=type(last_exception).__name__
                if last_exception
                else "Unknown",
                error_message=str(last_exception)
                if last_exception
                else "Unknown error",
                traceback=_format_exception(last_exception) if last_exception else "",
                timestamp=_now_iso(),
                retries_attempted=RETRY_MAX_ATTEMPTS,
                documents_affected=docs_in_batch,
                final_status="failed",
            )
        )
        return 0

    # ------------------------------------------------------------------
    # Execução Principal
    # ------------------------------------------------------------------

    def run(
        self,
        dry_run: bool = False,
        with_embeddings: bool = True,
        checkpoint: CheckpointManager | None = None,
    ) -> dict:
        """
        Executa a repopulação completa.

        Args:
            dry_run: Se True, apenas simula, sem escrever no Neo4j
            with_embeddings: Se True, gera embeddings de ementa
            checkpoint: CheckpointManager opcional para resume incremental
        """
        logger.info("=" * 60)
        logger.info("INICIANDO REPOPULAÇÃO: OpenSearch -> Neo4j (ementa + full_text)")
        logger.info(
            f"  Config: retry_max={RETRY_MAX_ATTEMPTS}, backoff_base={RETRY_BACKOFF_BASE}s"
        )
        logger.info("=" * 60)

        if dry_run:
            logger.info("MODO DRY-RUN: nenhuma alteração será feita no Neo4j")

        # Inicializa embedder se necessário
        if with_embeddings and not dry_run:
            self.embedder = OllamaEmbedderWrapper()

        # Reset do tracking de erros
        self.document_errors = []
        self.batch_errors = []
        self._batch_error_counter = 0

        # Fase 1: Agrupar chunks por idDocumento
        logger.info("Fase 1: Lendo chunks do OpenSearch e agrupando por idDocumento...")
        doc_chunks: dict[str, list[str]] = defaultdict(list)
        total_chunks = 0

        for doc_id, text in self.os_reader.scroll_all_chunks(1000):
            doc_chunks[doc_id].append(text)
            total_chunks += 1
            if total_chunks % 50000 == 0:
                logger.info(
                    f"  Lidos {total_chunks} chunks, {len(doc_chunks)} documentos..."
                )

        total_docs = len(doc_chunks)
        logger.info(
            f"Fase 1 concluída: {total_chunks} chunks de {total_docs} documentos únicos"
        )

        # Fase 2: Processar documentos e atualizar Neo4j
        logger.info("Fase 2: Processando documentos e atualizando Neo4j...")

        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

        stats = {
            "docs_processed": 0,
            "docs_succeeded": 0,
            "ementas_extracted": 0,
            "full_texts_built": 0,
            "neo4j_updated": 0,
            "neo4j_not_found": 0,
            "embeddings_generated": 0,
            "errors": 0,
            "retries_performed": 0,
            "retries_recovered": 0,
        }

        # Resume: calcular quantos docs ja foram processados
        skip_count = 0
        effective_checkpoint = checkpoint if checkpoint is not None else self.checkpoint
        if effective_checkpoint:
            last_doc = effective_checkpoint.load_last_doc_id()
            if last_doc:
                skip_count = effective_checkpoint.count_docs_before(last_doc)
                logger.info(
                    f"  ⏭️  Retomando de doc_id: {last_doc} ({skip_count} docs já processados)"
                )

        batch_ementas: list[tuple[str, str]] = []  # (idDocumento, ementa)
        EMBEDDING_BATCH_SIZE = 500
        batch_counter = 0

        try:
            with driver.session() as session:
                for doc_id, chunks in doc_chunks.items():
                    # Verificar se este doc_id ja foi processado (resume)
                    if effective_checkpoint and effective_checkpoint.is_doc_processed(
                        doc_id
                    ):
                        logger.debug(f"  ⏭️  Doc {doc_id} já processado - pulando...")
                        stats["docs_processed"] += 1
                        continue
                    try:
                        # Extrai ementa e full_text
                        ementa, full_text = build_document_texts(chunks)

                        if ementa:
                            stats["ementas_extracted"] += 1
                        if full_text:
                            stats["full_texts_built"] += 1

                        if dry_run:
                            stats["docs_processed"] += 1
                            stats["docs_succeeded"] += 1
                            if stats["docs_processed"] <= 3:
                                logger.info(f"  [DRY-RUN] idDocumento={doc_id}:")
                                logger.info(
                                    f"    ementa ({len(ementa)} chars): {ementa[:200]}..."
                                )
                                logger.info(
                                    f"    full_text ({len(full_text)} chars): {full_text[:200]}..."
                                )
                            continue

                        # Atualiza Neo4j com retry
                        update_success = self._retry_neo4j_update(
                            session, doc_id, ementa, full_text
                        )

                        if update_success:
                            stats["neo4j_updated"] += 1
                            stats["docs_succeeded"] += 1

                            # Salvar progresso para resume
                            if effective_checkpoint:
                                effective_checkpoint.save_doc_progress(doc_id)

                            # Acumula para batch de embeddings (SÓ se Neo4j foi atualizado)
                            if with_embeddings and ementa:
                                batch_ementas.append((doc_id, ementa))
                        else:
                            # Pode ser "not found" (documento não existe no Neo4j)
                            # ou falha após todos os retries
                            if (
                                self.document_errors
                                and self.document_errors[-1].doc_id == doc_id
                            ):
                                # Falhou com retry — já registrado
                                stats["errors"] += 1
                            else:
                                # Documento não encontrado no Neo4j
                                stats["neo4j_not_found"] += 1

                        # Processa batch de embeddings
                        if len(batch_ementas) >= EMBEDDING_BATCH_SIZE and self.embedder:
                            batch_counter += 1
                            emb_success = self._process_embedding_batch(
                                session, batch_counter, batch_ementas, stats
                            )
                            if not emb_success:
                                stats["embed_errors"] = stats.get("embed_errors", 0) + 1
                            batch_ementas = []

                        stats["docs_processed"] += 1

                        # Log de progresso
                        if stats["docs_processed"] % 1000 == 0:
                            progress_pct = 100 * stats["docs_processed"] / total_docs
                            logger.info(
                                f"  Progresso: {stats['docs_processed']}/{total_docs} "
                                f"({progress_pct:.1f}%) | "
                                f"OK: {stats['docs_succeeded']} | "
                                f"Not found: {stats['neo4j_not_found']} | "
                                f"Embeds: {stats['embeddings_generated']} | "
                                f"Errs: {stats['errors']}"
                            )

                    except Exception as e:
                        # Erro inesperado no processamento do documento
                        logger.exception(
                            "  [ERRO FATAL] Processamento do doc %s abortado: %s",
                            doc_id,
                            e,
                        )
                        logger.exception(
                            "  [TRACEBACK] doc=%s: %s", doc_id, _format_exception(e)
                        )
                        self.document_errors.append(
                            DocumentErrorRecord(
                                doc_id=doc_id,
                                batch_index=0,
                                phase="document_processing",
                                error_type=type(e).__name__,
                                error_message=str(e),
                                traceback=_format_exception(e),
                                timestamp=_now_iso(),
                                retries_attempted=0,
                                final_status="failed",
                            )
                        )
                        stats["errors"] += 1

                # Processa batch final de embeddings
                if batch_ementas and self.embedder:
                    batch_counter += 1
                    self._process_embedding_batch(
                        session, batch_counter, batch_ementas, stats
                    )

        finally:
            driver.close()

        # Relatório final detalhado
        self._print_final_report(stats, dry_run, total_docs)

        return stats

    def _process_embedding_batch(
        self,
        session,
        batch_id: int,
        batch: list[tuple[str, str]],
        stats: dict,
    ) -> bool:
        """
        Gera embeddings em batch e atualiza Neo4j atomicamente, com retry.

        Args:
            session: Sessão do Neo4j
            batch_id: Identificador do batch para tracking
            batch: Lista de (id_documento, ementa)
            stats: Dicionário de estatísticas

        Returns:
            True se o batch foi processado com sucesso, False caso contrário.
        """
        if not batch or not self.embedder:
            return False

        doc_ids = [doc_id for doc_id, _ in batch]
        ementas = [ementa for _, ementa in batch]

        logger.info(
            "  Batch %d: Gerando embeddings para %d ementas...", batch_id, len(ementas)
        )

        # Passo 1: Gerar embeddings com retry
        embeddings = self._retry_embedding_generation(batch_id, ementas, doc_ids)

        if embeddings is None:
            # Falha na geração de embeddings após todos os retries
            logger.error(
                "  Batch %d: DESCARTADO — falha na geração de embeddings após %d tentativas",
                batch_id,
                RETRY_MAX_ATTEMPTS,
            )
            # Registra cada documento do batch como afetado
            for doc_id in doc_ids:
                self.document_errors.append(
                    DocumentErrorRecord(
                        doc_id=doc_id,
                        batch_index=batch_id,
                        phase="embedding_generation",
                        error_type="BatchFailure",
                        error_message=f"Batch {batch_id} descartado: falha na geração de embeddings",
                        traceback="",
                        timestamp=_now_iso(),
                        retries_attempted=RETRY_MAX_ATTEMPTS,
                        final_status="failed",
                    )
                )
            stats["errors"] += len(doc_ids)
            return False

        # Passo 2: Salvar embeddings no Neo4j com retry e transação atômica
        saved_count = self._retry_embedding_save(session, batch_id, doc_ids, embeddings)

        if saved_count > 0:
            stats["embeddings_generated"] += saved_count
            logger.info(
                "  Batch %d: %d/%d embeddings salvos com sucesso",
                batch_id,
                saved_count,
                len(doc_ids),
            )
            return True
        if saved_count == 0 and all(emb is None for emb in embeddings):
            # Todos os embeddings eram None (textos vazios) — não é erro
            logger.info(
                "  Batch %d: Todos os %d documentos com ementa vazia — ignorado",
                batch_id,
                len(doc_ids),
            )
            return True
        # Falha no salvamento após todos os retries
        logger.error(
            "  Batch %d: DESCARTADO — falha ao salvar embeddings após %d tentativas",
            batch_id,
            RETRY_MAX_ATTEMPTS,
        )
        stats["errors"] += len(doc_ids)
        return False

    def _print_final_report(self, stats: dict, dry_run: bool, total_docs: int):
        """
        Imprime relatório final detalhado com todos os erros,
        retries e ações tomadas.
        """
        logger.info("=" * 60)
        logger.info("RELATÓRIO FINAL DA REPOPULAÇÃO")
        if dry_run:
            logger.info("(MODO DRY-RUN - nenhuma alteração foi feita)")
        logger.info("=" * 60)

        # Resumo principal
        logger.info("")
        logger.info("--- RESUMO DE PROGRESSO ---")
        logger.info(f"  Total de documentos:            {total_docs:>6}")
        logger.info(f"  Documentos processados:          {stats['docs_processed']:>6}")
        logger.info(f"  Documentos com sucesso:          {stats['docs_succeeded']:>6}")
        logger.info(
            f"  Ementas extraídas:               {stats['ementas_extracted']:>6}"
        )
        logger.info(
            f"  Full texts construídos:          {stats['full_texts_built']:>6}"
        )
        logger.info(f"  Neo4j atualizados:               {stats['neo4j_updated']:>6}")
        logger.info(f"  Não encontrados no Neo4j:        {stats['neo4j_not_found']:>6}")
        logger.info(
            f"  Embeddings gerados:              {stats['embeddings_generated']:>6}"
        )

        # Erros e Retries
        logger.info("")
        logger.info("--- TRATAMENTO DE ERROS ---")
        total_doc_errors = len(self.document_errors)
        total_batch_errors = len(self.batch_errors)
        logger.info(f"  Total de erros (stats):          {stats['errors']:>6}")
        logger.info(f"  Erros de documentos:              {total_doc_errors:>6}")
        logger.info(f"  Erros de batches:                 {total_batch_errors:>6}")

        # Contagem de recuperações (retries bem-sucedidos)
        recovered_docs = sum(
            1 for e in self.document_errors if e.final_status == "recovered"
        )
        failed_docs = sum(1 for e in self.document_errors if e.final_status == "failed")
        recovered_batches = sum(
            1 for e in self.batch_errors if e.final_status == "recovered"
        )
        failed_batches = sum(1 for e in self.batch_errors if e.final_status == "failed")
        logger.info(f"  Docs recuperados por retry:      {recovered_docs:>6}")
        logger.info(f"  Docs com falha definitiva:        {failed_docs:>6}")
        logger.info(f"  Batches recuperados por retry:    {recovered_batches:>6}")
        logger.info(f"  Batches com falha definitiva:     {failed_batches:>6}")

        # Lista de documentos com falha definitiva
        definitive_doc_failures = [
            e for e in self.document_errors if e.final_status == "failed"
        ]
        if definitive_doc_failures:
            logger.info("")
            logger.info("--- DOCUMENTOS COM FALHA DEFINITIVA ---")
            for i, err in enumerate(definitive_doc_failures[:50], 1):
                logger.info(
                    f"  {i:>3}. doc_id={err.doc_id} | fase={err.phase} | "
                    f"erro={err.error_type}: {err.error_message[:100]} | "
                    f"retries={err.retries_attempted} | ts={err.timestamp}"
                )
            if len(definitive_doc_failures) > 50:
                logger.info(
                    f"  ... e mais {len(definitive_doc_failures) - 50} documentos "
                    f"(consulte os logs acima para detalhes)"
                )

        # Lista de batches com falha definitiva
        definitive_batch_failures = [
            e for e in self.batch_errors if e.final_status == "failed"
        ]
        if definitive_batch_failures:
            logger.info("")
            logger.info("--- BATCHES COM FALHA DEFINITIVA ---")
            for i, err in enumerate(definitive_batch_failures, 1):
                docs_str = ", ".join(err.documents_affected[:5])
                if len(err.documents_affected) > 5:
                    docs_str += f" ... +{len(err.documents_affected) - 5} docs"
                logger.info(
                    f"  Batch {err.batch_id}: {err.batch_size} docs | "
                    f"fase={err.phase} | erro={err.error_type}: {err.error_message[:100]} | "
                    f"retries={err.retries_attempted} | ts={err.timestamp}"
                )
                logger.info(f"    Documentos afetados: [{docs_str}]")

        # Resumo final consolidado
        logger.info("")
        logger.info("--- RESUMO CONSOLIDADO ---")
        total_ok = stats["docs_succeeded"] + stats["neo4j_not_found"]
        total_failed = total_docs - total_ok
        if total_ok > 0 and total_docs > 0:
            success_rate = 100 * total_ok / total_docs
            logger.info(
                f"  Taxa de sucesso: {success_rate:.2f}% ({total_ok}/{total_docs})"
            )
        if total_failed > 0:
            logger.warning(f"  ⚠️  {total_failed} documentos falharam")
        if definitive_doc_failures:
            logger.warning(
                f"  ⚠️  {len(definitive_doc_failures)} documentos NÃO foram processados "
                f"devido a falhas definitivas"
            )
            logger.warning(
                "     Execute novamente com --check-only para verificar o estado atual"
            )

        logger.info("=" * 60)


# ============================================================================
# Main
# ============================================================================


def main():
    parser = argparse.ArgumentParser(
        description="Repopula ementa e full_text nas Normas do Neo4j a partir do OpenSearch"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Apenas simula, sem escrever no Neo4j"
    )
    parser.add_argument(
        "--no-embeddings", action="store_true", help="Não gera embeddings de ementa"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Tamanho do lote para processamento (padrão: 100)",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Executa apenas a verificação prévia, sem repopular",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=100,
        help="Tamanho da amostra para verificação por amostragem (padrao: 100)",
    )

    args = parser.parse_args()

    pipeline = RepopulatePipeline(batch_size=args.batch_size)

    # Sempre executa a verificacao previa primeiro
    check_result = pipeline.check(sample_size=args.sample_size)
    print(check_result.display())

    if args.check_only:
        logger.info("Modo --check-only: verificacao concluida, sem repopulacao.")
        return

    if check_result.synced:
        logger.info(
            "Verificacao indica que os nos estao sincronizados. "
            "Repopulacao nao necessaria."
        )
        print(
            "\nOs dados parecem estar sincronizados. "
            "Deseja executar a repopulacao mesmo assim? [s/N] "
        )
        try:
            resposta = input().strip().lower()
        except (EOFError, KeyboardInterrupt):
            resposta = "n"
        if resposta not in ("s", "sim", "y", "yes"):
            logger.info("Repopulacao cancelada pelo usuario.")
            return
        logger.info("Forcando repopulacao apesar da verificacao...")

    pipeline.run(dry_run=args.dry_run, with_embeddings=not args.no_embeddings)


if __name__ == "__main__":
    main()
