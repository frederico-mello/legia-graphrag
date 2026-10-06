"""Regressão das estatísticas do corpus (spec corpus-statistics, tasks 2.1–2.5).

Cobertura por critério de aceitação:

* 2.1: cada agregação (tipo, órgão, fonte) exclui ``pag-``/``not-`` e não usa
  JSON de avaliação nem total fixo.
* 2.2: agregação por tema (``REGULAMENTA``) é opcional.
* 2.3: cache com TTL, timestamp de geração e comportamento com Neo4j
  indisponível (montagem da UI continua, sem contagem/timestamp falso), mais a
  cláusula de retry: indisponível é estado transitório com ``last_attempt_at``
  e ``retry_at``, TTL curto e distinto (``DEFAULT_UNAVAILABLE_TTL_SECONDS``)
  e nenhuma nova query a cada pintura.
* 2.4: documentação de contagens, filtros, TTL e timestamp.
* 2.5: integração na montagem da UI (``main.py::cmd_ui``) e independência do
  fluxo offline de topologia.

O Neo4j real não é usado: os drivers falsos aplicam o ``WHERE`` de exclusão
somente quando a consulta o declara, de modo que retirar o predicado de uma
consulta faz as contagens incluir os registros excluídos e o teste falha.
"""

import ast
import glob
import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from collections import Counter
from datetime import datetime
from unittest.mock import patch

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)

os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

from src.graph_analysis import corpus_stats as cs  # noqa: E402

AGGREGATION_KEYS = ("by_type", "by_agency", "by_source", "by_theme")
PREFIXOS_EXCLUIDOS = ("pag-", "not-")

# Corpus controlado: 6 normas legislativas + 1 página + 1 notícia.
_NORMAS = [
    {
        "id_norma": "106298",
        "tipo": "Lei",
        "orgao": "UNESP",
        "temas": ["pos-graduacao", "pesquisa"],
    },
    {
        "id_norma": "114525",
        "tipo": "Decreto",
        "orgao": "PROGRAD",
        "temas": ["graduacao"],
    },
    {"id_norma": "114526", "tipo": "Lei", "orgao": "UNESP", "temas": []},
    {
        "id_norma": "grad-0001",
        "tipo": "Edital",
        "orgao": "PROGRAD",
        "temas": ["graduacao"],
    },
    {
        "id_norma": "74-1983",
        "tipo": "Resolucao",
        "orgao": "UNESP",
        "temas": [],
        "fonte": "colecao_antiga",
    },
    {"id_norma": "21/77", "tipo": "Lei", "orgao": "UNESP", "temas": []},
    {"id_norma": "pag-3037", "tipo": "Pagina", "orgao": "UNESP", "temas": ["pesquisa"]},
    {
        "id_norma": "not-9911",
        "tipo": "Noticia",
        "orgao": "UNESP",
        "temas": ["pesquisa"],
    },
]

def _fonte_de(norma: dict) -> str:
    """Espelho do CASE da consulta de fonte (n.fonte ou prefixo do id_norma)."""
    declarada = norma.get("fonte")
    if declarada:
        return declarada
    id_norma = norma["id_norma"]
    if id_norma.startswith("grad-"):
        return "graduacao"
    if id_norma.isdigit():
        return "legislacao"
    return "outros"


def _exclui_registros(query: str) -> bool:
    """True quando a consulta declara a exclusão pag-/not- (conv. do coverage)."""
    return all(
        f"NOT n.id_norma STARTS WITH '{prefixo}'" in query
        for prefixo in PREFIXOS_EXCLUIDOS
    )


class _Rows:
    def __init__(self, records):
        self._records = records

    def __iter__(self):
        return iter(self._records)

    def single(self):
        return self._records[0] if self._records else None


class _StatsSession:
    """Sessão controlada: só exclui o que a consulta manda excluir."""

    def __init__(self, state):
        self._state = state

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        self._state["queries"].append(query)
        normas = list(self._state["normas"])
        if _exclui_registros(query):
            normas = [
                n
                for n in normas
                if not n["id_norma"].startswith(PREFIXOS_EXCLUIDOS)
            ]

        if "REGULAMENTA" in query:
            counts: Counter = Counter()
            for norma in normas:
                for tema in norma.get("temas", []):
                    counts[tema] += 1
            return _Rows([{"chave": k, "contagem": v} for k, v in counts.items()])

        if "coalesce(n.tipo" in query:
            campo = "tipo"
        elif "coalesce(n.orgao" in query:
            campo = "orgao"
        elif "END AS fonte" in query:
            counts = Counter(_fonte_de(n) for n in normas)
            return _Rows([{"chave": k, "contagem": v} for k, v in counts.items()])
        else:
            return _Rows([])

        counts = Counter(n.get(campo) for n in normas)
        return _Rows([{"chave": k, "contagem": v} for k, v in counts.items()])


