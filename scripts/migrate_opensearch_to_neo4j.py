#!/usr/bin/env python3
r'''
Script de Migração: OpenSearch leg20 → Neo4j

Este script migra os dados do índice OpenSearch 'leg20' para o grafo Neo4j,
criando nós (Norma, Artigo, Chunk, Tema, Orgao) e seus relacionamentos.

Otimizações de performance:
    - Batch size padrão: 500 (era 50)
    - UNWIND para criação de chunks em batch (reduz overhead de transações)
    - Métricas de throughput: log a cada 1000 itens ou 30 segundos
    - Embeddings via OllamaEmbedder com cache LRU + startup probe

Uso:
    python migrate_opensearch_to_neo4j.py [--create-indexes-only] [--batch-size 500] [--with-embeddings]

Dependências:
    - neo4j>=5.0
    - opensearch-py>=2.0
    - sentence-transformers (para gerar embeddings)
    - python-dotenv

Configuração (.env):
    - NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
    - OPENSEARCH_URI, OPENSEARCH_USER, OPENSEARCH_PASSWORD, OPENSEARCH_INDEX
    - EMBEDDING_MODEL, EMBEDDING_DIMENSION (1024 para BAAI/bge-m3)
'''

import os
import sys
import re
import argparse
import logging
import time
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass, field

from src.constants import RELATION_WEIGHTS, require_env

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
    logger.warning('python-dotenv não instalado - usando variáveis de ambiente')

# ============================================================================
# Configurações
# ============================================================================

NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://127.0.0.1:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')

OPENSEARCH_URI = os.getenv('OPENSEARCH_URI', 'https://localhost:9200')
OPENSEARCH_USER = os.getenv('OPENSEARCH_USER', 'admin')
OPENSEARCH_PASSWORD = require_env('OPENSEARCH_PASSWORD')
OPENSEARCH_INDEX = os.getenv('OPENSEARCH_INDEX', 'leg20')
OPENSEARCH_VERIFY_CERTS = os.getenv('OPENSEARCH_VERIFY_CERTS', 'true').lower() not in ('false', '0', 'no')

EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'BAAI/bge-m3')
EMBEDDING_DIMENSION = int(os.getenv('EMBEDDING_DIMENSION', '1024'))

BATCH_SIZE = int(os.getenv('MIGRATION_BATCH_SIZE', '500'))  # Otimizado: era 50
CHUNK_SIZE = int(os.getenv('CHUNK_SIZE', '500'))  # caracteres por chunk

# Intervalos para métricas de throughput
THROUGHPUT_LOG_INTERVAL_ITEMS = 1000
THROUGHPUT_LOG_INTERVAL_SECONDS = 30


@dataclass
class MigrationStats:
    '''Estatísticas da migração'''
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

    def update(self, count: int) -> None:
        """Registra mais 'count' itens processados."""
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
            rate_recent = items_since_log / elapsed_since_log if elapsed_since_log > 0 else 0
            rate_overall = self.total_processed / elapsed_total if elapsed_total > 0 else 0
            logger.info(
                f'📊 Throughput: {self.total_processed} normas processadas | '
                f'{rate_recent:.1f} normas/s (recente) | '
                f'{rate_overall:.1f} normas/s (média geral) | '
                f'{elapsed_total:.0f}s decorridos'
            )
            self.last_log_time = now
            self.last_log_count = self.total_processed

    def summary(self) -> str:
        """Retorna resumo final do throughput."""
        elapsed = time.time() - self.start_time
        rate = self.total_processed / elapsed if elapsed > 0 else 0
        return (
            f'{self.total_processed} itens em {elapsed:.1f}s '
            f'({rate:.1f} itens/s)'
        )


# ============================================================================
# Classes de Migração
# ============================================================================

