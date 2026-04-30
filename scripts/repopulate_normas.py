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

import os
import re
import sys
import argparse
import logging
import time
from typing import Dict, List, Tuple, Optional
from collections import defaultdict

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Carrega .env
try:
    from dotenv import load_dotenv
    load_dotenv()
    logger.info('.env carregado com sucesso')
except ImportError:
    logger.warning('python-dotenv nao instalado - usando variaveis de ambiente')

from src.constants import require_env

# ============================================================================
# Configurações
# ============================================================================

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')

OPENSEARCH_URI = os.getenv('OPENSEARCH_URI', 'https://localhost:9200')
OPENSEARCH_USER = os.getenv('OPENSEARCH_USER', 'admin')
OPENSEARCH_PASSWORD = require_env('OPENSEARCH_PASSWORD')
OPENSEARCH_INDEX = os.getenv('OPENSEARCH_INDEX', 'leg20')
OPENSEARCH_VERIFY_CERTS = os.getenv('OPENSEARCH_VERIFY_CERTS', 'true').lower() not in ('false', '0', 'no')

EMBEDDING_DIMENSION = int(os.getenv('EMBEDDING_DIMENSION', '1024'))

# ============================================================================
# Padrões para extração de ementa
# ============================================================================

# Marcadores que indicam o fim da ementa e início do conteúdo estruturado
EMENTA_END_MARKERS = [
    r'\n\s*(?:SUBSE[ÇC][ÃA]O|SE[ÇC][ÃA]O|CAP[ÍI]TULO|T[ÍI]TULO)\s+[IVXLC\d]+',
    r'\n\s*(?:SUBSE[ÇC][ÃA]O|SE[ÇC][ÃA]O|CAP[ÍI]TULO|T[ÍI]TULO)\b',
    r'\n\s*Art(?:igo|\.)?\s+\d+',
    r'\n\s*§\s*\d+',
]

# Compila regex
_EMENTA_END_RE = re.compile('|'.join(EMENTA_END_MARKERS), re.IGNORECASE)

# Cabeçalho comum que aparece em todo chunk (precisa ser removido para full_text)
# Ex: "RESOLUÇÃO UNESP Nº 09, DE 30 DE ABRIL DE 1982.\n\nAprova o Regimento..."
# Detectamos como: primeira linha (título) + "\n\n" + texto da ementa
_HEADER_PATTERN = re.compile(
    r'^([A-ZÀ-Ú][A-ZÀ-Ú\s]+(?:N[º°]\s*[\d.]+)?[.,]\s*DE\s+\d+\s*DE\s+[A-ZÀ-Ú]+\s*DE\s+\d{4}[.,]?)',
    re.IGNORECASE
)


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
        ementa_text = text[:match.start()].strip()
    else:
        # Se não encontrar marcador, pega o texto inteiro
        # (documentos pequenos podem não ter seções)
        ementa_text = text.strip()

    # Remove o título (primeira linha) se for muito parecido com cabeçalho
    # Mantém a ementa mais limpa
    lines = ementa_text.split('\n')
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
        ementa_text = '\n'.join(ementa_lines).strip()

    # Trunca se necessário
    if len(ementa_text) > max_length:
        ementa_text = ementa_text[:max_length].rsplit(' ', 1)[0] + '...'

    return ementa_text


def strip_common_header(text: str) -> Tuple[str, str]:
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
        header = text[:match.start()].strip()
        content = text[match.start():].strip()
        return header, content
    else:
        # Documento sem seções - retorna tudo como conteúdo
        return '', text.strip()


def build_document_texts(chunks: List[str]) -> Tuple[str, str]:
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
        return '', ''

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

    full_text = '\n\n'.join(sections)

    return ementa, full_text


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
            timeout=60
        )
        logger.info(f'Conectado ao OpenSearch: {uri}/{index}')

    def get_total_docs(self) -> int:
        """Retorna o total de documentos no índice."""
        result = self.client.count(index=self.index)
        return result['count']

    def scroll_all_chunks(self, batch_size: int = 1000):
        """
        Itera sobre todos os chunks usando PIT API.

        Yields:
            Tupla (idDocumento, text)
        """
        total_fetched = 0
        scroll_timeout = '5m'

        pit = self.client.create_pit(
            index=self.index,
            params={'keep_alive': scroll_timeout}
        )
        pit_id = pit['pit_id']

        search_after = None

        try:
            while True:
                query = {
                    'query': {'match_all': {}},
                    'size': batch_size,
                    'pit': {'id': pit_id, 'keep_alive': scroll_timeout},
                    'sort': [{'_doc': 'asc'}],
                    '_source': ['text', 'metadata.idDocumento']
                }

                if search_after:
                    query['search_after'] = search_after

                result = self.client.search(body=query)
                hits = result['hits']['hits']

                if not hits:
                    break

                for hit in hits:
                    total_fetched += 1
                    source = hit.get('_source', {})
                    doc_id = source.get('metadata', {}).get('idDocumento', '')
                    text = source.get('text', '')
                    if doc_id and text:
                        yield doc_id, text
                    search_after = hit.get('sort')

                # Renovar PIT
                try:
                    self.client.delete_pit(body={'pit_id': pit_id})
                except Exception:
                    pass
                pit = self.client.create_pit(
                    index=self.index,
                    params={'keep_alive': scroll_timeout}
                )
                pit_id = pit['pit_id']

        finally:
            try:
                self.client.delete_pit(body={'pit_id': pit_id})
            except Exception:
                pass

        logger.info(f'Scroll concluido - total de {total_fetched} chunks processados')