class _StatsDriver:
    def __init__(self, normas=None):
        self.state = {"normas": _NORMAS if normas is None else normas, "queries": []}
        self.sessions = 0

    @property
    def queries(self):
        return self.state["queries"]

    def session(self):
        self.sessions += 1
        return _StatsSession(self.state)


def _ler(**kwargs):
    return cs.get_corpus_stats(**kwargs)


class _CoordenadoDriver:
    """1ª chamada bloqueia e devolve contagens antigas; as demais, rápidas e novas."""

    def __init__(self):
        self.bloqueio = threading.Event()
        self.chamadas = 0

    def session(self):
        self.chamadas += 1
        indice = self.chamadas
        if indice == 1:
            self.bloqueio.wait(5.0)
            normas = _NORMAS  # leitura antiga (completa)
        else:
            normas = _NORMAS[:2]  # leitura nova (reduzida)
        return _StatsSession({"normas": normas, "queries": []})

    def liberar(self):
        self.bloqueio.set()


def _junta_threads_refresh(margem=2.0):
    for thread in threading.enumerate():
        if thread.name == "corpus-stats-refresh":
            thread.join(margem)


class BaseStatsTest(unittest.TestCase):
    def setUp(self):
        cs.clear_corpus_stats_cache()
        self.addCleanup(cs.clear_corpus_stats_cache)


class ConsultaExclusaoTest(BaseStatsTest):
    """Task 2.1: agregações por tipo, órgão e fonte sem pag-/not-."""

    def _contagens(self):
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            payload = _ler(timeout=2.0)
        self.assertTrue(payload["available"])
        return payload, driver

    def test_cada_agregacao_declara_a_exclusao_pag_e_not(self):
        for query in (cs.BY_TYPE_QUERY, cs.BY_AGENCY_QUERY, cs.BY_SOURCE_QUERY):
            for prefixo in PREFIXOS_EXCLUIDOS:
                self.assertIn(
                    f"NOT n.id_norma STARTS WITH '{prefixo}'",
                    query,
                    f"consulta sem a exclusao de '{prefixo}': {query}",
                )

    def test_por_tipo_exclui_paginas_e_noticias(self):
        payload, _ = self._contagens()

        self.assertEqual(
            payload["by_type"],
            {"Lei": 3, "Decreto": 1, "Edital": 1, "Resolucao": 1},
        )
        self.assertNotIn("Pagina", payload["by_type"])
        self.assertNotIn("Noticia", payload["by_type"])

    def test_por_orgao_exclui_paginas_e_noticias(self):
        payload, _ = self._contagens()

        self.assertEqual(payload["by_agency"], {"UNESP": 4, "PROGRAD": 2})

    def test_por_fonte_exclui_paginas_e_noticias(self):
        payload, _ = self._contagens()

        self.assertEqual(
            payload["by_source"],
            {"legislacao": 3, "graduacao": 1, "colecao_antiga": 1, "outros": 1},
        )
        self.assertNotIn("paginas", payload["by_source"])
        self.assertNotIn("noticias", payload["by_source"])

    def test_sem_o_predicado_as_contagens_incluem_os_registros_excluidos(self):
        """Se alguém tirar o WHERE, os registros excluídos voltam para a contagem."""
        driver = _StatsDriver()
        sem_filtro = re.sub(
            r"\s*AND NOT n\.id_norma STARTS WITH '(?:pag-|not-)'", "", cs.BY_TYPE_QUERY
        )
        with patch("src.graph_analysis._get_driver", return_value=driver):
            dados = dict(cs._aggregate(_StatsSession(driver.state), sem_filtro))

        self.assertIn("Pagina", dados)
        self.assertIn("Noticia", dados)

    def test_leitura_nao_usa_json_de_avaliacao_nem_total_fixo(self):
        fonte = os.path.join(_PROJECT_ROOT, "src", "graph_analysis", "corpus_stats.py")
        with open(fonte, encoding="utf-8") as fh:
            codigo = fh.read()

        self.assertNotIn("norma_lookup", codigo)
        self.assertNotIn("import json", codigo)
        self.assertNotIn("26485", codigo)


