"""
Pacote migrate_opensearch — extracao de dados do OpenSearch leg20.

Fornece:
    - OpenSearchClient: cliente com PIT API, search_after e scroll
    - config: constantes de configuracao centralizadas
"""

from .opensearch_client import OpenSearchClient
from . import config

__all__ = ['OpenSearchClient', 'config']
