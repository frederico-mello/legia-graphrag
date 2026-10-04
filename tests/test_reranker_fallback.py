"""Testes da change `add-reranker-fallback`.

Cobre, deterministicamente (HTTP mockado, sem rede):

- configuração do ZeroEntropy e da Cohere com defaults em ambiente sem valores;
- retry/backoff limitados do primário (429/5xx/timeout/conexão) e ausência de
  retry em erro não transitório;
- contrato HTTP do cliente Cohere v2 (`POST /v2/rerank`) e limite de 1.000
  documentos;
- ordem da cascata (primário saudável, falha final, fallback desabilitado,
  credencial ausente, falha dupla);
- mapeamento por índices retornados sem comparar scores entre backends;
- retorno explícito `RerankResult` (chunks/backend/reason) e logs fiéis dos
  consumidores `hybrid.py`/`agent.py` sem consulta, documentos, payloads ou
  chaves;
- documentação operacional e gate de produção opt-in (DPA/retenção/região);
- regressões da revisão: resposta primária sem associação válida vai para a
  cascata, log de conclusão só após aplicação validada, configuração sem
  validação semântica nunca aborta a consulta e teto de 1.000 documentos.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

os.environ.setdefault("NEO4J_PASSWORD", "test")
os.environ.setdefault("OPENROUTER_API_KEY", "test")

from src.retrieval import reranker as rr  # noqa: E402
from src.retrieval.reranker import (  # noqa: E402
    BACKEND_COHERE,
    BACKEND_SKIPPED,
    BACKEND_ZEROENTROPY,
    CohereReranker,
    RerankResult,
    Reranker,
    ZeroEntropyReranker,
    REASON_FALLBACK_DISABLED,
    REASON_FALLBACK_FAILED,
    REASON_FALLBACK_NO_CREDENTIAL,
    REASON_NO_DOCUMENTS,
)

ENV_KEYS = [
    "ZEROENTROPY_API_KEY",
    "ZEROENTROPY_API_URL",
    "ZEROENTROPY_RERANK_MODEL",
    "ZEROENTROPY_RERANK_LATENCY",
    "ZEROENTROPY_RERANK_MAX_ATTEMPTS",
    "ZEROENTROPY_RERANK_TIMEOUT",
    "ZEROENTROPY_RERANK_BACKOFF_BASE",
    "ZEROENTROPY_RERANK_BACKOFF_MAX",
    "COHERE_API_KEY",
    "COHERE_RERANK_URL",
    "COHERE_RERANK_MODEL",
    "COHERE_RERANK_TIMEOUT",
    "COHERE_RERANK_MAX_DOCUMENTS",
    "RERANK_FALLBACK_ENABLED",
]

PRIMARY_URL = "https://api.zeroentropy.dev/v1/models/rerank"
COHERE_URL = "https://api.cohere.com/v2/rerank"


def clean_env(**overrides):
    """Ambiente sem as variaveis do reranker (mais overrides)."""
    base = {k: v for k, v in os.environ.items() if k not in ENV_KEYS}
    base.update(overrides)
    return patch.dict(os.environ, base, clear=True)


def fake_response(status=200, data=None, json_error=False):
    resp = MagicMock()
    resp.status_code = status
    if json_error:
        resp.json.side_effect = ValueError("json invalido")
    else:
        resp.json.return_value = data
    return resp


def primary_payload(order):
    return {
        "results": [{"index": i, "relevance_score": s} for i, s in order],
        "total_tokens": 12,
        "actual_latency_mode": "fast",
    }


def cohere_payload(order):
    return {
        "id": "rerank-1",
        "results": [{"index": i, "relevance_score": s} for i, s in order],
    }


def make_chunks(n=3, marker=""):
    return [
        {"id": f"c{i}", "texto": f"{marker}texto do chunk {i}", "norma_id": f"n{i}"}
        for i in range(n)
    ]


def build_reranker(
    primary_key="sk-ze-teste",
    primary_attempts=3,
    fallback_enabled=False,
    cohere_key=None,
    timeout=60.0,
    backoff_base=0.5,
    backoff_max=4.0,
    **primary_kwargs,
):
    primary = ZeroEntropyReranker(
        api_key=primary_key,
        max_attempts=primary_attempts,
        timeout=timeout,
        backoff_base=backoff_base,
        backoff_max=backoff_max,
        **primary_kwargs,
    )
    fallback = CohereReranker(api_key=cohere_key or "", enabled=fallback_enabled)
    return Reranker(primary=primary, fallback=fallback)


class ConfiguracaoTest(unittest.TestCase):
    """1.1 — configuracao independente com defaults em ambiente limpo."""

    def test_defaults_sem_variaveis_de_ambiente(self):
        with clean_env():
            primary = ZeroEntropyReranker(api_key="sk")
            fallback = CohereReranker()

        self.assertEqual(primary.max_attempts, 3)
        self.assertEqual(primary.timeout, 60.0)
        self.assertEqual(primary.backoff_base, 0.5)
        self.assertEqual(primary.backoff_max, 4.0)
        self.assertEqual(primary.model, "zerank-2")
        self.assertEqual(primary.latency, "fast")
        self.assertEqual(primary.api_url, "https://api.zeroentropy.dev")

        self.assertFalse(fallback.enabled)
        self.assertEqual(fallback.url, COHERE_URL)
        self.assertEqual(fallback.model, "rerank-v4.0-fast")
        self.assertEqual(fallback.timeout, 30.0)
        self.assertEqual(fallback.max_documents, 1000)

    def test_configuracao_lida_do_ambiente(self):
        env = clean_env(
            ZEROENTROPY_RERANK_MAX_ATTEMPTS="5",
            ZEROENTROPY_RERANK_TIMEOUT="12.5",
            ZEROENTROPY_RERANK_BACKOFF_BASE="2",
            ZEROENTROPY_RERANK_BACKOFF_MAX="8",
            ZEROENTROPY_RERANK_MODEL="zerank-x",
            RERANK_FALLBACK_ENABLED="true",
            COHERE_API_KEY="chave-cohere",
            COHERE_RERANK_MODEL="rerank-v3.5",
            COHERE_RERANK_MAX_DOCUMENTS="250",
        )
        with env:
            primary = ZeroEntropyReranker(api_key="sk")
            fallback = CohereReranker()

        self.assertEqual(primary.max_attempts, 5)
        self.assertEqual(primary.timeout, 12.5)
        self.assertEqual(primary.backoff_base, 2.0)
        self.assertEqual(primary.backoff_max, 8.0)
        self.assertEqual(primary.model, "zerank-x")
        self.assertTrue(fallback.enabled)
        self.assertEqual(fallback.api_key, "chave-cohere")
        self.assertEqual(fallback.model, "rerank-v3.5")
        self.assertEqual(fallback.max_documents, 250)

    def test_valor_invalido_cai_no_default(self):
        with clean_env(ZEROENTROPY_RERANK_MAX_ATTEMPTS="abc"):
            primary = ZeroEntropyReranker(api_key="sk")
        self.assertEqual(primary.max_attempts, 3)

    def test_configuracoes_sao_independentes(self):
        """Config do primário não pode vazar para o secundário (e vice-versa)."""
        with clean_env(
            ZEROENTROPY_RERANK_MAX_ATTEMPTS="7",
            ZEROENTROPY_RERANK_TIMEOUT="9",
        ):
            primary = ZeroEntropyReranker(api_key="sk")
            fallback = CohereReranker()

        self.assertEqual(primary.max_attempts, 7)
        self.assertFalse(hasattr(fallback, "max_attempts"))
        self.assertEqual(fallback.timeout, 30.0)

    def test_fallback_e_opt_in_por_padrao(self):
        """4.2 — em produção o fallback só existe se habilitar explicitamente."""
        with clean_env():
            self.assertFalse(CohereReranker().enabled)
            self.assertFalse(CohereReranker(enabled=None).enabled)
        with clean_env(RERANK_FALLBACK_ENABLED="false"):
            self.assertFalse(CohereReranker().enabled)
        with clean_env(RERANK_FALLBACK_ENABLED="1"):
            self.assertTrue(CohereReranker().enabled)


class RetryPrimarioTest(unittest.TestCase):
    """1.2 — retry somente para erros transitórios, com backoff limitado."""

    def _reranker(self, **kwargs):
        return build_reranker(fallback_enabled=False, **kwargs)

    def test_recupera_no_primario_apos_503(self):
        posts = [
            fake_response(503),
            fake_response(200, primary_payload([(1, 0.9), (0, 0.8), (2, 0.7)])),
        ]
        reranker = self._reranker()
        with patch.object(rr.requests, "post", side_effect=posts) as post, patch.object(
            rr, "_sleep"
        ) as sleep:
            result = reranker.rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(result.backend, BACKEND_ZEROENTROPY)
        self.assertTrue(result.applied)
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(0.5)
        # Primário saudável após retry: a cascata nunca é acionada.
        for c in post.call_args_list:
            self.assertEqual(c.args[0], PRIMARY_URL)

    def test_429_e_transitorio(self):
        posts = [fake_response(429), fake_response(200, primary_payload([(0, 0.9)]))]
        with patch.object(rr.requests, "post", side_effect=posts) as post, patch.object(
            rr, "_sleep"
        ) as sleep:
            result = self._reranker().rerank("consulta", make_chunks(), top_k=1)

        self.assertEqual(result.backend, BACKEND_ZEROENTROPY)
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(0.5)

    def test_timeout_e_transitorio(self):
        import requests as requests_lib

        posts = [requests_lib.exceptions.Timeout(), fake_response(200, primary_payload([(0, 0.9)]))]
        with patch.object(rr.requests, "post", side_effect=posts) as post, patch.object(
            rr, "_sleep"
        ):
            result = self._reranker().rerank("consulta", make_chunks(), top_k=1)

        self.assertEqual(result.backend, BACKEND_ZEROENTROPY)
        self.assertEqual(post.call_count, 2)

    def test_erro_de_conexao_e_transitorio(self):
        import requests as requests_lib

        posts = [
            requests_lib.exceptions.ConnectionError(),
            fake_response(200, primary_payload([(0, 0.9)])),
        ]
        with patch.object(rr.requests, "post", side_effect=posts) as post, patch.object(
            rr, "_sleep"
        ):
            result = self._reranker().rerank("consulta", make_chunks(), top_k=1)

        self.assertEqual(result.backend, BACKEND_ZEROENTROPY)
        self.assertEqual(post.call_count, 2)

    def test_sem_retry_em_4xx_nao_transitorio(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(404)
        ) as post, patch.object(rr, "_sleep") as sleep:
            result = self._reranker().rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(post.call_count, 1)
        sleep.assert_not_called()
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_DISABLED)

    def test_esgotamento_de_tentativas(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(503)
        ) as post, patch.object(rr, "_sleep") as sleep:
            result = self._reranker(primary_attempts=3).rerank(
                "consulta", make_chunks(), top_k=3
            )

        self.assertEqual(post.call_count, 3)
        delays = [c.args[0] for c in sleep.call_args_list]
        self.assertEqual(delays, [0.5, 1.0])
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_DISABLED)

    def test_backoff_respeita_teto(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(500)
        ) as post, patch.object(rr, "_sleep") as sleep:
            self._reranker(
                primary_attempts=4, backoff_base=100.0, backoff_max=4.0
            ).rerank("consulta", make_chunks(), top_k=3)

        delays = [c.args[0] for c in sleep.call_args_list]
        self.assertEqual(delays, [4.0, 4.0, 4.0])
        self.assertEqual(post.call_count, 4)

    def test_numero_de_tentativas_e_configuravel(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(503)
        ) as post, patch.object(rr, "_sleep"):
            self._reranker(primary_attempts=5).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(post.call_count, 5)

    def test_erro_nao_transitorio_encerra_tentativas(self):
        """Resposta malformada não é repetida, mas segue para a cascata."""
        posts = [
            fake_response(200, {}),
            fake_response(200, {"results": [{"index": 0, "relevance_score": 0.9}]}),
        ]
        with patch.object(
            rr.requests, "post", side_effect=posts
        ) as post, patch.object(rr, "_sleep") as sleep:
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=1)

        self.assertEqual(post.call_count, 2)
        sleep.assert_not_called()
        self.assertEqual(result.backend, BACKEND_COHERE)


class ContratoCohereTest(unittest.TestCase):
    """2.1 — URL, autenticação, payload e limite de 1.000 documentos."""

    def test_contrato_http(self):
        # Primario sem credencial: a unica chamada e a da Cohere.
        reranker = build_reranker(
            primary_key="", fallback_enabled=True, cohere_key="chave-cohere"
        )
        with patch.object(
            rr.requests, "post", return_value=fake_response(200, cohere_payload([(0, 0.9)]))
        ) as post:
            reranker.rerank("consulta juridica", make_chunks(2), top_k=2)

        post.assert_called_once()
        args, kwargs = post.call_args
        self.assertEqual(args[0], COHERE_URL)
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer chave-cohere")
        self.assertEqual(kwargs["timeout"], 30.0)
        payload = kwargs["json"]
        self.assertEqual(payload["model"], "rerank-v4.0-fast")
        self.assertEqual(payload["query"], "consulta juridica")
        self.assertEqual(payload["documents"], ["texto do chunk 0", "texto do chunk 1"])
        self.assertEqual(payload["top_n"], 2)
        self.assertNotIn("latency", payload)

    def test_limite_de_1000_documentos(self):
        chunks = make_chunks(1200)
        reranker = build_reranker(
            primary_key="", fallback_enabled=True, cohere_key="k"
        )
        with patch.object(
            rr.requests, "post", return_value=fake_response(200, cohere_payload([(0, 0.9)]))
        ) as post:
            result = reranker.rerank("consulta", chunks, top_k=5)

        payload = post.call_args.kwargs["json"]
        self.assertEqual(len(payload["documents"]), 1000)
        self.assertEqual(payload["top_n"], 5)
        # A associação documento->chunk sobrevive ao corte.
        self.assertEqual(result.chunks[0]["id"], "c0")
        self.assertEqual(result.backend, BACKEND_COHERE)

    def test_limite_configuravel(self):
        with clean_env(COHERE_RERANK_MAX_DOCUMENTS="3"):
            fallback = CohereReranker(api_key="k", enabled=True)
        self.assertEqual(fallback.max_documents, 3)


class CascataTest(unittest.TestCase):
    """2.2 — ordem das chamadas e flags opt-in/credencial."""

    def test_primario_saudavel_nunca_chama_cohere(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(200, primary_payload([(0, 0.9)]))
        ) as post:
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.args[0], PRIMARY_URL)
        self.assertEqual(result.backend, BACKEND_ZEROENTROPY)

    def test_falha_final_chama_somente_cohere_habilitada(self):
        def side_effect(url, **kwargs):
            if url == COHERE_URL:
                return fake_response(200, cohere_payload([(2, 0.9), (0, 0.8), (1, 0.7)]))
            return fake_response(503)

        with patch.object(rr.requests, "post", side_effect=side_effect) as post, patch.object(
            rr, "_sleep"
        ):
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=3)

        urls = [c.args[0] for c in post.call_args_list]
        self.assertEqual(urls, [PRIMARY_URL] * 3 + [COHERE_URL])
        self.assertEqual(result.backend, BACKEND_COHERE)

    def test_fallback_desabilitado_nao_chama_cohere(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(503)
        ) as post, patch.object(rr, "_sleep"):
            result = build_reranker(
                primary_attempts=2, fallback_enabled=False
            ).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(post.call_count, 2)
        for c in post.call_args_list:
            self.assertEqual(c.args[0], PRIMARY_URL)
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_DISABLED)

    def test_credencial_ausente_nao_chama_cohere(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(503)
        ) as post, patch.object(rr, "_sleep"):
            result = build_reranker(
                primary_attempts=2, fallback_enabled=True, cohere_key=""
            ).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(post.call_count, 2)
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_NO_CREDENTIAL)

    def test_primario_sem_credencial_vai_direto_para_cohere(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(200, cohere_payload([(1, 0.9), (0, 0.8)]))
        ) as post:
            result = build_reranker(
                primary_key="", fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(2), top_k=2)

        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.args[0], COHERE_URL)
        self.assertEqual(result.backend, BACKEND_COHERE)

    def test_sem_credencial_de_nenhum_backend(self):
        with patch.object(rr.requests, "post") as post:
            result = build_reranker(primary_key="", fallback_enabled=False).rerank(
                "consulta", make_chunks(), top_k=3
            )

        post.assert_not_called()
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_DISABLED)


class OrdenacaoCohereTest(unittest.TestCase):
    """2.3 — mapeamento por índices, sem comparar scores entre provedores."""

    def _run(self, order, chunks=None, top_k=3):
        chunks = chunks or make_chunks()
        with patch.object(
            rr.requests, "post", return_value=fake_response(200, cohere_payload(order))
        ) as post:
            result = build_reranker(
                primary_key="", fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", chunks, top_k=top_k)
        # O primario nao participa: a ordenacao vem mesmo da Cohere.
        self.assertEqual(post.call_args.args[0], COHERE_URL)
        return result

    def test_ordena_pela_sequencia_retornada(self):
        chunks = make_chunks()
        result = self._run([(2, 0.9), (0, 0.8), (1, 0.7)], chunks=chunks, top_k=3)

        self.assertEqual([c["id"] for c in result.chunks], ["c2", "c0", "c1"])
        self.assertEqual([c["rerank_rank"] for c in result.chunks], [1, 2, 3])
        self.assertEqual(
            [c["rerank_score"] for c in result.chunks], [0.9, 0.8, 0.7]
        )
        self.assertEqual([c["original_rank"] for c in result.chunks], [3, 1, 2])

    def test_metadados_preservados_e_original_intacto(self):
        chunks = make_chunks()
        original_snapshot = [dict(c) for c in chunks]
        result = self._run([(1, 0.9), (2, 0.8), (0, 0.7)], chunks=chunks, top_k=3)

        self.assertEqual(chunks, original_snapshot)
        for chunk in result.chunks:
            self.assertIn("norma_id", chunk)
            self.assertIn("texto", chunk)
            self.assertIn("rerank_score", chunk)
            self.assertIn("rerank_rank", chunk)
            self.assertIn("original_rank", chunk)

    def test_indice_invalido_nao_desloca_associacao(self):
        result = self._run([(99, 0.9), (-1, 0.8), (1, 0.7)], top_k=3)

        ids = [c["id"] for c in result.chunks]
        self.assertEqual(ids[0], "c1")
        self.assertEqual(result.chunks[0]["rerank_score"], 0.7)
        # Os demais mantêm a ordem original e score 0.0 (nenhum score emprestado).
        self.assertEqual(ids[1:], ["c0", "c2"])
        self.assertEqual([c["rerank_score"] for c in result.chunks[1:]], [0.0, 0.0])

    def test_resposta_parcial_preserva_associacao(self):
        result = self._run([(2, 0.95)], top_k=3)

        ids = [c["id"] for c in result.chunks]
        self.assertEqual(ids, ["c2", "c0", "c1"])
        self.assertEqual(result.chunks[0]["rerank_score"], 0.95)

    def test_indice_duplicado_ignorado(self):
        result = self._run([(1, 0.9), (1, 0.1), (0, 0.5)], top_k=3)

        ids = [c["id"] for c in result.chunks]
        self.assertEqual(ids[0], "c1")
        self.assertEqual(ids.count("c1"), 1)
        self.assertEqual(result.chunks[0]["rerank_score"], 0.9)

    def test_limite_top_k(self):
        result = self._run([(0, 0.9), (1, 0.8), (2, 0.7)], top_k=2)

        self.assertEqual(len(result.chunks), 2)
        self.assertEqual([c["rerank_rank"] for c in result.chunks], [1, 2])

    def test_top_k_do_primario_tambem_e_limitado(self):
        with patch.object(
            rr.requests,
            "post",
            return_value=fake_response(200, primary_payload([(0, 0.9), (1, 0.8), (2, 0.7)])),
        ) as post:
            result = build_reranker().rerank("consulta", make_chunks(), top_k=2)

        self.assertEqual(post.call_args.kwargs["json"]["top_n"], 2)
        self.assertEqual(len(result.chunks), 2)


class FalhaDuplaTest(unittest.TestCase):
    """2.4 / 3.1 — chunks originais e estado `skipped` sem interrupção."""

    def test_falha_dupla_devolve_chunks_originais(self):
        def side_effect(url, **kwargs):
            return fake_response(503 if url == PRIMARY_URL else 500)

        chunks = make_chunks()
        with patch.object(rr.requests, "post", side_effect=side_effect) as post, patch.object(
            rr, "_sleep"
        ):
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", chunks, top_k=3)

        self.assertEqual(post.call_count, 4)
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_FAILED)
        self.assertEqual(result.chunks, chunks)
        self.assertFalse(result.applied)

    def test_resposta_invalida_da_cohere_vira_skipped(self):
        def side_effect(url, **kwargs):
            if url == COHERE_URL:
                return fake_response(200, {"results": []})
            return fake_response(503)

        chunks = make_chunks()
        with patch.object(rr.requests, "post", side_effect=side_effect), patch.object(
            rr, "_sleep"
        ):
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", chunks, top_k=3)

        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_FAILED)
        self.assertEqual(result.chunks, chunks)

    def test_json_invalido_da_cohere_vira_skipped(self):
        def side_effect(url, **kwargs):
            if url == COHERE_URL:
                return fake_response(200, json_error=True)
            return fake_response(503)

        with patch.object(rr.requests, "post", side_effect=side_effect), patch.object(
            rr, "_sleep"
        ):
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_FAILED)

    def test_chunks_vazios_sao_skipped(self):
        with patch.object(rr.requests, "post") as post:
            result = build_reranker().rerank("consulta", [], top_k=3)

        post.assert_not_called()
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_NO_DOCUMENTS)

    def test_chunks_sem_texto_sao_skipped(self):
        chunks = [{"id": "a"}, {"id": "b"}]
        with patch.object(rr.requests, "post") as post:
            result = build_reranker().rerank("consulta", chunks, top_k=3)

        post.assert_not_called()
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.chunks, chunks)

    def test_estados_das_tres_rotas(self):
        """3.1 — sucesso primário, sucesso secundário e falha dupla."""
        with patch.object(
            rr.requests, "post", return_value=fake_response(200, primary_payload([(0, 0.9)]))
        ):
            primario = build_reranker(
                fallback_enabled=True, cohere_key="k"
            ).rerank("consulta", make_chunks(), top_k=1)

        def cascade(url, **kwargs):
            if url == COHERE_URL:
                return fake_response(200, cohere_payload([(0, 0.9)]))
            return fake_response(503)

        with patch.object(rr.requests, "post", side_effect=cascade), patch.object(
            rr, "_sleep"
        ):
            secundario = build_reranker(
                fallback_enabled=True, cohere_key="k"
            ).rerank("consulta", make_chunks(), top_k=1)

        with patch.object(rr.requests, "post", return_value=fake_response(503)), patch.object(
            rr, "_sleep"
        ):
            falha_dupla = build_reranker(
                fallback_enabled=True, cohere_key="k"
            ).rerank("consulta", make_chunks(), top_k=1)

        self.assertEqual(
            (primario.backend, primario.reason), (BACKEND_ZEROENTROPY, None)
        )
        self.assertEqual(
            (secundario.backend, secundario.reason), (BACKEND_COHERE, None)
        )
        self.assertEqual(
            (falha_dupla.backend, falha_dupla.reason),
            (BACKEND_SKIPPED, REASON_FALLBACK_FAILED),
        )


class ConsumidoresTest(unittest.TestCase):
    """3.2 / 3.3 — consumidores usam o retorno explícito e logam fielmente."""

    def _stub(self, backend, chunks, reason=None):
        stub = MagicMock()
        stub.rerank.return_value = RerankResult(chunks=chunks, backend=backend, reason=reason)
        return stub

    def test_hybrid_graph_loga_backend_aplicado(self):
        from src.retrieval import hybrid as h

        chunks = make_chunks()
        stub = self._stub(BACKEND_COHERE, list(reversed(chunks)))
        with patch.object(h, "get_reranker", return_value=stub):
            with self.assertLogs("src.retrieval.hybrid", level="INFO") as cm:
                out = h._apply_graph_reranker(chunks, "consulta", 3)

        self.assertEqual(out, list(reversed(chunks)))
        text = "\n".join(cm.output)
        self.assertIn("aplicado pelo backend cohere", text)
        self.assertNotIn("aplicado pelo backend zeroentropy", text)
        self.assertNotIn("reranking pulado", text)

    def test_hybrid_graph_loga_pulado_sem_alegar_sucesso(self):
        from src.retrieval import hybrid as h

        chunks = make_chunks()
        stub = self._stub(BACKEND_SKIPPED, chunks, REASON_FALLBACK_FAILED)
        with patch.object(h, "get_reranker", return_value=stub):
            with self.assertLogs("src.retrieval.hybrid", level="WARNING") as cm:
                out = h._apply_graph_reranker(chunks, "consulta", 3)

        self.assertEqual(out, chunks)
        text = "\n".join(cm.output)
        self.assertIn("reranking pulado", text)
        self.assertIn(REASON_FALLBACK_FAILED, text)
        self.assertNotIn("aplicado", text)

    def test_hybrid_loga_skipped_quando_sem_configuracao(self):
        from src.retrieval import hybrid as h

        chunks = make_chunks()
        stub = self._stub(BACKEND_SKIPPED, chunks, REASON_FALLBACK_DISABLED)
        with patch.object(h, "get_reranker", return_value=stub):
            with self.assertLogs("src.retrieval.hybrid", level="DEBUG") as cm:
                out = h._apply_hybrid_reranking(
                    "consulta",
                    [{"id": "v1", "score": 0.9, "texto": "vec 1"}],
                    [{"id": "g1", "graph_score": 0.8, "texto": "gra 1"}],
                    0.6,
                    0.4,
                    5,
                )

        self.assertEqual(out, chunks)
        text = "\n".join(cm.output)
        self.assertIn("reranking pulado", text)
        self.assertNotIn("aplicado", text)

    def test_hybrid_cascata_real_loga_zeroentropy(self):
        """Consumidor + cascata real: primário ok => loga zeroentropy."""
        from src.retrieval import hybrid as h

        with clean_env(ZEROENTROPY_API_KEY="sk-ze-teste"), patch.object(
            rr, "_reranker", None
        ), patch.object(
            rr.requests, "post", return_value=fake_response(200, primary_payload([(0, 0.9)]))
        ):
            with self.assertLogs("src.retrieval.hybrid", level="INFO") as cm:
                out = h._apply_graph_reranker(make_chunks(), "consulta", 3)

        self.assertIn("aplicado pelo backend zeroentropy", "\n".join(cm.output))
        self.assertEqual(len(out), 3)

    def test_agent_loga_backend_aplicado(self):
        from src.retrieval import agent

        chunks = make_chunks()
        stub = self._stub(BACKEND_COHERE, chunks)
        state = {"alpha": 0.6, "beta": 0.4, "top_k": 5}
        vector = [{"id": "v1", "score": 0.9, "texto": "vec"}]
        graph = [{"id": "g1", "graph_score": 0.8, "texto": "gra"}]

        with patch.object(rr, "get_reranker", return_value=stub):
            with self.assertLogs("src.retrieval.agent", level="INFO") as cm:
                agent._combine_and_rerank(state, "consulta", vector, graph)

        self.assertEqual(state["hybrid_chunks"], chunks)
        text = "\n".join(cm.output)
        self.assertIn("aplicado pelo backend cohere", text)
        self.assertNotIn("reranking pulado", text)

    def test_agent_loga_pulado_sem_alegar_sucesso(self):
        from src.retrieval import agent

        chunks = make_chunks()
        stub = self._stub(BACKEND_SKIPPED, chunks, REASON_FALLBACK_FAILED)
        state = {"alpha": 0.6, "beta": 0.4, "top_k": 5}
        vector = [{"id": "v1", "score": 0.9, "texto": "vec"}]
        graph = [{"id": "g1", "graph_score": 0.8, "texto": "gra"}]

        with patch.object(rr, "get_reranker", return_value=stub):
            with self.assertLogs("src.retrieval.agent", level="WARNING") as cm:
                agent._combine_and_rerank(state, "consulta", vector, graph)

        self.assertEqual(state["hybrid_chunks"], chunks)
        text = "\n".join(cm.output)
        self.assertIn("reranking pulado", text)
        self.assertNotIn("aplicado", text)

    def test_consumidores_nao_usam_o_retorno_antigo(self):
        """Nenhum consumidor trata o retorno de rerank como lista crua."""
        antigos = [
            "[graph] Zerank-2 reranking aplicado",
            "[hybrid] Zerank-2 reranking aplicado",
            "[retrieve] Zerank-2 applied",
        ]
        for rel in ("src/retrieval/hybrid.py", "src/retrieval/agent.py"):
            with open(os.path.join(_ROOT, rel)) as fh:
                source = fh.read()
            self.assertIn("log_rerank_result", source, rel)
            self.assertIn("resultado.chunks", source, rel)
            for texto in antigos:
                self.assertNotIn(texto, source, rel)

    def test_logs_nao_expoem_query_documentos_payloads_ou_chaves(self):
        query = "SEGREDO_DA_CONSULTA 12345"
        chunks = make_chunks(3, marker="SEGREDO_DO_DOCUMENTO ")

        def side_effect(url, **kwargs):
            if url == COHERE_URL:
                return fake_response(500)
            return fake_response(503)

        with patch.object(rr.requests, "post", side_effect=side_effect), patch.object(
            rr, "_sleep"
        ):
            reranker = build_reranker(
                primary_key="sk-ze-SEGRET0",
                fallback_enabled=True,
                cohere_key="chave-cohere-SEGRET0",
            )
            with self.assertLogs(level="DEBUG") as cm:
                result = reranker.rerank(query, chunks, top_k=3)

        self.assertEqual(result.backend, BACKEND_SKIPPED)
        text = "\n".join(cm.output)
        self.assertNotIn("SEGREDO_DA_CONSULTA", text)
        self.assertNotIn("SEGREDO_DO_DOCUMENTO", text)
        self.assertNotIn("sk-ze-SEGRET0", text)
        self.assertNotIn("chave-cohere-SEGRET0", text)


class IntegracaoCascataTest(unittest.TestCase):
    """4.1 — testes integrados determinísticos da cascata."""

    def _cascata(self, habilitada=True, chave="chave-cohere"):
        def side_effect(url, **kwargs):
            if url == COHERE_URL:
                if not habilitada or not chave:
                    raise AssertionError("Cohere nao deveria ser chamada")
                return fake_response(200, cohere_payload([(2, 0.9), (0, 0.8), (1, 0.7)]))
            return fake_response(503)

        chunks = make_chunks()
        with patch.object(rr.requests, "post", side_effect=side_effect) as post, patch.object(
            rr, "_sleep"
        ) as sleep:
            result = build_reranker(
                primary_attempts=3,
                fallback_enabled=habilitada,
                cohere_key=chave,
            ).rerank("consulta continua", chunks, top_k=3)
        return result, post, sleep, chunks

    def test_fallback_habilitado_ordem_e_backend_final(self):
        result, post, sleep, chunks = self._cascata()

        urls = [c.args[0] for c in post.call_args_list]
        self.assertEqual(urls, [PRIMARY_URL, PRIMARY_URL, PRIMARY_URL, COHERE_URL])
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(result.backend, BACKEND_COHERE)
        self.assertEqual([c["id"] for c in result.chunks], ["c2", "c0", "c1"])
        self.assertEqual(len(result.chunks), len(chunks))

    def test_fallback_desabilitado_continua_a_consulta(self):
        result, post, sleep, chunks = self._cascata(habilitada=False, chave=None)

        self.assertEqual(post.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_DISABLED)
        self.assertEqual(result.chunks, chunks)

    def test_credencial_ausente_continua_a_consulta(self):
        result, post, _, chunks = self._cascata(habilitada=True, chave="")

        self.assertEqual(post.call_count, 3)
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_NO_CREDENTIAL)
        self.assertEqual(result.chunks, chunks)

    def test_falha_dupla_continua_a_consulta(self):
        def side_effect(url, **kwargs):
            return fake_response(503)

        chunks = make_chunks()
        with patch.object(rr.requests, "post", side_effect=side_effect) as post, patch.object(
            rr, "_sleep"
        ) as sleep:
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", chunks, top_k=3)

        self.assertEqual(post.call_count, 4)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_FAILED)
        self.assertEqual(result.chunks, chunks)

    def test_recuperação_apos_retry_nao_chama_fallback(self):
        posts = [
            fake_response(503),
            fake_response(503),
            fake_response(200, primary_payload([(1, 0.9), (0, 0.8), (2, 0.7)])),
        ]
        with patch.object(rr.requests, "post", side_effect=posts) as post, patch.object(
            rr, "_sleep"
        ):
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(post.call_count, 3)
        self.assertTrue(all(c.args[0] == PRIMARY_URL for c in post.call_args_list))
        self.assertEqual(result.backend, BACKEND_ZEROENTROPY)


class RegressaoRevisaoTest(unittest.TestCase):
    """Correções da revisão (rodada 2): resposta, logs, configuração e teto."""

    def test_resposta_primaria_somente_indices_invalidos_vai_para_fallback(self):
        """Sem associação válida o primário não aplica nem trunca: cascata segue."""
        invalidos = [
            {"index": 999, "relevance_score": 0.9},
            {"index": -1, "relevance_score": 0.8},
            {"index": "0", "relevance_score": 0.7},
            {"index": True, "relevance_score": 0.6},
        ]

        def side_effect(url, **kwargs):
            if url == COHERE_URL:
                return fake_response(200, cohere_payload([(1, 0.9)]))
            return fake_response(
                200,
                {
                    "results": invalidos,
                    "total_tokens": 5,
                    "actual_latency_mode": "fast",
                },
            )

        with patch.object(
            rr.requests, "post", side_effect=side_effect
        ) as post, patch.object(rr, "_sleep"), self.assertLogs(
            "src.retrieval.reranker", level="DEBUG"
        ) as cm:
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=3)

        urls = [c.args[0] for c in post.call_args_list]
        self.assertEqual(urls, [PRIMARY_URL, COHERE_URL])
        self.assertEqual(result.backend, BACKEND_COHERE)
        text = "\n".join(cm.output)
        self.assertNotIn("ZeroEntropy: reranking concluido", text)

    def test_resposta_primaria_sem_associacao_valida_nao_alega_sucesso(self):
        """Resposta só com índices inválidos não vira sucesso nem trunca chunks."""
        resposta = fake_response(
            200,
            {
                "results": [{"index": 999, "relevance_score": 0.9}],
                "total_tokens": 3,
                "actual_latency_mode": "fast",
            },
        )
        chunks = make_chunks()
        with patch.object(
            rr.requests, "post", return_value=resposta
        ) as post, patch.object(rr, "_sleep"):
            result = build_reranker(fallback_enabled=False).rerank(
                "consulta", chunks, top_k=1
            )

        self.assertEqual(post.call_count, 1)
        self.assertFalse(result.applied)
        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_DISABLED)
        self.assertEqual(len(result.chunks), len(chunks))

    def test_log_conclusao_cohere_so_apos_aplicacao_validada(self):
        def side_effect(url, **kwargs):
            if url == COHERE_URL:
                return fake_response(
                    200, {"results": [{"index": 999, "relevance_score": 0.9}]}
                )
            return fake_response(503)

        with patch.object(
            rr.requests, "post", side_effect=side_effect
        ), patch.object(rr, "_sleep"), self.assertLogs(
            "src.retrieval.reranker", level="DEBUG"
        ) as cm:
            result = build_reranker(
                fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(result.backend, BACKEND_SKIPPED)
        self.assertEqual(result.reason, REASON_FALLBACK_FAILED)
        text = "\n".join(cm.output)
        self.assertNotIn("Cohere: reranking concluido", text)
        self.assertIn("resposta_invalida", text)

    def test_log_conclusao_cohere_aparece_com_aplicacao_valida(self):
        with patch.object(
            rr.requests, "post", return_value=fake_response(200, cohere_payload([(2, 0.9)]))
        ), self.assertLogs("src.retrieval.reranker", level="DEBUG") as cm:
            result = build_reranker(
                primary_key="", fallback_enabled=True, cohere_key="chave-cohere"
            ).rerank("consulta", make_chunks(), top_k=3)

        self.assertEqual(result.backend, BACKEND_COHERE)
        self.assertIn("Cohere: reranking concluido", "\n".join(cm.output))

    def test_configuracao_invalida_do_ambiente_usa_defaults_seguros(self):
        with clean_env(
            ZEROENTROPY_RERANK_TIMEOUT="0",
            ZEROENTROPY_RERANK_BACKOFF_BASE="-0.5",
            ZEROENTROPY_RERANK_BACKOFF_MAX="nan",
            ZEROENTROPY_RERANK_MAX_ATTEMPTS="inf",
            COHERE_RERANK_TIMEOUT="0",
        ):
            primary = ZeroEntropyReranker(api_key="sk")
            fallback = CohereReranker()

        self.assertEqual(primary.timeout, 60.0)
        self.assertEqual(primary.backoff_base, 0.5)
        self.assertEqual(primary.backoff_max, 4.0)
        self.assertEqual(primary.max_attempts, 3)
        self.assertEqual(fallback.timeout, 30.0)

    def test_argumentos_explicitos_invalidos_usam_defaults_seguros(self):
        primary = ZeroEntropyReranker(
            api_key="sk",
            timeout=0,
            backoff_base=-0.5,
            backoff_max=float("inf"),
            max_attempts=float("inf"),
        )
        self.assertEqual(primary.timeout, 60.0)
        self.assertEqual(primary.backoff_base, 0.5)
        self.assertEqual(primary.backoff_max, 4.0)
        self.assertEqual(primary.max_attempts, 3)

        fallback = CohereReranker(
            api_key="k", enabled=True, timeout=-1.0, max_documents=0
        )
        self.assertEqual(fallback.timeout, 30.0)
        self.assertEqual(fallback.max_documents, 1)

    def test_config_invalida_nao_aborta_a_consulta_e_permite_o_fallback(self):
        posts = [fake_response(503)] * 3 + [
            fake_response(200, cohere_payload([(0, 0.9)]))
        ]
        with clean_env(
            ZEROENTROPY_RERANK_TIMEOUT="0",
            ZEROENTROPY_RERANK_BACKOFF_BASE="-0.5",
            ZEROENTROPY_RERANK_MAX_ATTEMPTS="inf",
        ), patch.object(
            rr.requests, "post", side_effect=posts
        ) as post, patch.object(rr, "_sleep") as sleep:
            reranker = Reranker(
                primary=ZeroEntropyReranker(api_key="sk-ze-teste"),
                fallback=CohereReranker(api_key="chave-cohere", enabled=True),
            )
            result = reranker.rerank("consulta", make_chunks(), top_k=3)

        urls = [c.args[0] for c in post.call_args_list]
        self.assertEqual(urls, [PRIMARY_URL] * 3 + [COHERE_URL])
        for call in post.call_args_list[:3]:
            self.assertEqual(call.kwargs["timeout"], 60.0)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [0.5, 1.0])
        self.assertEqual(result.backend, BACKEND_COHERE)

    def test_max_documents_acima_do_teto_e_limitado_a_1000(self):
        with clean_env(COHERE_RERANK_MAX_DOCUMENTS="5000"):
            fallback = CohereReranker(api_key="k", enabled=True)
        self.assertEqual(fallback.max_documents, 1000)

        explicito = CohereReranker(api_key="k", enabled=True, max_documents=2500)
        self.assertEqual(explicito.max_documents, 1000)

        with clean_env(COHERE_RERANK_MAX_DOCUMENTS="5000"), patch.object(
            rr.requests,
            "post",
            return_value=fake_response(200, cohere_payload([(0, 0.9)])),
        ) as post:
            reranker = Reranker(
                primary=ZeroEntropyReranker(api_key=""),
                fallback=CohereReranker(api_key="k", enabled=True),
            )
            result = reranker.rerank("consulta", make_chunks(1200), top_k=5)

        payload = post.call_args.kwargs["json"]
        self.assertEqual(len(payload["documents"]), 1000)
        self.assertEqual(result.backend, BACKEND_COHERE)


class DocumentacaoTest(unittest.TestCase):
    """1.3 / 2.5 / 4.2 — docs, gate e configuração de produção."""

    def _read(self, relpath):
        with open(os.path.join(_ROOT, relpath)) as fh:
            return fh.read()

    def test_nomes_e_defaults_documentados_correspondem_ao_codigo(self):
        doc = self._read("docs/reranker.md")
        codigo = self._read("src/retrieval/reranker.py")

        pares = [
            ("ZEROENTROPY_RERANK_MAX_ATTEMPTS", rr.DEFAULT_MAX_ATTEMPTS),
            ("ZEROENTROPY_RERANK_TIMEOUT", rr.DEFAULT_TIMEOUT),
            ("ZEROENTROPY_RERANK_BACKOFF_BASE", rr.DEFAULT_BACKOFF_BASE),
            ("ZEROENTROPY_RERANK_BACKOFF_MAX", rr.DEFAULT_BACKOFF_MAX),
            ("ZEROENTROPY_RERANK_MODEL", rr.DEFAULT_ZEROENTROPY_MODEL),
            ("ZEROENTROPY_RERANK_LATENCY", rr.DEFAULT_ZEROENTROPY_LATENCY),
            ("RERANK_FALLBACK_ENABLED", False),
            ("COHERE_RERANK_URL", rr.DEFAULT_COHERE_API_URL),
            ("COHERE_RERANK_MODEL", rr.DEFAULT_COHERE_MODEL),
            ("COHERE_RERANK_TIMEOUT", rr.DEFAULT_COHERE_TIMEOUT),
            ("COHERE_RERANK_MAX_DOCUMENTS", rr.DEFAULT_COHERE_MAX_DOCUMENTS),
        ]
        for nome, default in pares:
            esperado = "false" if default is False else str(default)
            self.assertIn(f"`{nome}`", doc, nome)
            self.assertIn(f"`{esperado}`", doc, nome)
            self.assertIn(f'"{nome}"', codigo, nome)

    def test_documentacao_descreve_limites_e_latencia(self):
        doc = self._read("docs/reranker.md")
        self.assertIn("188 s", doc)
        self.assertIn("1.000", doc)
        self.assertIn("429", doc)
        self.assertIn("sem retry", doc)

    def test_documentacao_registra_gate_de_producao(self):
        doc = self._read("docs/reranker.md")
        for termo in ("DPA", "retenção", "região"):
            self.assertIn(termo, doc)
        self.assertIn("produção", doc)
        self.assertIn("opt-in", doc)

    def test_documentacao_nao_expoe_credenciais(self):
        doc = self._read("docs/reranker.md")
        self.assertNotIn("sk-ze-", doc)
        self.assertNotIn("COHERE_API_KEY=", doc)

    def test_env_example_mantem_cascata_opt_in_desabilitada(self):
        linhas = self._read(".env.example").splitlines()
        habilitacao = [
            linha.strip()
            for linha in linhas
            if linha.strip().startswith("RERANK_FALLBACK_ENABLED")
        ]
        self.assertTrue(habilitacao, "RERANK_FALLBACK_ENABLED deve constar no .env.example")
        for linha in habilitacao:
            self.assertEqual(
                linha.split("=", 1)[1].strip().lower(),
                "false",
                "fallback deve permanecer desabilitado no .env.example",
            )

        for linha in linhas:
            limpa = linha.strip()
            if limpa.startswith("COHERE_API_KEY") and "=" in limpa:
                valor = limpa.split("=", 1)[1].strip()
                self.assertTrue(
                    valor.startswith("sua-") or valor == "",
                    "nunca versionar credencial real da Cohere",
                )

    def test_gate_dpa_bloqueia_producao_enquanto_nao_registrado(self):
        """4.2 — checklist de rollout presente antes de habilitar produção."""
        doc = self._read("docs/reranker.md")
        self.assertIn("Checklist de rollout", doc)
        self.assertIn("RERANK_FALLBACK_ENABLED=true", doc)
        # A habilitação em produção só aparece como último passo do checklist.
        self.assertLess(
            doc.index("Checklist de rollout"),
            doc.index("RERANK_FALLBACK_ENABLED=true"),
        )


if __name__ == "__main__":
    unittest.main()