class AgregacaoTematicaTest(BaseStatsTest):
    """Task 2.2: REGULAMENTA é opcional."""

    def _ler_com_tema(self, incluir):
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            payload = _ler(include_themes=incluir, timeout=2.0)
        return payload, driver

    def test_sem_tema_o_caminho_basico_funciona_sem_consultar_regulamenta(self):
        payload, driver = self._ler_com_tema(False)

        self.assertTrue(payload["available"])
        self.assertIsNone(payload["by_theme"])
        self.assertTrue(all("REGULAMENTA" not in q for q in driver.queries))
        self.assertEqual(len(driver.queries), 3)

    def test_com_tema_os_resultados_agrupam_por_tema(self):
        payload, driver = self._ler_com_tema(True)

        self.assertTrue(payload["available"])
        self.assertEqual(
            payload["by_theme"],
            {"pos-graduacao": 1, "pesquisa": 1, "graduacao": 2},
        )
        self.assertTrue(any("REGULAMENTA" in q for q in driver.queries))
        tema_query = next(q for q in driver.queries if "REGULAMENTA" in q)
        for prefixo in PREFIXOS_EXCLUIDOS:
            self.assertIn(f"NOT n.id_norma STARTS WITH '{prefixo}'", tema_query)

    def test_tema_e_contado_por_norma_excluida_a_noticia(self):
        payload, _ = self._ler_com_tema(True)

        # 'pesquisa' aparece só em 106298 e em not-9911: sem a notícia resta 1.
        self.assertEqual(payload["by_theme"]["pesquisa"], 1)


class CacheTTLTest(BaseStatsTest):
    """Task 2.3: primeira leitura, reutilização e atualização."""

    def test_primeira_leitura_vem_do_neo4j_com_timestamp(self):
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            payload = _ler(ttl=60.0, timeout=2.0)

        self.assertTrue(payload["available"])
        self.assertIsNotNone(payload["generated_at"])
        self.assertGreater(driver.sessions, 0)
        self.assertEqual(payload["ttl_seconds"], 60.0)

    def test_dentro_do_ttl_reutiliza_cache_e_mantem_timestamp(self):
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            primeira = _ler(ttl=60.0, timeout=2.0)
            sessoes = driver.sessions
            segunda = _ler(ttl=60.0, timeout=2.0)

        self.assertEqual(driver.sessions, sessoes)
        self.assertEqual(primeira["generated_at"], segunda["generated_at"])
        self.assertEqual(primeira["by_type"], segunda["by_type"])

    def test_apos_expirar_relê_o_neo4j_e_expoem_novo_timestamp(self):
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            primeira = _ler(ttl=0.05, timeout=2.0)
            sessoes = driver.sessions
            time.sleep(0.12)
            segunda = _ler(ttl=0.05, timeout=2.0)

        self.assertGreater(driver.sessions, sessoes)
        self.assertIsNotNone(segunda["generated_at"])
        self.assertGreaterEqual(segunda["generated_at"], primeira["generated_at"])
        self.assertNotEqual(segunda["generated_at"], primeira["generated_at"])

    def test_caches_de_tema_e_basico_sao_independentes(self):
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            _ler(timeout=2.0)
            sessoes = driver.sessions
            _ler(include_themes=True, timeout=2.0)

        self.assertGreater(driver.sessions, sessoes)


class Neo4jIndisponivelTest(BaseStatsTest):
    """Task 2.3 (correção do coordenador): falha não derruba a montagem."""

    def test_leitura_falhando_retorna_estado_indisponivel_sem_timestamp(self):
        with patch(
            "src.graph_analysis._get_driver",
            side_effect=ConnectionError("neo4j fora do ar"),
        ):
            with self.assertLogs("src.graph_analysis.corpus_stats", level="WARNING"):
                payload = _ler(timeout=1.0)

        self.assertFalse(payload["available"])
        self.assertIsNone(payload["generated_at"])
        for key in AGGREGATION_KEYS:
            self.assertIsNone(payload[key], f"{key} deveria estar sem contagem")

    def test_cache_fica_indisponivel_ate_a_primeira_leitura_bem_sucedida(self):
        with patch(
            "src.graph_analysis._get_driver",
            side_effect=ConnectionError("neo4j fora do ar"),
        ) as factory:
            with self.assertLogs("src.graph_analysis.corpus_stats", level="WARNING"):
                _ler(timeout=1.0)
                _ler(timeout=1.0)

            # Cache marcado como indisponível: nova chamada não repete a leitura.
            self.assertEqual(factory.call_count, 1)

            driver = _StatsDriver()
            with patch("src.graph_analysis._get_driver", return_value=driver):
                ainda_indisponivel = _ler(refresh=True, ttl=60.0, timeout=2.0)
                recuperada = _ler(ttl=60.0, timeout=2.0)

        self.assertTrue(ainda_indisponivel["available"])
        self.assertIsNotNone(ainda_indisponivel["generated_at"])
        self.assertTrue(recuperada["available"])
        self.assertIsNotNone(recuperada["by_type"])
        self.assertEqual(driver.sessions, 1)

    def test_banco_travado_devolve_rapido_sem_inventar_contagem(self):
        liberado = threading.Event()

        class _Travado:
            def session(self):
                liberado.wait(5.0)
                raise ConnectionError("neo4j travado")

        try:
            with patch("src.graph_analysis._get_driver", return_value=_Travado()):
                inicio = time.monotonic()
                payload = _ler(timeout=0.2)
                decorrido = time.monotonic() - inicio

                self.assertLess(decorrido, 3.0)
                self.assertFalse(payload["available"])
                self.assertIsNone(payload["generated_at"])
                for key in AGGREGATION_KEYS:
                    self.assertIsNone(payload[key])

                # Espera a thread de refresh terminar ainda com o patch
                # ativo, para não vazar thread (nem driver real) para os
                # próximos testes.
                liberado.set()
                for thread in threading.enumerate():
                    if thread.name == "corpus-stats-refresh":
                        thread.join(2.0)
        finally:
            liberado.set()
            for thread in threading.enumerate():
                if thread.name == "corpus-stats-refresh":
                    thread.join(2.0)

    def test_montagem_da_ui_continua_com_banco_indisponivel(self):
        """Simula a chamada feita na montagem da UI com o banco inacessível."""
        with patch(
            "src.graph_analysis._get_driver",
            side_effect=ConnectionError("neo4j fora do ar"),
        ):
            with self.assertLogs("src.graph_analysis.corpus_stats", level="WARNING"):
                payload = _ler(timeout=0.5)

        self.assertFalse(payload["available"])
        self.assertIsNone(payload["generated_at"])
        for key in AGGREGATION_KEYS:
            self.assertIsNone(payload[key])

    def test_modulo_nao_cria_servidor_http(self):
        fonte = os.path.join(_PROJECT_ROOT, "src", "graph_analysis", "corpus_stats.py")
        with open(fonte, encoding="utf-8") as fh:
            codigo = fh.read()

        proibido = (
            "http.server",
            "flask",
            "uvicorn",
            "fastapi",
            "BaseHTTPRequestHandler",
        )
        for termo in proibido:
            self.assertNotIn(termo, codigo)