class OpenSearchClient:
    '''Cliente OpenSearch para extração de dados'''
    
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
        '''Retorna o total de documentos no índice'''
        result = self.client.count(index=self.index)
        return result['count']
    
    def scroll_all(self, batch_size: int = 100, scroll_timeout: str = '2m'):
        """
        Itera sobre todos os documentos usando Point-In-Time (PIT) API ou search_after.
        
        Yields:
            Documentos do OpenSearch (dict com _id e _source)
        """
        total_fetched = 0
        
        # Tenta usar Point-In-Time (PIT) API - forma moderna do OpenSearch
        try:
            pit = self.client.create_pit(
                index=self.index,
                params={'keep_alive': scroll_timeout}
            )
            pit_id = pit['pit_id']
            
            search_after = None
            
            # Controle de renovação do PIT - só renova quando próximo de expirar
            pit_created_at = time.time()
            pit_ttl_seconds = 110  # 2min keep_alive, renova com ~10s de margem
            
            while True:
                query = {
                    'query': {'match_all': {}},
                    'size': batch_size,
                    'pit': {'id': pit_id, 'keep_alive': scroll_timeout},
                    'sort': [{'_doc': 'asc'}]
                }
                
                if search_after:
                    query['search_after'] = search_after
                
                result = self.client.search(body=query)
                hits = result['hits']['hits']
                
                if not hits:
                    break
                
                for hit in hits:
                    total_fetched += 1
                    yield hit
                    search_after = hit.get('sort')
                
                # Só renova PIT quando estiver próximo de expirar (evita 2 API calls/batch)
                elapsed_since_pit = time.time() - pit_created_at
                if elapsed_since_pit > pit_ttl_seconds:
                    try:
                        self.client.delete_pit(body={'pit_id': pit_id})
                    except Exception:
                        pass
                    pit = self.client.create_pit(
                        index=self.index,
                        params={'keep_alive': scroll_timeout}
                    )
                    pit_id = pit['pit_id']
                    pit_created_at = time.time()
            
            # Fechar PIT
            try:
                self.client.delete_pit(body={'pit_id': pit_id})
            except Exception:
                pass
                
            logger.info(f'Scroll concluido - total de {total_fetched} documentos processados')
            return
            
        except Exception as e:
            logger.warning(f'PIT API nao disponivel: {e}. Tentando search_after...')
        
        # Fallback: search_after com sort
        query = {'query': {'match_all': {}}, 'size': batch_size, 'sort': [{'_doc': 'asc'}]}
        
        result = self.client.search(index=self.index, body=query)
        hits = result['hits']['hits']
        
        if not hits:
            logger.info('Nenhum documento encontrado')
            return
        
        # Verifica se _scroll_id existe
        if '_scroll_id' in result:
            scroll_id = result['_scroll_id']
            while hits:
                for hit in hits:
                    total_fetched += 1
                    yield hit
                
                result = self.client.scroll(body={'scroll_id': scroll_id, 'scroll': scroll_timeout})
                if '_scroll_id' not in result:
                    break
                scroll_id = result['_scroll_id']
                hits = result['hits']['hits']
            
            try:
                self.client.clear_scroll(scroll_id=scroll_id)
            except Exception:
                pass
        else:
            # search_after sem scroll_id
            sort_values = None
            while hits:
                for hit in hits:
                    total_fetched += 1
                    yield hit
                    sort_values = hit.get('sort')
                
                query = {
                    'query': {'match_all': {}},
                    'size': batch_size,
                    'search_after': sort_values,
                    'sort': [{'_doc': 'asc'}]
                }
                result = self.client.search(index=self.index, body=query)
                hits = result['hits']['hits']
        
        logger.info(f'Scroll concluido - total de {total_fetched} documentos processados')



