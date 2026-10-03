"""Consultas de tema (spec theme-retrieval) contra o schema real do grafo.

Cobre as tasks 1.1 e 1.2 da change:
- expansão em ``src/retrieval/cypher.py`` alcança Normas pelos dois caminhos
  (REGULAMENTA direto e DISCUTE_SOBRE no lado Artigo → Tema);
- fallback em ``src/retrieval/entities.py`` percorre
  ``Tema ← DISCUTE_SOBRE — Artigo ← HAS_ARTIGO — Chunk`` preservando amostra
  de conteúdo e formato de saída.

As partes unitárias rodam sem banco. A classe ``SchemaPathsIntegration``
abre uma transação, cria um mini-grafo de teste, roda a consulta capturada e
faz ROLLBACK (nada é persistido); ela pula quando o Neo4j local está fora.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

from src.retrieval import cypher as cy  # noqa: E402
from src.retrieval import entities as ent  # noqa: E402

TEMA = "zz-teste-tema"
NORMA_REG = "zz-test-norma-reg"
NORMA_DISC = "zz-test-norma-disc"
CHUNK_ID = "zz-test-chunk"

SEED_COM_DONO_NORMA = f"""
CREATE (t:Tema {{nome: '{TEMA}'}})
CREATE (n1:Norma {{id_norma: '{NORMA_REG}', ementa: 'via regulamenta'}})
CREATE (n2:Norma {{id_norma: '{NORMA_DISC}', ementa: 'via discute'}})
CREATE (n1)-[:REGULAMENTA]->(t)
CREATE (n2)-[:HAS_ARTIGO]->(a:Artigo {{id_norma: '{NORMA_DISC}', numero: '1'}})
CREATE (c:Chunk {{id: '{CHUNK_ID}', content: 'conteudo sobre {TEMA}'}})
CREATE (c)-[:HAS_ARTIGO]->(a)
CREATE (c)-[:BELONGS_TO]->(n2)
CREATE (a)-[:DISCUTE_SOBRE]->(t)
"""

SEED_SO_VIA_CHUNK = f"""
CREATE (t:Tema {{nome: '{TEMA}'}})
CREATE (n2:Norma {{id_norma: '{NORMA_DISC}', ementa: 'via discute'}})
CREATE (c:Chunk {{id: '{CHUNK_ID}', content: 'conteudo sobre {TEMA}'}})
CREATE (a:Artigo {{id_norma: '{NORMA_DISC}', numero: '1'}})
CREATE (c)-[:HAS_ARTIGO]->(a)
CREATE (c)-[:BELONGS_TO]->(n2)
CREATE (a)-[:DISCUTE_SOBRE]->(t)
"""

SEED_SO_VIA_DONO = f"""
CREATE (t:Tema {{nome: '{TEMA}'}})
CREATE (n2:Norma {{id_norma: '{NORMA_DISC}', ementa: 'via discute'}})
CREATE (n2)-[:HAS_ARTIGO]->(a:Artigo {{id_norma: '{NORMA_DISC}', numero: '1'}})
CREATE (a)-[:DISCUTE_SOBRE]->(t)
"""

SEED_SO_REGULAMENTA = f"""
CREATE (t:Tema {{nome: '{TEMA}'}})
CREATE (n1:Norma {{id_norma: '{NORMA_REG}', ementa: 'via regulamenta'}})
CREATE (n1)-[:REGULAMENTA]->(t)
"""


class _RecordingResult:
    def __init__(self, records):
        self._records = records

    def __iter__(self):
        return iter(self._records)

    def data(self):
        return list(self._records)

    def single(self):
        return self._records[0] if self._records else None


class _RecordingSession:
    def __init__(self, sink, responses):
        self._sink = sink
        self._responses = responses

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        self._sink.append((query, params))
        records = self._responses.pop(0) if self._responses else []
        return _RecordingResult(records)


class _RecordingDriver:
    """Driver fake: grava as consultas executadas e devolve respostas canned."""

    def __init__(self, sink, responses=None):
        self.sink = sink
        self.responses = list(responses or [])

    def session(self):
        return _RecordingSession(self.sink, self.responses)


def _capture_theme_cypher(entity=f"tema:{TEMA}"):
    sink = []
    driver = _RecordingDriver(sink, responses=[[]])
    with patch.object(cy, "identify_entity_type", return_value="Tema"):
        cy.execute_cypher_queries(driver, [entity])
    return sink[-1]


def _capture_theme_fallback_query(terms=None):
    sink = []
    driver = _RecordingDriver(sink, responses=[[]])
    ent.search_norms_via_themes(driver, list(terms or [TEMA]))
    return sink[-1]


def _live_driver():
    try:
        from dotenv import load_dotenv
        from neo4j import GraphDatabase

        load_dotenv(os.path.join(_PROJECT_ROOT, ".env"), override=True)
        uri = os.getenv("NEO4J_URI")
        if not uri:
            return None
        driver = GraphDatabase.driver(
            uri,
            auth=(os.getenv("NEO4J_USER"), os.getenv("NEO4J_PASSWORD")),
            connection_timeout=3,
        )
        with driver.session() as session:
            session.run("RETURN 1").single()
        return driver
    except Exception:
        return None


class ThemeExpansionQuery(unittest.TestCase):
    """Task 1.1 — expansão de Tema em src/retrieval/cypher.py."""

    def test_caminhos_regulamenta_e_discute_presentes(self):
        query, _ = _capture_theme_cypher()
        self.assertIn("REGULAMENTA", query)
        self.assertIn("<-[:DISCUTE_SOBRE]-(a:Artigo)", query)
        self.assertIn("<-[:HAS_ARTIGO]-(n2:Norma)", query)

    def test_nao_exige_discute_sobre_em_chunk(self):
        query, _ = _capture_theme_cypher()
        self.assertNotIn("DISCUTE_SOBRE]-(c:Chunk)", query)
        self.assertNotIn("DISCUTE_SOBRE]-(:Chunk)", query)

    def test_formato_de_saida_preservado(self):
        sink = []
        driver = _RecordingDriver(
            sink,
            responses=[[{"n": {"id_norma": "1"}, "t": {"nome": TEMA}}]],
        )
        with patch.object(cy, "identify_entity_type", return_value="Tema"):
            results = cy.execute_cypher_queries(driver, [f"tema:{TEMA}"])

        self.assertEqual(len(results["theme_norms"]), 1)
        self.assertEqual(results["entity_scores"][f"tema:{TEMA}"]["type"], "Tema")
        self.assertEqual(results["entity_scores"][f"tema:{TEMA}"]["score"], 1)
        self.assertEqual(sorted(results["theme_norms"][0]), ["n", "t"])

    def test_sem_resultados_retorna_lista_vazia(self):
        sink = []
        driver = _RecordingDriver(sink, responses=[[]])
        with patch.object(cy, "identify_entity_type", return_value="Tema"):
            results = cy.execute_cypher_queries(driver, [f"tema:{TEMA}"])
        self.assertEqual(results["theme_norms"], [])


class ThemeFallbackQuery(unittest.TestCase):
    """Task 1.2 — fallback semântico em src/retrieval/entities.py."""

    def test_percorre_artigo_e_chunk(self):
        query, params = _capture_theme_fallback_query()
        self.assertIn("<-[:DISCUTE_SOBRE]-(a:Artigo)<-[:HAS_ARTIGO]-(c:Chunk)", query)
        self.assertIn("BELONGS_TO", query)
        self.assertNotIn("DISCUTE_SOBRE]-(c:Chunk)", query)
        self.assertIn("sample_content", query)
        self.assertEqual(params["limit"], 15)

    def test_formato_de_saida_preservado(self):
        sink = []
        driver = _RecordingDriver(
            sink,
            responses=[
                [
                    {
                        "id_norma": "123",
                        "ementa": "",
                        "full_text": "",
                        "tipo": "Lei",
                        "numero": "1",
                        "ano": 2024,
                        "orgao": "UNESP",
                        "tema": TEMA,
                        "sample_content": "amostra do chunk",
                        "relevance": 3,
                    }
                ]
            ],
        )
        rows = ent.search_norms_via_themes(driver, [TEMA])

        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(
            sorted(row),
            sorted(
                [
                    "id",
                    "texto",
                    "ementa",
                    "full_text",
                    "tipo",
                    "numero",
                    "ano",
                    "orgao",
                    "tema",
                    "score",
                    "source",
                ]
            ),
        )
        self.assertEqual(row["id"], "123")
        self.assertEqual(row["texto"], "amostra do chunk")
        self.assertEqual(row["source"], "tema")
        self.assertEqual(row["score"], 3.0)

    def test_tema_sem_artigos_demais_caminhos_operam(self):
        fallback_calls = {}

        def _fulltext(driver, terms, limit=10):
            fallback_calls["fulltext"] = terms
            return [{"id": "N1", "ementa": "e", "score": 5.0, "source": "fulltext"}]

        def _themes(driver, terms, limit=15):
            fallback_calls["tema"] = terms
            return []

        def _keywords(driver, terms, limit=10):
            fallback_calls["keyword"] = terms
            return []

        def _chunks(driver, terms, limit=10):
            fallback_calls["chunk"] = terms
            return [
                {"id": "c1", "texto": "t", "score": 3.0, "norma_id": "N9"}
            ]

        with patch.object(ent, "fulltext_search_normas", side_effect=_fulltext), \
             patch.object(ent, "search_norms_via_themes", side_effect=_themes), \
             patch.object(ent, "search_by_keywords", side_effect=_keywords), \
             patch.object(ent, "_ensure_chunk_fulltext_index"), \
             patch.object(ent, "search_chunks_fulltext", side_effect=_chunks):
            chunks, metadata = ent.semantic_fallback(
                MagicMock(), "consulta", ["licenca", "premio"]
            )

        self.assertEqual(set(fallback_calls), {"fulltext", "tema", "keyword", "chunk"})
        self.assertEqual(metadata["sources"]["tema"], 0)
        self.assertEqual(metadata["sources"]["fulltext"], 1)
        self.assertEqual(metadata["sources"]["chunk"], 1)
        self.assertTrue(metadata["fallback"])
        ids = {c["id"] for c in chunks}
        self.assertIn("N1", ids)
        self.assertIn("c1", ids)


class SchemaPathsIntegration(unittest.TestCase):
    """Consulta real em transação descartada (ROLLBACK) — sem efeito no banco."""

    @classmethod
    def setUpClass(cls):
        cls.driver = _live_driver()
        if cls.driver is None:
            raise unittest.SkipTest("Neo4j local indisponível")

    @classmethod
    def tearDownClass(cls):
        if cls.driver is not None:
            cls.driver.close()

    def _run(self, seed, query, params):
        session = self.driver.session()
        tx = session.begin_transaction()
        try:
            tx.run(seed)
            rows = [dict(record) for record in tx.run(query, **params)]
            return rows
        finally:
            tx.rollback()
            session.close()

    def _ids(self, rows):
        return {row["n"]["id_norma"] for row in rows if row.get("n")}

    def test_dois_caminhos_retornam_normas_esperadas(self):
        query, params = _capture_theme_cypher()
        rows = self._run(SEED_COM_DONO_NORMA, query, params)
        self.assertEqual(self._ids(rows), {NORMA_REG, NORMA_DISC})

    def test_caminho_discute_via_chunk(self):
        query, params = _capture_theme_cypher()
        rows = self._run(SEED_SO_VIA_CHUNK, query, params)
        self.assertEqual(self._ids(rows), {NORMA_DISC})

    def test_caminho_discute_via_dono_da_norma(self):
        query, params = _capture_theme_cypher()
        rows = self._run(SEED_SO_VIA_DONO, query, params)
        self.assertEqual(self._ids(rows), {NORMA_DISC})

    def test_caminho_regulamenta_direto(self):
        query, params = _capture_theme_cypher()
        rows = self._run(SEED_SO_REGULAMENTA, query, params)
        self.assertEqual(self._ids(rows), {NORMA_REG})

    def test_fallback_retorna_norma_com_amostra(self):
        query, params = _capture_theme_fallback_query()
        rows = self._run(SEED_SO_VIA_CHUNK, query, params)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id_norma"], NORMA_DISC)
        self.assertEqual(rows[0]["sample_content"], f"conteudo sobre {TEMA}")
        self.assertEqual(rows[0]["relevance"], 1)


if __name__ == "__main__":
    unittest.main()