class EstadoIndisponivelTransitorioTest(BaseStatsTest):
    """Fechamento do grupo B: indisponível é estado transitório, não dado.

    Verifica a cláusula de retry da spec: TTL curto e distinto
    (``DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0``), ``last_attempt_at`` e
    ``retry_at`` obrigatórios, retry na próxima leitura após o intervalo e
    nenhuma nova query a cada pintura enquanto o estado durar.
    """

    def _falhar(self):
        return patch(
            "src.graph_analysis._get_driver",
            side_effect=ConnectionError("neo4j fora do ar"),
        )

    def _indisponivel(self):
        with self._falhar():
            with self.assertLogs("src.graph_analysis.corpus_stats", level="WARNING"):
                return _ler(timeout=1.0)

    def test_estado_indisponivel_expoe_os_dois_campos_obrigatorios(self):
        payload = self._indisponivel()

        self.assertFalse(payload["available"])
        self.assertIsNone(payload["generated_at"])
        self.assertIsNotNone(payload["last_attempt_at"])
        self.assertIsNotNone(payload["retry_at"])

        ultimo = datetime.fromisoformat(payload["last_attempt_at"])
        retry = datetime.fromisoformat(payload["retry_at"])
        self.assertGreater(retry, ultimo)

    def test_ttl_do_indisponivel_e_o_nome_e_o_valor_da_spec(self):
        self.assertEqual(cs.DEFAULT_UNAVAILABLE_TTL_SECONDS, 10.0)
        self.assertNotEqual(
            cs.DEFAULT_UNAVAILABLE_TTL_SECONDS, cs.DEFAULT_TTL_SECONDS
        )

        payload = self._indisponivel()

        self.assertEqual(payload["ttl_seconds"], 10.0)
        self.assertNotEqual(payload["ttl_seconds"], cs.DEFAULT_TTL_SECONDS)

    def test_retry_reabilita_apos_o_intervalo_distinto(self):
        with patch.object(cs, "DEFAULT_UNAVAILABLE_TTL_SECONDS", 0.05):
            payload = self._indisponivel()
            self.assertFalse(payload["available"])
            self.assertEqual(payload["ttl_seconds"], 0.05)

            driver = _StatsDriver()
            with patch("src.graph_analysis._get_driver", return_value=driver):
                time.sleep(0.12)  # intervalo de retry expira
                reabilitada = _ler(ttl=60.0, timeout=2.0)

        self.assertTrue(reabilitada["available"])
        self.assertIsNotNone(reabilitada["generated_at"])
        self.assertIsNotNone(reabilitada["by_type"])
        self.assertIsNone(reabilitada["retry_at"])
        self.assertGreater(driver.sessions, 0)

    def test_resultado_negativo_nao_entra_no_cache_normal_sem_ttl(self):
        with patch.object(cs, "DEFAULT_UNAVAILABLE_TTL_SECONDS", 0.05):
            with self._falhar():
                with self.assertLogs(
                    "src.graph_analysis.corpus_stats", level="WARNING"
                ):
                    _ler(timeout=1.0)

            driver = _StatsDriver()
            with patch("src.graph_analysis._get_driver", return_value=driver):
                time.sleep(0.12)
                payload = _ler(ttl=60.0, timeout=2.0)

            # O estado expirou sozinho: a tentativa foi refeita e o cache
            # normal de contagens voltou a valer pelo TTL pedido.
            self.assertTrue(payload["available"])
            self.assertEqual(payload["ttl_seconds"], 60.0)

    def test_pinturas_repetidas_nao_refazem_a_query(self):
        with self._falhar() as factory:
            with self.assertLogs("src.graph_analysis.corpus_stats", level="WARNING"):
                for _ in range(3):
                    payload = _ler(timeout=1.0)
                    self.assertFalse(payload["available"])
                    self.assertIsNone(payload["generated_at"])

        self.assertEqual(factory.call_count, 1)

    def test_leitura_adiada_retorna_imediatamente_com_banco_travado(self):
        liberado = threading.Event()

        class _Travado:
            def session(self):
                liberado.wait(5.0)
                raise ConnectionError("neo4j travado")

        try:
            # O patch fica ativo enquanto a thread de refresh termina, para
            # ela não cair no driver real depois do contexto.
            with patch("src.graph_analysis._get_driver", return_value=_Travado()):
                inicio = time.monotonic()
                payload = _ler(timeout=0)
                decorrido = time.monotonic() - inicio

                self.assertLess(decorrido, 1.0)
                self.assertFalse(payload["available"])
                self.assertIsNone(payload["generated_at"])
                for key in AGGREGATION_KEYS:
                    self.assertIsNone(payload[key])

                liberado.set()
                for thread in threading.enumerate():
                    if thread.name == "corpus-stats-refresh":
                        thread.join(2.0)
        finally:
            liberado.set()
            for thread in threading.enumerate():
                if thread.name == "corpus-stats-refresh":
                    thread.join(2.0)


