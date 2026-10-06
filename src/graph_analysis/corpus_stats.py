"""Estatísticas do corpus legislativo lidas do Neo4j (spec ``corpus-statistics``).

Este módulo é o "endpoint" de contagens do corpus: uma função Python chamada
na montagem da UI (nenhum servidor HTTP novo, nenhuma dependência nova).

Consumidores
------------
>>> from src.graph_analysis.corpus_stats import get_corpus_stats
>>> snapshot = get_corpus_stats()              # leitura padrão, com cache TTL
>>> com_tema = get_corpus_stats(include_themes=True)

Contrato de saída (sempre um ``dict``; a função NUNCA propaga exceção)::

    {
      "available": bool,             # False => estado indisponível
      "generated_at": str | None,    # ISO-8601 UTC com microssegundos
                                     # (None quando indisponível: nunca é
                                     #  fabricado timestamp falso)
      "last_attempt_at": str | None, # instante da última tentativa de leitura
      "retry_at": str | None,        # próxima tentativa (só quando
                                     # indisponível; expiração do TTL curto)
      "ttl_seconds": float,          # TTL do estado retornado: normal quando
                                     # disponível, curto quando indisponível
      "excluded_prefixes": [..],     # prefixos de id_norma excluídos
      "by_type": dict[str, int] | None,     # agregação por n.tipo
      "by_agency": dict[str, int] | None,   # agregação por n.orgao
      "by_source": dict[str, int] | None,   # agregação por fonte
      "by_theme": dict[str, int] | None,    # só com include_themes=True
    }

Contagens disponíveis
---------------------
* ``by_type`` — normas por ``n.tipo`` (Lei, Decreto, ...); sem tipo agrupa
  como ``sem_tipo``.
* ``by_agency`` — normas por ``n.orgao``; sem órgão agrupa como
  ``sem_orgao``.
* ``by_source`` — normas por fonte/origem do registro. Usa ``n.fonte``
  quando a propriedade estiver preenchida; caso contrário deriva do
  ``id_norma``: ``grad-`` → ``graduacao``, numérico → ``legislacao``,
  demais formatos → ``outros``.
* ``by_theme`` — opcional; contagem de normas por tema derivada dos
  relacionamentos ``REGULAMENTA`` (Norma → Tema). Só é consultado quando
  ``include_themes=True``.

Filtros de exclusão
-------------------
Todas as agregações excluem ``id_norma`` iniciado em ``pag-`` ou ``not-``,
a mesma convenção de ``scripts/coverage_legislative.py``. As contagens vêm
**somente** do Neo4j: nada de JSON de avaliação (``data/eval/``) nem de total
fixo.

TTL e timestamp
---------------
O resultado fica em cache em memória por ``ttl_seconds`` (padrão
``DEFAULT_TTL_SECONDS``). Dentro do TTL as chamadas reutilizam o cache e o
próprio ``generated_at``; após a expiração o Neo4j é relido e o payload
expõe o novo timestamp de geração.

Indisponibilidade e bloqueio
----------------------------
A leitura é limitada por ``timeout`` segundos (padrão
``DEFAULT_UI_TIMEOUT_SECONDS``): se o Neo4j não responder nesse tempo, o
payload volta com ``available=False``, contagens ``None`` e
``generated_at=None``, e a falha vai apenas para o log — a montagem da UI
não é derrubada.

O estado indisponível é **transitório, não dado**: ele expõe
``last_attempt_at`` (instante da última tentativa) e ``retry_at``, é
guardado com um TTL curto e distinto (``DEFAULT_UNAVAILABLE_TTL_SECONDS``)
— nunca entra no cache normal sem TTL — e, enquanto durar, é reutilizado
nas leituras seguintes sem refazer a consulta ao Neo4j a cada pintura da
interface. A tentativa é registrada **antes** de iniciar a leitura, de modo
que ``retry_at`` é sempre concreto (inclusive quando a leitura expira sem
terminar) e corresponde ao mesmo deadline do cache negativo gravado no
timeout. Ao expirar, a próxima leitura tenta de novo — mesmo que a leitura
anterior ainda esteja em andamento, cujo resultado vencido é descartado em
vez de publicado — até a primeira leitura bem-sucedida substituir o estado
por contagens reais. Use ``timeout=0`` para leitura adiada (refresh em
thread de fundo, retorno imediato com cache ou com o estado
indisponível).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "BY_AGENCY_QUERY",
    "BY_SOURCE_QUERY",
    "BY_TYPE_QUERY",
    "DEFAULT_TTL_SECONDS",
    "DEFAULT_UI_TIMEOUT_SECONDS",
    "DEFAULT_UNAVAILABLE_TTL_SECONDS",
    "EXCLUDED_PREFIXES",
    "THEME_QUERY",
    "clear_corpus_stats_cache",
    "get_corpus_stats",
]

# Prefixos de id_norma fora do corpus legislativo (ver
# scripts/coverage_legislative.py).
EXCLUDED_PREFIXES: tuple[str, ...] = ("pag-", "not-")

# Tempo de vida do cache em memória (segundos).
DEFAULT_TTL_SECONDS = 300.0

# TTL curto e DISTINTO do estado indisponível (segundos): o resultado negativo
# nunca entra no cache normal sem TTL, mas também não é relido a cada pintura.
DEFAULT_UNAVAILABLE_TTL_SECONDS = 10.0

# Tempo máximo (segundos) que uma chamada espera pelo Neo4j antes de voltar
# com o estado indisponível. Mantém a montagem da UI sem depender do banco.
DEFAULT_UI_TIMEOUT_SECONDS = 2.0

_ALIAS = " AS chave, count(n) AS contagem"

BY_TYPE_QUERY = f"""
MATCH (n:Norma)
WHERE n.id_norma IS NOT NULL
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[0]}'
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[1]}'
RETURN coalesce(n.tipo, 'sem_tipo'){_ALIAS}
ORDER BY contagem DESC, chave
"""

BY_AGENCY_QUERY = f"""
MATCH (n:Norma)
WHERE n.id_norma IS NOT NULL
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[0]}'
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[1]}'
RETURN coalesce(n.orgao, 'sem_orgao'){_ALIAS}
ORDER BY contagem DESC, chave
"""

# Fonte/origem do registro: n.fonte quando existir, senão o que o prefixo do
# id_norma declara (mesmos prefixos tratados por coverage_legislative.py).
BY_SOURCE_QUERY = f"""
MATCH (n:Norma)
WHERE n.id_norma IS NOT NULL
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[0]}'
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[1]}'
WITH n,
     CASE
       WHEN n.fonte IS NOT NULL AND trim(n.fonte) <> '' THEN n.fonte
       WHEN n.id_norma STARTS WITH 'grad-' THEN 'graduacao'
       WHEN n.id_norma =~ '^[0-9]+$' THEN 'legislacao'
       ELSE 'outros'
     END AS fonte
