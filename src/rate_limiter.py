"""
Rate Limiter simples para proteger as APIs do Legia GraphRAG.

Implementa um sliding window rate limiter in-memory thread-safe.
Nao requer dependencias externas (Redis, etc.) — adequado para
single-process e desenvolvimento local.
"""

import os
import threading
import time
from collections import defaultdict


class SimpleRateLimiter:
    """Rate limiter com sliding window in-memory thread-safe.

    Exemplo:
        limiter = SimpleRateLimiter(max_requests=10, window_seconds=60)
        if limiter.is_allowed("client-ip"):
            process_request()
        else:
            return "Rate limit exceeded"
    """

    def __init__(self, max_requests: int = 10, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window = window_seconds
        self._requests: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def _clean_expired(self, client_id: str, now: float) -> None:
        """Remove timestamps expirados e deleta entrada se ficar vazia.

        Thread-safe: deve ser chamada dentro de um bloco with self._lock.
        """
        window_start = now - self.window
        self._requests[client_id] = [
            t for t in self._requests[client_id] if t > window_start
        ]
        if not self._requests[client_id]:
            del self._requests[client_id]

    def is_allowed(self, client_id: str) -> bool:
        """Verifica se o cliente pode fazer uma requisicao.

        Thread-safe: usa Lock para evitar race conditions.

        Args:
            client_id: Identificador do cliente (ex: IP, session ID).

        Returns:
            True se permitido, False se excedeu o limite.
        """
        with self._lock:
            now = time.time()
            self._clean_expired(client_id, now)

            # Se a entrada foi removida (sem timestamps válidos),
            # o cliente está automaticamente autorizado
            current = self._requests.get(client_id, [])
            if len(current) >= self.max_requests:
                return False

            current.append(now)
            self._requests[client_id] = current
            return True

    def remaining(self, client_id: str) -> int:
        """Retorna quantas requisicoes ainda restam na janela atual.

        Thread-safe: usa Lock para evitar race conditions.

        Args:
            client_id: Identificador do cliente.

        Returns:
            Numero de requisicoes restantes.
        """
        with self._lock:
            now = time.time()
            self._clean_expired(client_id, now)
            current = self._requests.get(client_id, [])
            return max(0, self.max_requests - len(current))


# Instância global compartilhada entre módulos (lazy, evita ler env no import)
_query_limiter: SimpleRateLimiter | None = None
_lock = threading.Lock()


def get_query_limiter() -> SimpleRateLimiter:
    """Retorna a instância singleton do rate limiter (lazy initialization).

    Lê as variáveis de ambiente RATE_LIMIT_MAX e RATE_LIMIT_WINDOW
    apenas na primeira chamada, garantindo que load_dotenv() já tenha
    sido executado antes.

    Returns:
        Instância compartilhada de SimpleRateLimiter.
    """
    global _query_limiter
    if _query_limiter is None:
        with _lock:
            if _query_limiter is None:
                _query_limiter = SimpleRateLimiter(
                    max_requests=int(os.getenv("RATE_LIMIT_MAX", "10")),
                    window_seconds=int(os.getenv("RATE_LIMIT_WINDOW", "60")),
                )
    return _query_limiter