class Neo4jWriter:
    '''Writer para inserção de dados no Neo4j'''
    
    def __init__(self, uri: str, user: str, password: str):
        from neo4j import GraphDatabase
        from urllib.parse import urlparse
        
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        driver_type = type(self.driver).__name__
        scheme = urlparse(uri).scheme if '://' in uri else 'desconhecido'
        
        logger.info(f'Conectado ao Neo4j: {uri}')
        logger.info(f'  Driver: {driver_type} | Esquema: {scheme}')
        
        if scheme.endswith('+s'):
            logger.warning('  ⚠️  Esquema com SSL (+s) detectado. Se houver erro "Unable to retrieve '
                           'routing information", troque para bolt:// ou neo4j:// (sem +s).')
    
    def close(self):
        '''Fecha a conexão'''
        self.driver.close()
    
    def create_indexes(self, vector_dimension: int = 1024):
        '''
        Cria todos os índices necessários conforme graph-schema.md.
        
        Args:
            vector_dimension: Dimensão dos embeddings (1024 para BAAI/bge-m3)
        '''
        logger.info('Criando índices no Neo4j...')
        
        indexes = [
            # Índices de propriedade B-tree
            ('norma_id_norma', 'Norma', 'id_norma'),
            ('norma_tipo', 'Norma', 'tipo'),
            ('norma_data', 'Norma', 'data'),
            ('norma_data_range', 'Norma', 'data'),
            ('norma_orgao', 'Norma', 'orgao'),
            ('norma_ano', 'Norma', 'ano'),
            ('artigo_numero', 'Artigo', 'numero'),
            ('artigo_norma_id', 'Artigo', 'norma_id'),
            ('tema_nome', 'Tema', 'nome'),
            ('tema_categoria', 'Tema', 'categoria'),
            ('orgao_nome', 'Orgao', 'nome'),
            ('orgao_sigla', 'Orgao', 'sigla'),
            ('orgao_tipo', 'Orgao', 'tipo'),
            ('orgao_nivel', 'Orgao', 'nivel'),
            ('chunk_id', 'Chunk', 'id'),
            ('chunk_norma_id', 'Chunk', 'norma_id'),
            ('chunk_split', 'Chunk', 'split'),
            ('chunk_created_at', 'Chunk', 'created_at'),
            # Conceito - Tarefa 3.1
            ('conceito_nome', 'Conceito', 'nome'),
            ('conceito_categoria', 'Conceito', 'categoria'),
        ]
        
        with self.driver.session() as session:
            # Remove constraint antiga de Artigo (apenas numero) - migração para composite key
            try:
                session.run("DROP CONSTRAINT artigo_numero_unique IF EXISTS")
                logger.info('  🔄 Constraint antigo artigo_numero_unique removido')
            except Exception:
                pass  # Nunca existiu, OK
            
            # Cria constraint composto: Artigo único por (numero, norma_id)
            try:
                session.run("""
                    CREATE CONSTRAINT artigo_numero_norma_unique IF NOT EXISTS
                    FOR (n:Artigo) REQUIRE (n.numero, n.norma_id) IS UNIQUE
                """)
                logger.info('  ✅ Constraint composto: artigo_numero_norma_unique')
            except Exception as e:
                if 'already exists' in str(e).lower():
                    logger.info('  ℹ️  Constraint composto artigo_numero_norma_unique já existe')
                else:
                    logger.error(f'  ❌ Erro constraint composto: {e}')

            # Cria índices de propriedade
            for idx_name, label, prop in indexes:
                try:
                    session.run(f'CREATE INDEX {idx_name} FOR (n:{label}) ON (n.{prop})')  # type: ignore[arg-type]
                    logger.info(f'  ✅ Índice criado: {idx_name}')
                except Exception as e:
                    if 'already exists' in str(e).lower():
                        logger.info(f'  ℹ️  Índice já existe: {idx_name}')
                    else:
                        logger.error(f'  ❌ Erro ao criar {idx_name}: {e}')
            
            # Cria índice vetorial para chunks
            try:
                session.run(f'''
                    CREATE VECTOR INDEX chunk_embedding_index IF NOT EXISTS
                    FOR (n:Chunk) ON (n.embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                ''')  # type: ignore[arg-type]
                logger.info('  ✅ Índice vetorial chunk_embedding_index criado')
            except Exception as e:
                if 'already exists' in str(e).lower():
                    logger.info('  ℹ️  Índice vetorial chunk_embedding_index já existe')
                else:
                    logger.error(f'  ❌ Erro ao criar índice vetorial: {e}')
            
            # Cria índice vetorial para temas
            try:
                session.run(f'''
                    CREATE VECTOR INDEX tema_embedding_index IF NOT EXISTS
                    FOR (n:Tema) ON (n.embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                ''')  # type: ignore[arg-type]
                logger.info('  ✅ Índice vetorial tema_embedding_index criado')
            except Exception as e:
                if 'already exists' in str(e).lower():
                    logger.info('  ℹ️  Índice vetorial tema_embedding_index já existe')
                else:
                    logger.error(f'  ❌ Erro ao criar índice vetorial para temas: {e}')
            
            # Cria índice vetorial para ementa_embedding (Norma)
            try:
                session.run(f'''
                    CREATE VECTOR INDEX norma_ementa_embedding_index IF NOT EXISTS
                    FOR (n:Norma) ON (n.ementa_embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                ''')  # type: ignore[arg-type]
                logger.info('  ✅ Índice vetorial norma_ementa_embedding_index criado')
            except Exception as e:
                if 'already exists' in str(e).lower():
                    logger.info('  ℹ️  Índice vetorial norma_ementa_embedding_index já existe')
                else:
                    logger.error(f'  ❌ Erro ao criar índice vetorial para ementa_embedding: {e}')
            
            # Cria índice vetorial para Conceito - Tarefa 3.1
            try:
                session.run(f'''
                    CREATE VECTOR INDEX conceito_embedding_index IF NOT EXISTS
                    FOR (n:Conceito) ON (n.embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {vector_dimension},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                ''')  # type: ignore[arg-type]
                logger.info('  ✅ Índice vetorial conceito_embedding_index criado')
            except Exception as e:
                if 'already exists' in str(e).lower():
                    logger.info('  ℹ️  Índice vetorial conceito_embedding_index já existe')
                else:
                    logger.error(f'  ❌ Erro ao criar índice vetorial para Conceito: {e}')
            
            # Cria índices full-text para busca textual eficiente
            fulltext_indexes = [
                ('norma_ementa_fulltext', 'Norma', ['n.ementa', 'n.full_text']),
                ('tema_nome_fulltext', 'Tema', ['n.nome', 'n.descricao']),
                ('conceito_fulltext', 'Conceito', ['n.nome', 'n.definicao']),
                ('orgao_fulltext', 'Orgao', ['n.nome', 'n.sigla']),
            ]
            
            for idx_name, label, props in fulltext_indexes:
                try:
                    props_str = ', '.join(props)
                    session.run(f'CREATE FULLTEXT INDEX {idx_name} IF NOT EXISTS FOR (n:{label}) ON EACH [{props_str}]')  # type: ignore[arg-type]
                    logger.info(f'  ✅ Índice full-text criado: {idx_name}')
                except Exception as e:
                    if 'already exists' in str(e).lower():
                        logger.info(f'  ℹ️  Índice full-text já existe: {idx_name}')
                    else:
                        logger.error(f'  ❌ Erro ao criar {idx_name}: {e}')
        
        logger.info('Índices criados com sucesso!')
    
    def write_norma(self, norma_data: Dict, stats: MigrationStats):
        '''
        Escreve uma norma e seus componentes derivados no grafo.
        
        Args:
            norma_data: Dados da norma (id_norma, tipo, data, orgao, ementa, texto, etc.)
            stats: Objeto para coleta de estatísticas
        '''
        with self.driver.session() as session:
            try:
                id_norma = norma_data.get('id_norma')
                tipo = norma_data.get('tipo', 'Norma')
                data = norma_data.get('data')
                orgao = norma_data.get('orgao', 'UNESP')
                ementa = norma_data.get('ementa', '')
                texto = norma_data.get('text', '')
                
                # Extrair ano do ID ou da data
                ano = norma_data.get('ano')
                if not ano and id_norma:
                    match = re.search(r'/(\\d{4})$', id_norma)
                    if match:
                        ano = int(match.group(1))
                
                # Extrair número
                numero = norma_data.get('numero')
                if not numero and id_norma:
                    match = re.search(r'^(\n[\"•\"]+)/', id_norma)
                    if match:
                        numero = match.group(1)
                
                # Criar nó Norma
                session.run('''
                    MERGE (n:Norma {id_norma: $id_norma})
                    SET n.tipo = $tipo,
                        n.data = CASE WHEN $data IS NOT NULL THEN datetime($data) ELSE NULL END,
                        n.orgao = $orgao,
                        n.ementa = $ementa,
                        n.full_text = $texto,
                        n.numero = $numero,
                        n.ano = $ano,
                        n.ementa_embedding = $ementa_embedding,
                        n.created_at = datetime()
                ''', {
                    'id_norma': id_norma,
                    'tipo': tipo,
                    'data': data,
                    'orgao': orgao,
                    'ementa': ementa,
                    'texto': texto,
                    'numero': numero,
                    'ano': ano,
                    'ementa_embedding': norma_data.get('ementa_embedding')
                })
                stats.normas_created += 1
                
                # Criar nós Artigo via UNWIND (batch insert otimizado)
                artigos = self._extract_artigos(texto)
                if artigos:
                    artigo_rows = []
                    for art_num, art_data in artigos.items():
                        artigo_rows.append({
                            'numero': art_num,
                            'texto': art_data.get('texto'),
                            'titulo': art_data.get('titulo'),
                            'incisos': art_data.get('incisos'),
                            'alineas': art_data.get('alineas'),
                        })
                    
                    session.run('''
                        MATCH (n:Norma {id_norma: $norma_id})
                        UNWIND $rows AS row
                        MERGE (a:Artigo {numero: row.numero, norma_id: $norma_id})
                        SET a.texto = row.texto,
                            a.titulo = row.titulo,
                            a.incisos = row.incisos,
                            a.alineas = row.alineas
                        MERGE (n)-[:HAS_ARTIGO]->(a)
                    ''', {
                        'norma_id': id_norma,
                        'rows': artigo_rows,
                    })
                    stats.artigos_created += len(artigos)
                
                # Criar chunks via UNWIND (batch insert otimizado) + NEXT_CHUNK no mesmo batch
                chunks = self._split_into_chunks(texto, CHUNK_SIZE)
                if chunks:
                    embedding = norma_data.get('vector')
                    chunk_rows = []
                    for i, chunk_text in enumerate(chunks):
                        chunk_rows.append({
                            'chunk_id': f'{id_norma}-chunk-{i:04d}',
                            'content': chunk_text,
                            'embedding': embedding if embedding else None,
                            'split': i,
                            'chunk_type': 'paragraph',
                            'norma_id': id_norma,
                        })

                    session.run('''
                        MATCH (n:Norma {id_norma: $norma_id})
                        UNWIND $rows AS row
                        MERGE (c:Chunk {id: row.chunk_id})
                        SET c.content = row.content,
                            c.embedding = row.embedding,
                            c.split = row.split,
                            c.chunk_type = row.chunk_type,
                            c.norma_id = row.norma_id
                        MERGE (c)-[:BELONGS_TO]->(n)
                    ''', {
                        'norma_id': id_norma,
                        'rows': chunk_rows,
                    })
                    stats.chunks_created += len(chunks)

                    # Criar relacionamentos NEXT_CHUNK entre chunks consecutivos
                    # (query separada porque MERGE + UNWIND não garante ordem dos nós)
                    if len(chunks) > 1:
                        result = session.run('''
                            MATCH (c:Chunk {norma_id: $norma_id})
                            WITH c ORDER BY c.split
                            WITH collect(c) AS chunks
                            UNWIND range(0, size(chunks)-2) AS i
                            WITH chunks[i] AS a, chunks[i+1] AS b
                            CREATE (a)-[:NEXT_CHUNK {weight: $weight}]->(b)
                            RETURN count(*) AS relationships_created
                        ''', {'norma_id': id_norma, 'weight': RELATION_WEIGHTS["NEXT_CHUNK"]})
                        record = result.single()
                        next_chunk_count = record['relationships_created'] if record else 0
                        stats.relationships_created += next_chunk_count
                        logger.debug(f'Criados {next_chunk_count} relacionamentos NEXT_CHUNK para norma {id_norma}')
                
                # Criar relacionamentos REGULAMENTA com Temas via UNWIND (batch insert otimizado)
                temas = self._extract_temas(ementa + ' ' + texto)
                if temas:
                    tema_rows = []
                    for tema in temas:
                        tema_data = norma_data.get('temas_data', {}).get(tema, {})
                        tema_rows.append({
                            'nome': tema,
                            'descricao': tema_data.get('descricao', f'Normas relacionadas a {tema}'),
                            'categoria': tema_data.get('categoria', 'administrativo'),
                            'embedding': tema_data.get('embedding'),
                        })
                    
                    session.run('''
                        MATCH (n:Norma {id_norma: $norma_id})
                        UNWIND $rows AS row
                        MERGE (t:Tema {nome: row.nome})
                        SET t.descricao = row.descricao,
                            t.categoria = row.categoria,
                            t.embedding = row.embedding
                        MERGE (n)-[:REGULAMENTA]->(t)
                    ''', {
                        'norma_id': id_norma,
                        'rows': tema_rows,
                    })
                    stats.temas_created += len(temas)
                
                # Criar relacionamento APLICA_A com Órgão
                # Extrair sigla do nome (primeiras letras maiúsculas)
                sigla = ''.join([w[0] for w in orgao.split() if w and w[0].isupper()]) if orgao else None
                
                session.run('''
                    MATCH (n:Norma {id_norma: $norma_id})
                    MERGE (o:Orgao {nome: $orgao})
                    SET o.sigla = $sigla,
                        o.tipo = $tipo,
                        o.nivel = $nivel
                    MERGE (n)-[:APLICA_A]->(o)
                ''', {
                    'norma_id': id_norma,
                    'orgao': orgao,
                    'sigla': sigla,
                    'tipo': None,
                    'nivel': None
                })
                stats.orgaos_created += 1
                stats.relationships_created += 1
                
            except Exception as e:
                logger.error('Erro ao escrever norma {}: {}'.format(norma_data.get('id_norma'), e))
                stats.errors += 1
    
    def write_batch(self, docs: List[Dict], stats: MigrationStats):
        '''
        Escreve um lote de documentos.
        
        Args:
            docs: Lista de documentos do OpenSearch
            stats: Estatísticas da migração
        '''
        for doc in docs:
            norma_data = doc.get('_source', {})
            norma_data['_id'] = doc.get('_id')
            
            # Se não tiver id_norma, usar _id
            if not norma_data.get('id_norma'):
                norma_data['id_norma'] = doc.get('_id')
            
            self.write_norma(norma_data, stats)
        
        stats.batches_processed += 1
    
    @staticmethod
    def _extract_artigos(texto: str) -> Dict[str, Dict]:
        '''
        Extrai artigos do texto da norma.
        
        Args:
            texto: Texto completo da norma
            
        Returns:
            Dict mapping número do artigo -> {texto, titulo, incisos, alineas}
        '''
        artigos = {}
        
        current_article = None
        current_text = []
        current_titulo = None
        current_incisos = []
        current_alineas = []
        
        for line in texto.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            # Verifica se é um novo artigo
            art_match = re.match(r'Art(?:\\.?|igo)\s+(\d+|[IVXLC]+)[º]?(?:\.\s+|-?\s*)(.*)', line, re.IGNORECASE)
            par_match = re.match(r'§\s*(\d+|[IVXLC]+)[º]?', line)
            
            if art_match or par_match:
                # Salva artigo anterior
                if current_article is not None:
                    artigos[current_article] = {
                        'texto': ' '.join(current_text).strip(),
                        'titulo': current_titulo,
                        'incisos': current_incisos if current_incisos else None,
                        'alineas': current_alineas if current_alineas else None
                    }
                    current_text = []
                    current_titulo = None
                    current_incisos = []
                    current_alineas = []
                
                if art_match:
                    current_article = art_match.group(1)
                elif par_match:
                    current_article = f'§{par_match.group(1)}'
                else:
                    current_article = None  # não deve acontecer, mas satisfaz o verificador de tipo
                
                # Extrai título se houver (após o número e " - ")
                if art_match and art_match.group(2):
                    full_content = art_match.group(2)
                    if ' - ' in full_content:
                        parts = full_content.split(' - ', 1)
                        current_titulo = parts[0].strip()
                        current_text.append(parts[1])
                    else:
                        current_text.append(full_content)
            elif current_article is not None:
                # Verifica se é inciso (I, II, III, 1, 2, 3, etc. no início)
                inciso_match = re.match(r'^(I{1,3}|IV|V|VI|[1-9])[º]?\s+[–\-–]\s+(.+)', line)
                alinea_match = re.match(r'^[a-z][\.\)]\s+(.+)', line)
                
                if inciso_match:
                    current_incisos.append(inciso_match.group(2))
                elif alinea_match:
                    current_alineas.append(alinea_match.group(1))
                else:
                    current_text.append(line)
        
        # Salva último artigo
        if current_article is not None and current_text:
            artigos[current_article] = {
                'texto': ' '.join(current_text).strip(),
                'titulo': current_titulo,
                'incisos': current_incisos if current_incisos else None,
                'alineas': current_alineas if current_alineas else None
            }
        
        return artigos
    
    @staticmethod
    def _split_into_chunks(texto: str, chunk_size: int = 500) -> List[str]:
        '''
        Divide texto em chunks de tamanho fixo.
        
        Args:
            texto: Texto a dividir
            chunk_size: Tamanho máximo de cada chunk (em caracteres)
            
        Returns:
            Lista de chunks
        '''
        if not texto or len(texto) == 0:
            return []
        
        chunks = []
        
        # Dividir por parágrafos primeiro
        paragraphs = re.split(r'\n\n+', texto)
        current_chunk = ''
        
        for para in paragraphs:
            if len(current_chunk) + len(para) + 2 <= chunk_size:
                current_chunk += para + '\n\n'
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                
                # Se o parágrafo é maior que o chunk_size, dividir por sentenças
                if len(para) > chunk_size:
                    sentences = re.split(r'(?<=[.!?])\n?\n?', para)
                    current_chunk = ''
                    for sent in sentences:
                        if len(current_chunk) + len(sent) + 1 <= chunk_size:
                            current_chunk += sent + ' '
                        else:
                            if current_chunk:
                                chunks.append(current_chunk.strip())
                            current_chunk = sent + ' '
                else:
                    current_chunk = para + '\n\n'
        
        if current_chunk.strip():
            chunks.append(current_chunk.strip())
        
        return chunks if chunks else [texto[:chunk_size]]
    
    @staticmethod
    def _extract_temas(texto: str) -> List[str]:
        '''
        Extrai temas do texto usando palavras-chave comuns.
        
        Args:
            texto: Texto para extrair temas
            
        Returns:
            Lista de temas encontrados
        '''
        temas_encontrados = []
        
        # Mapeamento de termos para temas canonicalizados
        theme_mappings = {
            'pós-graduação': ['pós-graduação', 'pos-graduacao', 'posgraduacao', 'pós grad'],
            'graduação': ['graduação', 'graduacao', 'gradua', 'ensino superior'],
            'extensão': ['extensão', 'extensao', 'extensão universitária'],
            'pesquisa': ['pesquisa', 'investigação', 'iniciação científica'],
            'estágio': ['estágio', 'estagio', 'estagiário'],
            'docência': ['docência', 'docencia', 'ensino', 'professor'],
            'administração': ['administração', 'administração pública', 'gestão'],
            'orçamento': ['orçamento', 'financeiro', 'recursos'],
            'licenciamento': ['licenciamento', 'credenciamento', 'autorização'],
            'biblioteca': ['biblioteca', 'acervo', 'informação'],
            'transparência': ['transparência', 'acesso à informação', ' accountability'],
            'sustentabilidade': ['sustentabilidade', 'meio ambiente', 'ambiental'],
            'saúde': ['saúde', 'assistência', 'médico'],
            'tecnologia': ['tecnologia', 'informática', 'digital'],
            'inovação': ['inovação', 'inovacao', 'inovação tecnológica'],
            'concurso': ['concurso', 'seleção', 'contratação'],
            'bolsa': ['bolsa', 'auxílio', 'assistência estudantil'],
            'matrícula': ['matrícula', 'matricula', 'inscrição'],
            'trancamento': ['trancamento', 'cancelamento', 'abandono'],
            'transferência': ['transferência', 'transferencia', 'mudança de curso'],
            'colação': ['colação', 'formatura', 'conclusão'],
        }
        
        texto_lower = texto.lower()
        
        for tema_canonical, variations in theme_mappings.items():
            for variation in variations:
                if variation in texto_lower:
                    if tema_canonical not in temas_encontrados:
                        temas_encontrados.append(tema_canonical)
                    break
        
        return temas_encontrados


