"""
Cliente OpenSearch para extracao de dados do indice leg20.

Fornece a classe OpenSearchClient com suporte a PIT API, search_after e scroll.
"""

import logging
from .config import OPENSEARCH_VERIFY_CERTS

logger = logging.getLogger(__name__)


class OpenSearchClient:
    """Cliente OpenSearch para extracao de dados."""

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
        """Retorna o total de documentos no indice."""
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

                # Renovar PIT para manter alive
                try:
                    self.client.delete_pit(body={'pit_id': pit_id})
                except Exception:
                    pass
                pit = self.client.create_pit(
                    index=self.index,
                    params={'keep_alive': scroll_timeout}
                )
                pit_id = pit['pit_id']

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
