"""
Estatisticas da migracao OpenSearch -> Neo4j.

Fornece o dataclass MigrationStats para coleta de metricas durante a migracao.
"""

from dataclasses import dataclass


@dataclass
class MigrationStats:
    """Estatisticas da migracao."""

    normas_created: int = 0
    chunks_created: int = 0
    artigos_created: int = 0
    temas_created: int = 0
    orgaos_created: int = 0
    relationships_created: int = 0
    errors: int = 0
    batches_processed: int = 0