class Embedder:
    '''Wrapper para geração de embeddings usando OllamaEmbedder com cache + paralelismo'''
    
    def __init__(self, model_name: str = EMBEDDING_MODEL, dimension: int = EMBEDDING_DIMENSION):
        self.model_name = model_name
        self.dimension = dimension
        
        try:
            from src.embedder import OllamaEmbedder
            logger.info(f'Carregando modelo de embedding: {model_name}')
            self.model = OllamaEmbedder(model_name=model_name)
            logger.info(f'  Embedder carregado ({self.model.dimension} dimensões)')
        except ImportError as e:
            logger.error(f'Erro ao carregar OllamaEmbedder: {e}')
            self.model = None
    
    def encode(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        '''
        Gera embeddings para uma lista de textos.
        Usa OllamaEmbedder.embed_batch que tem cache LRU + paralelismo.
        
        Args:
            texts: Lista de textos
            batch_size: Ignorado (OllamaEmbedder gerencia internamente)
            
        Returns:
            Lista de vetores de embedding
        '''
        if self.model is None:
            logger.error('Modelo de embedding não disponível')
            return [[0.0] * self.dimension for _ in texts]
        
        try:
            embeddings = self.model.embed(texts)
            return embeddings
        except Exception as e:
            logger.error(f'Erro ao gerar embeddings: {e}')
            return [[0.0] * self.dimension for _ in texts]
    
    def encode_single(self, text: str) -> List[float]:
        '''Gera embedding para um único texto'''
        return self.encode([text])[0]


# ============================================================================
# Pipeline de Migração
# ============================================================================

class MigrationPipeline:
    '''Pipeline principal de migração OpenSearch → Neo4j'''
    
    def __init__(
        self,
        os_uri: str,
        os_user: str,
        os_password: str,
        os_index: str,
        neo4j_uri: str,
        neo4j_user: str,
        neo4j_password: str,
        batch_size: int = BATCH_SIZE
    ):
        self.os_client = OpenSearchClient(os_uri, os_user, os_password, os_index)
        self.neo4j_writer = Neo4jWriter(neo4j_uri, neo4j_user, neo4j_password)
        self.batch_size = batch_size
        self.stats = MigrationStats()
        self.embedder = None  # Lazy loading
        self.throughput = ThroughputTracker()
    
    def run(self, create_indexes: bool = True, use_embeddings: bool = False):
        '''
        Executa a migração completa.
        
        Args:
            create_indexes: Se True, cria os índices no Neo4j antes da migração
            use_embeddings: Se True, usa embeddings do OpenSearch (se disponíveis)
        '''
        logger.info('=' * 60)
        logger.info('INICIANDO MIGRAÇÃO: OpenSearch → Neo4j')
        logger.info(f'  Batch size: {self.batch_size} | Embeddings: {use_embeddings}')
        logger.info('=' * 60)
        
        # Criar índices
        if create_indexes:
            self.neo4j_writer.create_indexes(EMBEDDING_DIMENSION)
        
        # Total de documentos
        total_docs = self.os_client.get_total_docs()
        logger.info(f'Documentos a migrar: {total_docs}')
        
        # Inicializar embedder se necessário
        if use_embeddings:
            self.embedder = Embedder()
        
        # Migração em lotes
        batch = []
        
        for i, doc in enumerate(self.os_client.scroll_all(self.batch_size)):
            # Adicionar dados do OpenSearch
            doc_data = {
                '_id': doc['_id'],
                '_source': doc.get('_source', {})
            }
            
            # Se não tem id_norma, usar _id
            if not doc_data['_source'].get('id_norma'):
                doc_data['_source']['id_norma'] = doc['_id']
            
            batch.append(doc_data)
            
            # Processar lote
            if len(batch) >= self.batch_size:
                self._process_batch(batch, use_embeddings)
                batch = []
                
                # Log de progresso
                processed = min((i + 1), total_docs)
                pct = 100 * processed / total_docs if total_docs > 0 else 0
                logger.info(f'Progresso: {processed}/{total_docs} ({pct:.1f}%)')
        
        # Processar lote final
        if batch:
            self._process_batch(batch, use_embeddings)
        
        # Resumo
        self._print_summary()
        
        # Fechar conexões
        self.neo4j_writer.close()
        
        logger.info('Migração concluída!')
        return self.stats
    
    def _process_batch(self, batch: List[Dict], use_embeddings: bool):
        '''Processa um lote de documentos com geração de embeddings em batch'''
        
        # =====================================================================
        # Fase 1: Coletar todos os textos que precisam de embedding
        # =====================================================================
        textos_para_embed = []
        ementas_para_embed = []
        temas_para_embed = []
        doc_text_indices = []
        doc_ementa_indices = []
        doc_tema_indices = []
        # Cache da extração de temas para evitar chamada duplicada (Fase 4)
        doc_temas_cache: Dict[int, List[str]] = {}
        
        if use_embeddings and self.embedder:
            for i, doc in enumerate(batch):
                norma_data = doc['_source']
                
                # Embedding do texto (se não tiver do OpenSearch)
                if not norma_data.get('vector') and norma_data.get('text'):
                    textos_para_embed.append(norma_data['text'][:1000])
                    doc_text_indices.append(i)
                
                # Embedding da ementa
                if not norma_data.get('ementa_embedding') and norma_data.get('ementa'):
                    ementas_para_embed.append(norma_data['ementa'][:500])
                    doc_ementa_indices.append(i)
                
                # Embedding dos temas - cache do resultado para reuso na Fase 4
                temas_text = self.neo4j_writer._extract_temas(
                    norma_data.get('ementa', '') + ' ' + norma_data.get('text', '')
                )
                doc_temas_cache[i] = temas_text
                for tema in temas_text:
                    temas_para_embed.append(tema)
                    doc_tema_indices.append(i)
        
        # =====================================================================
        # Fase 2: Gerar todos os embeddings em um único batch
        # =====================================================================
        texto_embeddings = []
        ementa_embeddings = []
        tema_embeddings = []
        
        if self.embedder and textos_para_embed:
            try:
                texto_embeddings = self.embedder.encode(textos_para_embed)
            except Exception as e:
                logger.error(f'Erro ao gerar embeddings de texto: {e}')
                texto_embeddings = [None] * len(textos_para_embed)
        
        if self.embedder and ementas_para_embed:
            try:
                ementa_embeddings = self.embedder.encode(ementas_para_embed)
            except Exception as e:
                logger.error(f'Erro ao gerar embeddings de ementa: {e}')
                ementa_embeddings = [None] * len(ementas_para_embed)
        
        if self.embedder and temas_para_embed:
            try:
                tema_embeddings = self.embedder.encode(temas_para_embed)
            except Exception as e:
                logger.error(f'Erro ao gerar embeddings de temas: {e}')
                tema_embeddings = [None] * len(temas_para_embed)
        
        # =====================================================================
        # Fase 3: Distribuir embeddings de volta aos documentos
        # =====================================================================
        for idx, emb in zip(doc_text_indices, texto_embeddings):
            if emb is not None:
                batch[idx]['_source']['vector'] = emb
        
        for idx, emb in zip(doc_ementa_indices, ementa_embeddings):
            if emb is not None:
                batch[idx]['_source']['ementa_embedding'] = emb
        
        # Agrupa embeddings de temas por documento
        tema_emb_by_doc: Dict[int, Dict[str, List[float]]] = {}
        for idx, tema, emb in zip(doc_tema_indices, temas_para_embed, tema_embeddings):
            if emb is not None:
                if idx not in tema_emb_by_doc:
                    tema_emb_by_doc[idx] = {}
                tema_emb_by_doc[idx][tema] = emb
        
        # =====================================================================
        # Fase 4: Escrever cada documento no Neo4j
        # =====================================================================
        tema_categorias = {
            'pós-graduação': 'ensino', 'graduação': 'ensino', 'extensão': 'extensao',
            'pesquisa': 'pesquisa', 'estágio': 'ensino', 'docência': 'ensino',
            'administração': 'administrativo', 'orçamento': 'financeiro',
            'licenciamento': 'administrativo', 'biblioteca': 'administrativo',
            'transparência': 'administrativo', 'sustentabilidade': 'administrativo',
            'saúde': 'administrativo', 'tecnologia': 'administrativo',
            'inovação': 'administrativo', 'concurso': 'administrativo',
            'bolsa': 'ensino', 'matrícula': 'ensino', 'trancamento': 'ensino',
            'transferência': 'ensino', 'colação': 'ensino',
        }
        
        for i, doc in enumerate(batch):
            norma_data = doc['_source']
            
            # Prepara dados dos temas com embeddings (reusa cache da Fase 1)
            temas_text = doc_temas_cache.get(i)
            if temas_text is None:
                temas_text = self.neo4j_writer._extract_temas(
                    norma_data.get('ementa', '') + ' ' + norma_data.get('text', '')
                )
            temas_data = {}
            tema_embs = tema_emb_by_doc.get(i, {})
            for tema in temas_text:
                tema_embedding = tema_embs.get(tema)
                if not tema_embedding and use_embeddings and self.embedder:
                    try:
                        tema_embedding = self.embedder.encode_single(tema)
                    except Exception as e:
                        logger.debug(f'Erro ao gerar embedding do tema: {e}')
                temas_data[tema] = {
                    'descricao': f'Normas relacionadas a {tema}',
                    'categoria': tema_categorias.get(tema, 'administrativo'),
                    'embedding': tema_embedding
                }
            norma_data['temas_data'] = temas_data
            
            self.neo4j_writer.write_norma(norma_data, self.stats)
        
        self.stats.batches_processed += 1
        
        # Métricas de throughput
        self.throughput.update(len(batch))
    
    def _print_summary(self):
        '''Imprime resumo da migração'''
        logger.info('=' * 60)
        logger.info('RESUMO DA MIGRAÇÃO')
        logger.info('=' * 60)
        logger.info(f'  Normas criadas: {self.stats.normas_created}')
        logger.info(f'  Chunks criados: {self.stats.chunks_created}')
        logger.info(f'  Artigos criados: {self.stats.artigos_created}')
        logger.info(f'  Temas criados: {self.stats.temas_created}')
        logger.info(f'  Orgaos criados: {self.stats.orgaos_created}')
        logger.info(f'  Relacionamentos criados: {self.stats.relationships_created}')
        logger.info(f'  Lotes processados: {self.stats.batches_processed}')
        logger.info(f'  Erros: {self.stats.errors}')
        logger.info(f'  Throughput: {self.throughput.summary()}')
        logger.info('=' * 60)


# ============================================================================
# Main
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Migração de dados OpenSearch leg20 para Neo4j'
    )
    parser.add_argument(
        '--create-indexes-only',
        action='store_true',
        help='Apenas criar índices, não migrar dados'
    )
    parser.add_argument(
        '--batch-size',
        type=int,
        default=BATCH_SIZE,
        help=f'Tamanho do lote de migração (padrão: {BATCH_SIZE})'
    )
    parser.add_argument(
        '--with-embeddings',
        action='store_true',
        help='Incluir embeddings na migração (usa OpenSearch ou gera novos via OllamaEmbedder)'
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
        batch_size=args.batch_size
    )
    
    if args.create_indexes_only:
        # Apenas criar índices
        logger.info('Modo: Criar apenas índices')
        pipeline.neo4j_writer.create_indexes(EMBEDDING_DIMENSION)
    else:
        # Migração completa
        pipeline.run(
            create_indexes=True,
            use_embeddings=args.with_embeddings
        )


if __name__ == '__main__':
    main()