class FindingsReviewTest(BaseStatsTest):
    """Correções dos dois MEDIUMs do grupo B apontados na review.

    MEDIUM 1: timeout/boot devolviam ``retry_at=None`` (e o boot podia vir
    sem ``last_attempt_at``): a tentativa agora é registrada ANTES de iniciar
    a thread e o ``retry_at`` usa o mesmo deadline do cache negativo.

    MEDIUM 2: o timeout só limitava o join, não gravava cache negativo e a
    thread viva impedia o retry após o TTL: a indisponibilidade agora é
    guardada pelo prazo, o retry é liberado quando a tentativa vence e a
    publicação de tentativa vencida é descartada.
    """

    def test_timeout_grava_cache_negativo_com_retry_at_concreto(self):
        liberado = threading.Event()

        class _Lento:
            def session(self):
                liberado.wait(5.0)
                raise ConnectionError("neo4j lento")

        try:
            with patch("src.graph_analysis._get_driver", return_value=_Lento()):
                payload = _ler(timeout=0.1)
        finally:
            liberado.set()
            _junta_threads_refresh()

        self.assertFalse(payload["available"])
        self.assertIsNone(payload["generated_at"])
        self.assertIsNotNone(payload["last_attempt_at"])
        self.assertIsNotNone(payload["retry_at"])
        self.assertGreater(
            datetime.fromisoformat(payload["retry_at"]),
            datetime.fromisoformat(payload["last_attempt_at"]),
        )

        # Cache negativo gravado no timeout, com o MESMO deadline/ retry_at.
        entrada = cs._cache["themes=False"]
        self.assertFalse(entrada.payload["available"])
        self.assertEqual(entrada.payload["retry_at"], payload["retry_at"])
        self.assertEqual(
            entrada.payload["last_attempt_at"], payload["last_attempt_at"]
        )
        self.assertEqual(
            entrada.payload["ttl_seconds"], cs.DEFAULT_UNAVAILABLE_TTL_SECONDS
        )

    def test_cache_negativo_evita_nova_query_e_retry_e_liberado_apos_o_prazo(self):
        liberado = threading.Event()
        chamadas: list[float] = []

        class _Travado:
            def session(self):
                chamadas.append(time.monotonic())
                liberado.wait(10.0)
                raise ConnectionError("neo4j travado")

        try:
            with patch.object(cs, "DEFAULT_UNAVAILABLE_TTL_SECONDS", 0.3):
                with patch("src.graph_analysis._get_driver", return_value=_Travado()):
                    primeira = _ler(timeout=0.05)
                    self.assertFalse(primeira["available"])
                    self.assertIsNotNone(primeira["retry_at"])
                    self.assertEqual(len(chamadas), 1)

                    # Dentro do prazo: o cache negativo serve a leitura sem
                    # nova query (nada de refazer a cada pintura).
                    segunda = _ler(timeout=0.05)
                    self.assertFalse(segunda["available"])
                    self.assertEqual(len(chamadas), 1)
                    self.assertEqual(segunda["retry_at"], primeira["retry_at"])

                    # Prazo vencido: a thread anterior continua viva, mas o
                    # retry é liberado (uma nova tentativa é registrada).
                    time.sleep(0.35)
                    vivas = [
                        t
                        for t in threading.enumerate()
                        if t.name == "corpus-stats-refresh"
                    ]
                    self.assertGreaterEqual(len(vivas), 1)

                    terceira = _ler(timeout=0.05)
                    self.assertFalse(terceira["available"])
                    self.assertEqual(len(chamadas), 2)
                    self.assertIsNotNone(terceira["retry_at"])
                    self.assertNotEqual(terceira["retry_at"], primeira["retry_at"])
        finally:
            liberado.set()
            _junta_threads_refresh()

    def test_publicacao_de_tentativa_vencida_e_descartada(self):
        coordenado = _CoordenadoDriver()
        contagens_novas = {"Lei": 1, "Decreto": 1}

        try:
            with patch.object(cs, "DEFAULT_UNAVAILABLE_TTL_SECONDS", 0.05):
                with patch(
                    "src.graph_analysis._get_driver", return_value=coordenado
                ):
                    primeira = _ler(timeout=0.02)
                    self.assertFalse(primeira["available"])

                    time.sleep(0.08)  # tentativa 1 vence (leitura ainda presa)
                    segunda = _ler(timeout=1.0)
                    self.assertTrue(segunda["available"])
                    self.assertEqual(segunda["by_type"], contagens_novas)

                    # A leitura antiga termina tarde demais: resultado vencido.
                    coordenado.liberar()
                    _junta_threads_refresh()

                    terceira = _ler(ttl=60.0, timeout=0.1)
        finally:
            coordenado.liberar()
            _junta_threads_refresh()

        self.assertTrue(terceira["available"])
        self.assertEqual(
            terceira["by_type"],
            contagens_novas,
            "resultado da tentativa vencida sobrescreveu o cache",
        )