# ============================================================================
# Embedder (Ollama)
# ============================================================================

class OllamaEmbedderWrapper:
    """Wrapper para OllamaEmbedder com suporte a batch."""

    def __init__(self):
        from src.embedder import OllamaEmbedder
        self.embedder = OllamaEmbedder()
        self.dimension = self.embedder.dimension
        logger.info(f'Embedder Ollama inicializado: {self.embedder.model_name}, {self.dimension}d')

    def embed_batch(self, texts: List[str]) -> List[Optional[List[float]]]:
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
        except Exception as e:
            logger.error(f'Erro ao gerar embeddings: {e}')
            return [None] * len(texts)

        # Reconstrói lista com None para textos vazios
        result: List[Optional[List[float]]] = [None] * len(texts)
        for idx, emb in zip(valid_indices, embeddings):
            result[idx] = emb

        return result


# ============================================================================
# Pipeline de Repopulação
# ============================================================================

class RepopulatePipeline:
    """Pipeline para repopular ementa e full_text nas Normas."""

    def __init__(self, batch_size: int = 100):
        self.batch_size = batch_size
        self.os_reader = OpenSearchChunkReader(
            OPENSEARCH_URI, OPENSEARCH_USER, OPENSEARCH_PASSWORD, OPENSEARCH_INDEX
        )
        self.embedder = None  # lazy init

    def run(self, dry_run: bool = False, with_embeddings: bool = True):
        """
        Executa a repopulação completa.

        Args:
            dry_run: Se True, apenas simula, sem escrever no Neo4j
            with_embeddings: Se True, gera embeddings de ementa
        """
        logger.info('=' * 60)
        logger.info('INICIANDO REPOPULAÇÃO: OpenSearch -> Neo4j (ementa + full_text)')
        logger.info('=' * 60)

        if dry_run:
            logger.info('MODO DRY-RUN: nenhuma alteração será feita no Neo4j')

        # Inicializa embedder se necessário
        if with_embeddings and not dry_run:
            self.embedder = OllamaEmbedderWrapper()

        # Fase 1: Agrupar chunks por idDocumento
        logger.info('Fase 1: Lendo chunks do OpenSearch e agrupando por idDocumento...')
        doc_chunks: Dict[str, List[str]] = defaultdict(list)
        total_chunks = 0

        for doc_id, text in self.os_reader.scroll_all_chunks(1000):
            doc_chunks[doc_id].append(text)
            total_chunks += 1
            if total_chunks % 50000 == 0:
                logger.info(f'  Lidos {total_chunks} chunks, {len(doc_chunks)} documentos...')

        total_docs = len(doc_chunks)
        logger.info(f'Fase 1 concluída: {total_chunks} chunks de {total_docs} documentos únicos')

        # Fase 2: Processar documentos e atualizar Neo4j
        logger.info('Fase 2: Processando documentos e atualizando Neo4j...')

        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

        stats = {
            'docs_processed': 0,
            'ementas_extracted': 0,
            'full_texts_built': 0,
            'neo4j_updated': 0,
            'neo4j_not_found': 0,
            'embeddings_generated': 0,
            'errors': 0,
        }

        batch_ementas: List[Tuple[str, str]] = []  # (idDocumento, ementa)
        EMBEDDING_BATCH_SIZE = 500

        try:
            with driver.session() as session:
                for doc_id, chunks in doc_chunks.items():
                    try:
                        # Extrai ementa e full_text
                        ementa, full_text = build_document_texts(chunks)

                        if ementa:
                            stats['ementas_extracted'] += 1
                        if full_text:
                            stats['full_texts_built'] += 1

                        if dry_run:
                            stats['docs_processed'] += 1
                            if stats['docs_processed'] <= 3:
                                logger.info(f'  [DRY-RUN] idDocumento={doc_id}:')
                                logger.info(f'    ementa ({len(ementa)} chars): {ementa[:200]}...')
                                logger.info(f'    full_text ({len(full_text)} chars): {full_text[:200]}...')
                            continue

                        # Atualiza Neo4j
                        result = session.run('''
                            MATCH (n:Norma {id_documento: $id_documento})
                            SET n.ementa = $ementa,
                                n.full_text = $full_text
                            RETURN count(n) AS updated
                        ''', {
                            'id_documento': doc_id,
                            'ementa': ementa,
                            'full_text': full_text
                        })
                        record = result.single()
                        if record and record['updated'] > 0:
                            stats['neo4j_updated'] += 1
                        else:
                            stats['neo4j_not_found'] += 1

                        # Acumula para batch de embeddings
                        if with_embeddings and ementa:
                            batch_ementas.append((doc_id, ementa))

                        # Processa batch de embeddings
                        if len(batch_ementas) >= EMBEDDING_BATCH_SIZE and self.embedder:
                            self._process_embedding_batch(
                                session, batch_ementas, stats
                            )
                            batch_ementas = []

                        stats['docs_processed'] += 1

                        # Log de progresso
                        if stats['docs_processed'] % 1000 == 0:
                            progress_pct = 100 * stats['docs_processed'] / total_docs
                            logger.info(
                                f'  Progresso: {stats["docs_processed"]}/{total_docs} '
                                f'({progress_pct:.1f}%) | '
                                f'Updated: {stats["neo4j_updated"]} | '
                                f'Not found: {stats["neo4j_not_found"]} | '
                                f'Embeds: {stats["embeddings_generated"]}'
                            )

                    except Exception as e:
                        logger.error(f'Erro ao processar idDocumento={doc_id}: {e}')
                        stats['errors'] += 1

                # Processa batch final de embeddings
                if batch_ementas and self.embedder:
                    self._process_embedding_batch(
                        session, batch_ementas, stats
                    )

        finally:
            driver.close()

        # Resumo
        self._print_summary(stats, dry_run)

        return stats

    def _process_embedding_batch(self, session, batch: List[Tuple[str, str]], stats: dict):
        """
        Gera embeddings em batch e atualiza Neo4j.

        Args:
            session: Sessão do Neo4j
            batch: Lista de (id_documento, ementa)
            stats: Dicionário de estatísticas
        """
        if not batch or not self.embedder:
            return

        doc_ids = [doc_id for doc_id, _ in batch]
        ementas = [ementa for _, ementa in batch]

        logger.info(f'  Gerando embeddings para {len(ementas)} ementas...')

        embeddings = self.embedder.embed_batch(ementas)

        for doc_id, embedding in zip(doc_ids, embeddings):
            if embedding is None:
                continue
            try:
                session.run('''
                    MATCH (n:Norma {id_documento: $id_documento})
                    SET n.ementa_embedding = $embedding
                ''', {
                    'id_documento': doc_id,
                    'embedding': embedding
                })
                stats['embeddings_generated'] += 1
            except Exception as e:
                logger.error(f'Erro ao salvar embedding para {doc_id}: {e}')

    def _print_summary(self, stats: dict, dry_run: bool):
        """Imprime resumo da repopulação."""
        logger.info('=' * 60)
        logger.info('RESUMO DA REPOPULAÇÃO')
        if dry_run:
            logger.info('(MODO DRY-RUN - nenhuma alteração foi feita)')
        logger.info('=' * 60)
        logger.info(f'  Documentos processados: {stats["docs_processed"]}')
        logger.info(f'  Ementas extraídas: {stats["ementas_extracted"]}')
        logger.info(f'  Full texts construídos: {stats["full_texts_built"]}')
        logger.info(f'  Neo4j atualizados: {stats["neo4j_updated"]}')
        logger.info(f'  Não encontrados no Neo4j: {stats["neo4j_not_found"]}')
        logger.info(f'  Embeddings gerados: {stats["embeddings_generated"]}')
        logger.info(f'  Erros: {stats["errors"]}')
        logger.info('=' * 60)


# ============================================================================
# Main
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Repopula ementa e full_text nas Normas do Neo4j a partir do OpenSearch'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Apenas simula, sem escrever no Neo4j'
    )
    parser.add_argument(
        '--no-embeddings',
        action='store_true',
        help='Não gera embeddings de ementa'
    )
    parser.add_argument(
        '--batch-size',
        type=int,
        default=100,
        help='Tamanho do lote para processamento (padrão: 100)'
    )

    args = parser.parse_args()

    pipeline = RepopulatePipeline(batch_size=args.batch_size)
    pipeline.run(
        dry_run=args.dry_run,
        with_embeddings=not args.no_embeddings
    )


if __name__ == '__main__':
    main()
