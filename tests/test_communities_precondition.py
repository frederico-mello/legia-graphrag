"""Pré-condição da caracterização de comunidades (spec graph-analysis, task 3.1).

Antes de reportar top-5 Temas, ``characterize_communities_semantically`` conta
REGULAMENTA e DISCUTE_SOBRE. Com ambos zerados o resultado é marcado como
``DADO AUSENTE`` com o comando de restauração ``python main.py semantic``.
"""

import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

from src.graph_analysis import communities as comm  # noqa: E402

ASSIGNMENTS = {"norma-a": 0, "norma-b": 0}


class _Rows:
    def __init__(self, records):
        self._records = records

    def __iter__(self):
        return iter(self._records)

    def single(self):
        return self._records[0] if self._records else None


class _CommSession:
    def __init__(self, state):
        self._state = state

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        self._state["queries"].append(query)
        if "count(r) AS count" in query:
            if "[r:REGULAMENTA]" in query:
                label = "REGULAMENTA"
            elif "[r:DISCUTE_SOBRE]" in query:
                label = "DISCUTE_SOBRE"
            else:
                label = None
            value = self._state["counts"].get(label, 0) if label else 0
            return _Rows([{"count": value}])
        if "t.nome AS tema" in query:
            if "RETURN" not in query:
                raise AssertionError(
                    "consulta TOP_TEMAS invalida: termina em WITH/ORDER BY "
                    "sem RETURN (o Neo4j real recusa com "
                    "'Query cannot conclude with WITH')"
                )
            return _Rows(self._state["temas"])
        if "k.termo AS keyword" in query:
            return _Rows(self._state["keywords"])
        return _Rows([])


class _CommDriver:
    def __init__(self, counts, temas=None, keywords=None):
        self.state = {
            "counts": counts,
            "temas": temas or [],
            "keywords": keywords or [],
            "queries": [],
        }

    @property
    def queries(self):
        return self.state["queries"]

    def session(self):
        return _CommSession(self.state)


def _characterize(driver, assignments=None):
    buffer = io.StringIO()
    with patch("src.graph_analysis._get_driver", return_value=driver):
        with redirect_stdout(buffer):
            result = comm.characterize_communities_semantically(
                ASSIGNMENTS if assignments is None else assignments
            )
    return result, buffer.getvalue()


class DadoAusenteTest(unittest.TestCase):
    def test_ambas_contagens_zero_sinaliza_dado_ausente(self):
        driver = _CommDriver({"REGULAMENTA": 0, "DISCUTE_SOBRE": 0})
        result, out = _characterize(driver)

        self.assertEqual(set(result), {0})
        entry = result[0]
        self.assertIn("DADO AUSENTE", entry["dado_ausente"])
        self.assertIn("python main.py semantic", entry["dado_ausente"])
        self.assertEqual(entry["top_temas"], [])
        self.assertEqual(entry["top_keywords"], [])
        self.assertEqual(entry["size"], 2)

        self.assertIn("DADO AUSENTE", out)
        self.assertIn("python main.py semantic", out)

    def test_dado_ausente_nao_emite_top5_vazio_como_resposta_valida(self):
        driver = _CommDriver({"REGULAMENTA": 0, "DISCUTE_SOBRE": 0})
        _characterize(driver)

        queries = "\n".join(driver.queries)
        self.assertNotIn("t.nome AS tema", queries)
        self.assertNotIn("k.termo AS keyword", queries)
        self.assertEqual(len(driver.queries), 2)

    def test_sem_comunidades_retorna_vazio_sem_consultar_banco(self):
        driver = _CommDriver({"REGULAMENTA": 0, "DISCUTE_SOBRE": 0})
        result, _ = _characterize(driver, assignments={})
        self.assertEqual(result, {})
        self.assertEqual(driver.queries, [])


class ContagemPresenteTest(unittest.TestCase):
    def _temas(self):
        return [
            {"tema": "pesquisa", "freq": 3},
            {"tema": "extensao", "freq": 1},
        ]

    def test_regulamenta_nao_zero_produz_top5(self):
        driver = _CommDriver(
            {"REGULAMENTA": 32017, "DISCUTE_SOBRE": 0},
            temas=self._temas(),
            keywords=[{"keyword": "estagio", "freq": 2}],
        )
        result, out = _characterize(driver)

        entry = result[0]
        self.assertNotIn("dado_ausente", entry)
        self.assertEqual(
            [t["tema"] for t in entry["top_temas"]], ["pesquisa", "extensao"]
        )
        self.assertEqual(entry["sugested_label"], "pesquisa")
        self.assertEqual(entry["semantic_counts"]["REGULAMENTA"], 32017)
        self.assertNotIn("DADO AUSENTE", out)

    def test_discute_sobre_nao_zero_tambem_caracteriza(self):
        driver = _CommDriver(
            {"REGULAMENTA": 0, "DISCUTE_SOBRE": 1864},
            temas=self._temas(),
            keywords=[],
        )
        result, out = _characterize(driver)

        entry = result[0]
        self.assertNotIn("dado_ausente", entry)
        self.assertEqual(len(entry["top_temas"]), 2)
        self.assertNotIn("DADO AUSENTE", out)

    def test_top5_consulta_os_dois_relacionamentos(self):
        driver = _CommDriver(
            {"REGULAMENTA": 1, "DISCUTE_SOBRE": 1},
            temas=self._temas(),
            keywords=[],
        )
        _characterize(driver)

        top_query = next(q for q in driver.queries if "t.nome AS tema" in q)
        self.assertIn("[:REGULAMENTA]", top_query)
        self.assertIn("[:DISCUTE_SOBRE]", top_query)
        self.assertIn("BELONGS_TO", top_query)


class TopTemasQueryTest(unittest.TestCase):
    """A consulta de top Temas precisa ser aceita pelo Neo4j real (EXPLAIN)."""

    def test_consulta_termina_com_return_ordenado_e_limitado(self):
        query = comm.TOP_TEMAS_QUERY.strip()
        upper = query.upper()
        self.assertIn("RETURN", upper)
        self.assertLess(upper.index("RETURN"), upper.rindex("ORDER BY"))
        self.assertTrue(upper.endswith("LIMIT $TOP_N"))

    def test_consulta_agrega_antes_de_unwind_sem_grupo_em_agregacao(self):
        query = comm.TOP_TEMAS_QUERY.strip()
        self.assertNotIn("temas_reg + collect", query)


if __name__ == "__main__":
    unittest.main()