class RegistroTimeoutTest(BaseStatsTest):
    """FIX-R2 LOW: registrar no log o timeout que produz o indisponível."""

    @staticmethod
    def _lento(liberado):
        class _Lento:
            def session(self):
                liberado.wait(5.0)
                raise ConnectionError("neo4j lento")

        return _Lento()

    def test_timeout_registra_no_log_uma_vez_ao_guardar_a_indisponibilidade(self):
        liberado = threading.Event()
        try:
            with patch(
                "src.graph_analysis._get_driver",
                return_value=self._lento(liberado),
            ):
                with self.assertLogs(
                    "src.graph_analysis.corpus_stats", level="WARNING"
                ) as logs:
                    payload = _ler(timeout=0.03)

                self.assertFalse(payload["available"])
                mensagens = [registro.getMessage() for registro in logs.records]
                self.assertTrue(
                    any("expirou" in m and "0.030" in m for m in mensagens),
                    f"timeout nao registrado no log: {mensagens}",
                )

                # Leitura seguinte dentro do cache negativo não repete o log.
                with self.assertNoLogs(
                    "src.graph_analysis.corpus_stats", level="WARNING"
                ):
                    seguinte = _ler(timeout=0.03)

                self.assertFalse(seguinte["available"])
                self.assertEqual(seguinte["retry_at"], payload["retry_at"])
        finally:
            liberado.set()
            _junta_threads_refresh()

    def test_leitura_adiada_com_timeout_zero_continua_adiada_e_registra(self):
        liberado = threading.Event()
        try:
            with patch(
                "src.graph_analysis._get_driver",
                return_value=self._lento(liberado),
            ):
                with self.assertLogs(
                    "src.graph_analysis.corpus_stats", level="INFO"
                ) as logs:
                    inicio = time.monotonic()
                    payload = _ler(timeout=0)
                    decorrido = time.monotonic() - inicio

                # Leitura adiada preservada: retorno imediato, sem esperar o
                # banco, com a thread de fundo ainda em andamento.
                self.assertLess(decorrido, 1.0)
                self.assertFalse(payload["available"])
                self.assertIsNone(payload["generated_at"])
                self.assertIsNotNone(payload["retry_at"])
                mensagens = [registro.getMessage() for registro in logs.records]
                self.assertTrue(
                    any("adiada" in m for m in mensagens),
                    f"leitura adiada sem registro no log: {mensagens}",
                )
                vivas = [
                    thread
                    for thread in threading.enumerate()
                    if thread.name == "corpus-stats-refresh"
                ]
                self.assertGreaterEqual(len(vivas), 1)
        finally:
            liberado.set()
            _junta_threads_refresh()


