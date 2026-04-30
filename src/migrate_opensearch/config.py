"""
Configuracoes do pacote migrate_opensearch.

Fornece todas as constantes de configuracao (Neo4j, OpenSearch, Embedding)
centralizadas em um unico modulo.
"""

import os
import logging

from src.constants import require_env

logger = logging.getLogger(__name__)

# ============================================================================
# Neo4j
# ============================================================================

NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j+s://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = require_env('NEO4J_PASSWORD')

# ============================================================================
# OpenSearch
# ============================================================================

OPENSEARCH_URI = os.getenv('OPENSEARCH_URI', 'https://localhost:9200')
OPENSEARCH_USER = os.getenv('OPENSEARCH_USER', 'admin')
OPENSEARCH_PASSWORD = require_env('OPENSEARCH_PASSWORD')
OPENSEARCH_INDEX = os.getenv('OPENSEARCH_INDEX', 'leg20')
OPENSEARCH_VERIFY_CERTS = os.getenv('OPENSEARCH_VERIFY_CERTS', 'true').lower() not in ('false', '0', 'no')

# ============================================================================
# Embedding
# ============================================================================

EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'BAAI/bge-m3')
EMBEDDING_DIMENSION = int(os.getenv('EMBEDDING_DIMENSION', '1024'))

# ============================================================================
# Migracao
# ============================================================================

BATCH_SIZE = int(os.getenv('MIGRATION_BATCH_SIZE', '50'))
CHUNK_SIZE = int(os.getenv('CHUNK_SIZE', '500'))
