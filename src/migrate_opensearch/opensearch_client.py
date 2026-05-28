"""
Cliente OpenSearch para extracao de dados do indice leg20.

Fornece a classe OpenSearchClient com suporte a PIT API, search_after e scroll.

Otimizacoes aplicadas:
    - PIT mantido vivo via keep_alive em cada search request (sem recriacao desnecessaria)
    - _source filtering: exclui 'full_text' (campo pesado), reduzindo payload em ~70-90%
"""

import logging
from typing import Generator, Optional

from .config import OPENSEARCH_VERIFY_CERTS

logger = logging.getLogger(__name__)


class OpenSearchClient:
    """Cliente OpenSearch para extracao de dados."""

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        index: str,
        source_fields: list | None = None,
    ):
        """
        Inicializa o cliente OpenSearch.

        Args:
            uri: URI do OpenSearch
            user: Usuario
            password: Senha
            index: Nome do indice
            source_fields: Lista de campos a incluir no _source filtering.
                           Se None, usa os defaults otimizados.
        """
        from opensearchpy import OpenSearch

        self.index = index
        self.client = OpenSearch(
            [uri],
            http_auth=(user, password),
            verify_certs=OPENSEARCH_VERIFY_CERTS,
            timeout=60,
        )
        # _source filtering: reduz payload em ~70-90% excluindo full_text
        self.source_fields = source_fields or [
            "id_norma",
            "tipo",
            "data",
            "orgao",
            "ementa",
            "text",
            "numero",
            "ano",
            "ementa_embedding",
            "vector",  # embedding do texto (se existir)
        ]
        logger.info(f"Conectado ao OpenSearch: {uri}/{index}")

    def get_total_docs(self) -> int:
        """Retorna o total de documentos no indice."""
        result = self.client.count(index=self.index)
        return result["count"]

    def get_random_docs(self, size: int = 10) -> list:
        """
        Retorna uma amostra aleatoria de documentos do indice.

        Usa function_score com random_score para obter documentos
        aleatorios de forma eficiente, sem necessidade de ordenacao
        completa do indice.

        Args:
            size: Numero de documentos aleatorios a retornar (default: 10)

        Returns:
            Lista de hits do OpenSearch (dict com _id, _source, _score)
        """
        query = {
            "query": {
                "function_score": {"query": {"match_all": {}}, "random_score": {}}
            },
            "size": size,
            "_source": self.source_fields,
        }
        result = self.client.search(index=self.index, body=query)
        return result["hits"]["hits"]

    def _try_scroll_via_pit(
        self,
        batch_size: int,
        scroll_timeout: str,
        resume_sort: list | None,
    ) -> Optional[Generator]:
        """Tenta usar Point-In-Time (PIT) API para iterar sobre documentos.

        Returns:
            Generator yielding hits, or None if PIT is not available.
        """
        try:
            pit = self.client.create_pit(
                index=self.index, params={"keep_alive": scroll_timeout}
            )
            pit_id = pit["pit_id"]

            def _generator():
                search_after = resume_sort if resume_sort else None
                total_fetched = 0

                while True:
                    query = {
                        "query": {"match_all": {}},
                        "size": batch_size,
                        "pit": {"id": pit_id, "keep_alive": scroll_timeout},
                        "sort": [{"_doc": "asc"}],
                        "_source": self.source_fields,
                    }
                    if search_after:
                        query["search_after"] = search_after

                    result = self.client.search(body=query)
                    hits = result["hits"]["hits"]

                    if not hits:
                        break

                    for hit in hits:
                        total_fetched += 1
                        yield hit
                        search_after = hit.get("sort")

                # Fechar PIT
                try:
                    self.client.delete_pit(body={"pit_id": pit_id})
                except Exception:
                    pass

                logger.info(
                    f"Scroll concluido - total de {total_fetched} "
                    f"documentos processados"
                )

            return _generator()

        except Exception as e:
            logger.warning(f"PIT API nao disponivel: {e}. Tentando search_after...")
            return None

    def _scroll_via_search_after(
        self,
        batch_size: int,
        scroll_timeout: str,
        resume_sort: list | None,
    ):
        """Fallback: search_after com possivel scroll API."""
        sort_values = resume_sort if resume_sort else None

        query = {
            "query": {"match_all": {}},
            "size": batch_size,
            "sort": [{"_doc": "asc"}],
            "_source": self.source_fields,
        }
        if sort_values:
            query["search_after"] = sort_values

        result = self.client.search(index=self.index, body=query)
        hits = result["hits"]["hits"]

        if not hits:
            logger.info("Nenhum documento encontrado")
            return

        total_fetched = 0

        # Se tem _scroll_id, usa scroll API
        if "_scroll_id" in result:
            yield from self._process_via_scroll(
                hits, result["_scroll_id"], scroll_timeout, total_fetched
            )
            return

        # search_after sem scroll_id (suporta resume)
        yield from self._process_via_search_after_loop(
            hits, batch_size, sort_values, total_fetched
        )

    def _process_via_scroll(self, hits, scroll_id, scroll_timeout, total_fetched):
        """Processa documentos via scroll API."""
        while hits:
            for hit in hits:
                total_fetched += 1
                yield hit

            result = self.client.scroll(
                body={"scroll_id": scroll_id, "scroll": scroll_timeout}
            )
            if "_scroll_id" not in result:
                break
            scroll_id = result["_scroll_id"]
            hits = result["hits"]["hits"]

        try:
            self.client.clear_scroll(scroll_id=scroll_id)
        except Exception:
            pass

        logger.info(
            f"Scroll concluido - total de {total_fetched} documentos processados"
        )

    def _process_via_search_after_loop(
        self, hits, batch_size, sort_values, total_fetched
    ):
        """Processa documentos via search_after em loop."""
        while hits:
            for hit in hits:
                total_fetched += 1
                yield hit
                sort_values = hit.get("sort")

            query = {
                "query": {"match_all": {}},
                "size": batch_size,
                "search_after": sort_values,
                "sort": [{"_doc": "asc"}],
                "_source": self.source_fields,
            }
            result = self.client.search(index=self.index, body=query)
            hits = result["hits"]["hits"]

        logger.info(
            f"Scroll concluido - total de {total_fetched} documentos processados"
        )

    def scroll_all(
        self,
        batch_size: int = 100,
        scroll_timeout: str = "2m",
        resume_sort: list | None = None,
    ):
        """
        Itera sobre todos os documentos usando Point-In-Time (PIT) API ou search_after.

        OTIMIZACAO: PIT mantido vivo via keep_alive em cada search request.
        O parametro 'keep_alive' no objeto 'pit' de cada query _search estende
        a vida do PIT automaticamente — nao e necessario recria-lo a cada batch.

        OTIMIZACAO: _source filtering exclui 'full_text' (campo pesado, milhares
        de caracteres) e inclui apenas os campos usados na migracao.
        Isso reduz o payload da resposta OpenSearch em ~70-90%.

        Yields:
            Documentos do OpenSearch (dict com _id e _source)
        """
        # Tenta usar Point-In-Time (PIT) API primeiro
        pit_generator = self._try_scroll_via_pit(
            batch_size, scroll_timeout, resume_sort
        )
        if pit_generator is not None:
            yield from pit_generator
            return

        # Fallback: search_after com possivel scroll API
        yield from self._scroll_via_search_after(
            batch_size, scroll_timeout, resume_sort
        )