def _caminhos_spec_corpus_stats():
    """Candidatos da spec delta, na ordem: change ativa, change arquivada, principal."""
    ativa = os.path.join(
        _PROJECT_ROOT,
        "openspec",
        "changes",
        "turn-evidence-and-corpus-stats",
        "specs",
        "corpus-statistics",
        "spec.md",
    )
    padrao = os.path.join(
        _PROJECT_ROOT,
        "openspec",
        "changes",
        "archive",
        "*turn-evidence-and-corpus-stats*",
        "specs",
        "corpus-statistics",
        "spec.md",
    )
    principal = os.path.join(
        _PROJECT_ROOT, "openspec", "specs", "corpus-statistics", "spec.md"
    )
    return (ativa,) + tuple(sorted(glob.glob(padrao))) + (principal,)


def _acha_spec_corpus_stats():
    """Primeiro candidato existente; sem nenhum, devolve o principal."""
    candidatos = _caminhos_spec_corpus_stats()
    return next((c for c in candidatos if os.path.exists(c)), candidatos[-1])


class DocumentacaoTest(BaseStatsTest):
    """Task 2.4: documentação x assinatura de saída x spec."""

    DOC = os.path.join(_PROJECT_ROOT, "docs", "corpus-statistics.md")

    def _documento(self):
        self.assertTrue(os.path.exists(self.DOC), "docs/corpus-statistics.md ausente")
        with open(self.DOC, encoding="utf-8") as fh:
            return fh.read()

    def _spec(self):
        caminho = _acha_spec_corpus_stats()
        self.assertTrue(os.path.exists(caminho), "delta da spec ausente")
        with open(caminho, encoding="utf-8") as fh:
            return fh.read()

    def test_documento_cobre_contagens_exclusao_ttl_e_timestamp(self):
        doc = self._documento()

        for termo in (
            "by_type",
            "by_agency",
            "by_source",
            "by_theme",
            "pag-",
            "not-",
            "TTL",
            "generated_at",
            "REGULAMENTA",
            "indispon",
            "last_attempt_at",
            "retry_at",
            "DEFAULT_UNAVAILABLE_TTL_SECONDS",
        ):
            self.assertIn(termo, doc, f"documentacao sem '{termo}'")

    def test_spec_doc_e_codigo_usam_o_mesmo_intervalo_de_retry(self):
        doc = self._documento()
        spec = self._spec()

        # Nome e valor reais da implementação, nos três lugares.
        self.assertEqual(cs.DEFAULT_UNAVAILABLE_TTL_SECONDS, 10.0)
        para_nome_e_valor = "DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0"
        for texto, origem in ((spec, "spec"), (doc, "docs")):
            self.assertIn("DEFAULT_UNAVAILABLE_TTL_SECONDS", texto, origem)
            self.assertIn("10.0", texto, origem)
            self.assertIn(para_nome_e_valor, texto, origem)

        # A spec não pode mais prometer "indisponível até a primeira
        # leitura bem-sucedida" sem o retry: a sentença foi substituída.
        self.assertNotIn(
            "O cache SHALL permanecer marcado como indisponível até a primeira "
            "leitura bem-sucedida",
            spec,
        )

        # Coerência: nada de constante antiga nem de "até reiniciar".
        self.assertNotIn("UNAVAILABLE_RETRY_SECONDS", doc)
        self.assertNotIn("UNAVAILABLE_RETRY_SECONDS", spec)
        self.assertNotIn("30s", doc)
        self.assertNotIn("restart", doc.lower())
        self.assertNotIn("até reiniciar", spec)

        # A spec declara retry/tentativa e os campos obrigatórios.
        baixo = spec.lower()
        self.assertTrue(
            "retry" in baixo or "tentativ" in baixo,
            "spec sem cláusula de retry/tentativa",
        )
        self.assertIn("last_attempt_at", spec)
        self.assertIn("retry_at", spec)

    def test_documento_registra_a_mesma_assinatura_retornada(self):
        doc = self._documento()
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            payload = _ler(include_themes=True, timeout=2.0)

        for key in payload:
            self.assertIn(key, doc, f"chave '{key}' documentada ausente")

    def test_spec_delta_tem_cenario_de_falha(self):
        spec = _acha_spec_corpus_stats()
        with open(spec, encoding="utf-8") as fh:
            texto = fh.read()

        self.assertIn("estado indisponível", texto)
        self.assertIn("sem contagens e sem timestamp de geração", texto)
        self.assertIn("apenas em log", texto)