RETURN fonte{_ALIAS}
ORDER BY contagem DESC, chave
"""

THEME_QUERY = f"""
MATCH (n:Norma)-[:REGULAMENTA]->(t:Tema)
WHERE n.id_norma IS NOT NULL
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[0]}'
  AND NOT n.id_norma STARTS WITH '{EXCLUDED_PREFIXES[1]}'
RETURN coalesce(t.nome, 'sem_tema'){_ALIAS}
ORDER BY contagem DESC, chave
"""

_COUNT_KEYS = ("by_type", "by_agency", "by_source", "by_theme")


class _Entry:
    """Item do cache: payload pronto + instante em que expira (monotônico)."""

    __slots__ = ("payload", "expires_at")

    def __init__(self, payload: dict[str, Any], expires_at: float) -> None:
        self.payload = payload
        self.expires_at = expires_at


_cache: dict[str, _Entry] = {}
# seq -> thread da tentativa mais recente de cada chave.
_refreshing: dict[str, tuple[int, threading.Thread]] = {}
# Tentativa registrada por chave — registrada ANTES de iniciar a leitura.
_attempts: dict[str, _Attempt] = {}
# Seq da tentativa que publicou a entrada atual do cache.
_published_seq: dict[str, int] = {}
_lock = threading.Lock()
# Geração do cache: uma thread de refresh atrasada não publica resultado se o
# cache foi limpo depois que ela começou.
_epoch = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="microseconds")


class _Attempt:
    """Tentativa de leitura, registrada antes de iniciar a thread."""

    __slots__ = ("seq", "started_at", "retry_at", "deadline")

    def __init__(self, seq: int, started_at: str, retry_at: str, deadline: float):
        self.seq = seq
        self.started_at = started_at
        self.retry_at = retry_at
        # Instante monotônico em que a tentativa vence: é o MESMO deadline do
        # cache negativo que expõe ``retry_at`` (linha de expiração alinhada).
        self.deadline = deadline

    @property
    def vencida(self) -> bool:
        return time.monotonic() >= self.deadline


def _register_attempt_locked(key: str) -> _Attempt:
    """Registra a tentativa e seu deadline ANTES de a leitura começar."""
    anterior = _attempts.get(key)
    seq = anterior.seq + 1 if anterior is not None else 1
    parede = _now()
    prazo = float(DEFAULT_UNAVAILABLE_TTL_SECONDS)
    attempt = _Attempt(
        seq=seq,
        started_at=_iso(parede),
        retry_at=_iso(parede + timedelta(seconds=prazo)),
        deadline=time.monotonic() + prazo,
    )
    _attempts[key] = attempt
    return attempt


def _unavailable_payload(
    ttl_seconds: float, last_attempt_at: str | None, retry_at: str | None
) -> dict[str, Any]:
    """Estado transitório de indisponibilidade: sem contagem e sem timestamp."""
    return {
        "available": False,
        "generated_at": None,
        "last_attempt_at": last_attempt_at,
        "retry_at": retry_at,
        "ttl_seconds": ttl_seconds,
        "excluded_prefixes": list(EXCLUDED_PREFIXES),
        "by_type": None,
        "by_agency": None,
        "by_source": None,
        "by_theme": None,
    }


def _unavailable_payload_for(attempt: _Attempt | None) -> dict[str, Any]:
    """Estado indisponível da tentativa registrada (``retry_at`` concreto)."""
    return _unavailable_payload(
        float(DEFAULT_UNAVAILABLE_TTL_SECONDS),
        attempt.started_at if attempt is not None else None,
        attempt.retry_at if attempt is not None else None,
    )


def _copy(payload: dict[str, Any]) -> dict[str, Any]:
    """Cópia rasa com listas/dicts separados para o chamador."""
    out = dict(payload)
    out["excluded_prefixes"] = list(payload.get("excluded_prefixes") or [])
    for key in _COUNT_KEYS:
        value = payload.get(key)
        if isinstance(value, dict):
            out[key] = dict(value)
    return out


def _aggregate(session: Any, query: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in session.run(query):
        label = row["chave"]
        value = row["contagem"]
        counts[str(label)] = int(value)
    return counts


def _read_counts(include_themes: bool) -> dict[str, Any]:
    """Lê as contagens no Neo4j. Pode lançar; o chamador trata a falha."""
    from src.graph_analysis import _get_driver  # import tardio (patchável)

    driver = _get_driver()
    with driver.session() as session:
        return {
            "by_type": _aggregate(session, BY_TYPE_QUERY),
            "by_agency": _aggregate(session, BY_AGENCY_QUERY),
            "by_source": _aggregate(session, BY_SOURCE_QUERY),
            "by_theme": _aggregate(session, THEME_QUERY) if include_themes else None,
        }


def _pode_publicar_locked(key: str, seq: int, epoch: int) -> bool:
    """Publica só a tentativa atual, não vencida e não cancelada por limpeza."""
    attempt = _attempts.get(key)
    return (
        epoch == _epoch
        and attempt is not None
        and attempt.seq == seq
        and time.monotonic() < attempt.deadline
    )


def _refresh(
    key: str, include_themes: bool, ttl_seconds: float, epoch: int, seq: int
) -> None:
    """Executa a leitura em thread de fundo e publica o resultado no cache.

    A leitura é limitada pelo deadline da tentativa: uma tentativa vencida
    (ou superada por uma mais nova) tem o resultado descartado, para o retry
    não ser envenenado por uma thread lenta que terminou tarde demais.
    """
    try:
        counts = _read_counts(include_themes)
    except BaseException as exc:  # noqa: BLE001 - boot nunca pode morrer
        logger.warning(
            "Estatisticas do corpus indisponiveis (Neo4j nao respondeu): %s",
            exc,
            exc_info=True,
        )
        with _lock:
            if not _pode_publicar_locked(key, seq, epoch):
                logger.debug(
                    "tentativa %s de %s vencida/superada: falha descartada",
                    seq,
                    key,
                )
                return
            attempt = _attempts[key]
            # Estado transitório: o cache negativo expira no MESMO deadline
            # que o ``retry_at`` exposto no payload.
            payload = _unavailable_payload(
                float(DEFAULT_UNAVAILABLE_TTL_SECONDS),
                attempt.started_at,
                attempt.retry_at,
            )
            _cache[key] = _Entry(payload, attempt.deadline)
            _published_seq[key] = seq
        return

    with _lock:
        if not _pode_publicar_locked(key, seq, epoch):
            logger.debug(
                "tentativa %s de %s vencida/superada: sucesso descartado",
                seq,
                key,
            )
            return
        payload = {
            "available": True,
            "generated_at": _iso(_now()),
            "last_attempt_at": _attempts[key].started_at,
            "retry_at": None,
            "ttl_seconds": ttl_seconds,
            "excluded_prefixes": list(EXCLUDED_PREFIXES),
            "by_type": counts["by_type"],
            "by_agency": counts["by_agency"],
            "by_source": counts["by_source"],
            "by_theme": counts["by_theme"],
        }
        _cache[key] = _Entry(payload, time.monotonic() + ttl_seconds)
        _published_seq[key] = seq


def get_corpus_stats(
    include_themes: bool = False,
    *,
    ttl: float | None = None,
    timeout: float | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Retorna as contagens do corpus (Neo4j) com cache em memória e TTL.

    Args:
        include_themes: inclui a agregação opcional por tema (``REGULAMENTA``).
        ttl: TTL do cache em segundos (padrão ``DEFAULT_TTL_SECONDS``).
        timeout: máximo de espera em segundos (padrão
            ``DEFAULT_UI_TIMEOUT_SECONDS``); ``0`` = leitura adiada, retorna
            imediatamente com o cache ou com o estado indisponível.
        refresh: ignora o cache válido e relê o Neo4j.

    Returns:
        dict com ``available``, ``generated_at``, ``last_attempt_at``,
        ``retry_at``, ``ttl_seconds``, ``excluded_prefixes`` e as
        agregações. Nunca lança exceção: quando o banco falha ou não responde
        no tempo limite, ``available`` é ``False``, as contagens são ``None``,
        ``generated_at`` é ``None`` e o estado indisponível traz
        ``last_attempt_at`` e ``retry_at`` concretos (registrados antes da
        leitura, com o TTL curto e distinto de
        ``DEFAULT_UNAVAILABLE_TTL_SECONDS``, que é também a expiração do
        cache negativo gravado no timeout).
    """
    ttl_seconds = DEFAULT_TTL_SECONDS if ttl is None else float(ttl)
    wait = DEFAULT_UI_TIMEOUT_SECONDS if timeout is None else max(0.0, float(timeout))
    key = f"themes={bool(include_themes)}"

    with _lock:
        epoch = _epoch
        entry = _cache.get(key)
        if entry is not None and not refresh and time.monotonic() < entry.expires_at:
            return _copy(entry.payload)

        attempt = _attempts.get(key)
        registrada = _refreshing.get(key)
        thread = registrada[1] if registrada is not None else None
        em_andamento = (
            thread is not None
            and thread.is_alive()
            and attempt is not None
            and time.monotonic() < attempt.deadline
        )
        if not em_andamento:
            # Nova tentativa registrada antes da leitura. Uma thread viva não
            # bloqueia o retry depois do prazo: se a tentativa anterior já
            # venceu, outra é iniciada (e a antiga terá o resultado descartado).
            attempt = _register_attempt_locked(key)
            thread = threading.Thread(
                target=_refresh,
                args=(key, bool(include_themes), ttl_seconds, epoch, attempt.seq),
                name="corpus-stats-refresh",
                daemon=True,
            )
            _refreshing[key] = (attempt.seq, thread)
            thread.start()

    if wait > 0:
        # O timeout delimita a espera pela leitura; o resultado que não couber
        # nesse prazo vira estado indisponível (publicação vencida é descartada
        # pelo deadline da tentativa).
        thread.join(wait)

    with _lock:
        entry = _cache.get(key)
        if entry is not None and time.monotonic() < entry.expires_at:
            return _copy(entry.payload)

        attempt = _attempts.get(key)
        if (
            attempt is not None
            and time.monotonic() < attempt.deadline
            and _published_seq.get(key) != attempt.seq
        ):
            # Tempo esgotado com a leitura ainda em andamento: guarda a
            # indisponibilidade pelo MESMO deadline da tentativa, com
            # ``retry_at`` concreto — retry seguro sem nova query a cada
            # pintura, sem sobrescrever um resultado já publicado.
            payload = _unavailable_payload_for(attempt)
            _cache[key] = _Entry(payload, attempt.deadline)
            _published_seq[key] = attempt.seq
            # O registro acontece UMA vez, junto com a própria
            # indisponibilidade (leituras seguintes vêm do cache e não
            # repetem o log), conforme spec/docs: a falha vai só para o log.
            if wait > 0:
                logger.warning(
                    "Leitura das estatisticas do corpus expirou no timeout de "
                    "%.3fs: estado indisponivel registrado ate %s (tentativa %s)",
                    wait,
                    payload["retry_at"],
                    attempt.seq,
                )
            else:
                logger.info(
                    "Leitura adiada das estatisticas do corpus (timeout=0): "
                    "estado indisponivel registrado ate %s (tentativa %s)",
                    payload["retry_at"],
                    attempt.seq,
                )
            return _copy(payload)

    # Tentativa vencida sem cache válido: próxima chamada inicia outra.
    return _copy(_unavailable_payload_for(attempt))


def clear_corpus_stats_cache() -> None:
    """Esvazia o cache em memória (útil em testes e recargas)."""
    global _epoch
    with _lock:
        _epoch += 1
        _cache.clear()
        _refreshing.clear()
        _attempts.clear()
        _published_seq.clear()