class IntegracaoUITest(BaseStatsTest):
    """Task 2.5: montagem da UI e independência do fluxo offline."""

    def test_cmd_ui_chama_as_estatisticas_durante_a_montagem(self):
        caminho = os.path.join(_PROJECT_ROOT, "main.py")
        with open(caminho, encoding="utf-8") as fh:
            arvore = ast.parse(fh.read())

        cmd_ui = next(
            (
                no
                for no in arvore.body
                if isinstance(no, ast.FunctionDef) and no.name == "cmd_ui"
            ),
            None,
        )
        self.assertIsNotNone(cmd_ui, "funcao cmd_ui ausente de main.py")

        importes = [
            no
            for no in ast.walk(cmd_ui)
            if isinstance(no, ast.ImportFrom) and no.module == "src.graph_analysis"
        ]
        self.assertTrue(
            any(
                "get_corpus_stats" in [alias.name for alias in imp.names]
                for imp in importes
            ),
            "cmd_ui nao importa get_corpus_stats de src.graph_analysis",
        )

        chamadas = [
            no
            for no in ast.walk(cmd_ui)
            if isinstance(no, ast.Call)
            and isinstance(no.func, ast.Name)
            and no.func.id == "get_corpus_stats"
        ]
        self.assertEqual(
            len(chamadas), 1, "cmd_ui deve chamar get_corpus_stats uma vez"
        )

        timeouts = [
            kw.value.value for kw in chamadas[0].keywords if kw.arg == "timeout"
        ]
        self.assertEqual(
            timeouts, [0], "a chamada na montagem deve ser adiada (timeout=0)"
        )

    def test_solicitacao_entrega_contagens_do_neo4j_com_timestamp(self):
        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            payload = _ler(ttl=60.0, timeout=2.0)

        self.assertTrue(payload["available"])
        self.assertIsNotNone(payload["generated_at"])
        self.assertIsNotNone(payload["last_attempt_at"])
        self.assertIsNone(payload["retry_at"])
        self.assertEqual(payload["by_type"]["Lei"], 3)
        self.assertNotIn("Pagina", payload["by_type"])
        self.assertGreater(driver.sessions, 0)

    @unittest.skipUnless(
        importlib.util.find_spec("gradio") is not None,
        "gradio nao instalado neste ambiente",
    )
    def test_build_ui_monta_com_neo4j_indisponivel(self):
        with patch(
            "src.graph_analysis._get_driver",
            side_effect=ConnectionError("neo4j fora do ar"),
        ):
            from src.ui import build_ui

            inicio = time.monotonic()
            demo = build_ui()
            decorrido = time.monotonic() - inicio

        self.assertIsNotNone(demo)
        self.assertLess(decorrido, 10.0)

    def test_estatisticas_independentes_da_analise_offline(self):
        from src.graph_analysis import topology

        class _TopoRows(_Rows):
            pass

        class _TopoSession:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def run(self, query, **params):
                if "labels(n)" in query:
                    return _TopoRows([{"labels": ["Norma"], "count": 7}])
                if "type(r) AS type" in query:
                    return _TopoRows([{"type": "REGULAMENTA", "count": 3}])
                if "density_directed" in query:
                    return _TopoRows(
                        [{"density_directed": 0.5, "n_nodes": 7, "n_rels": 3}]
                    )
                return _TopoRows([])

        class _TopoDriver:
            def session(self):
                return _TopoSession()

        with tempfile.TemporaryDirectory() as tmp:
            saida = os.path.join(tmp, "graph_stats.json")
            with patch(
                "src.graph_analysis.topology._get_driver", return_value=_TopoDriver()
            ):
                stats = topology.collect_basic_stats(output_path=saida)

            with open(saida, encoding="utf-8") as fh:
                gravado = json.load(fh)

        self.assertEqual(stats["node_counts"], {"Norma": 7})
        self.assertEqual(gravado["rel_counts"], {"REGULAMENTA": 3})
        self.assertIn("wcc_norma", gravado)

        # A leitura de estatísticas usa as próprias consultas do corpus.
        self.assertNotEqual(cs.BY_TYPE_QUERY, topology.NODE_COUNT_QUERY)

    def test_estatisticas_nao_escrevem_o_relatorio_offline_de_topologia(self):
        relatorio = os.path.join(_PROJECT_ROOT, "data", "eval", "graph_stats.json")
        antes = os.path.getmtime(relatorio)

        driver = _StatsDriver()
        with patch("src.graph_analysis._get_driver", return_value=driver):
            _ler(timeout=2.0)

        self.assertEqual(os.path.getmtime(relatorio), antes)

        from src.graph_analysis import topology

        self.assertTrue(hasattr(topology, "collect_basic_stats"))
        self.assertTrue(callable(topology.collect_basic_stats))


if __name__ == "__main__":
    unittest.main()
