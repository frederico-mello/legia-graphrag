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
            window_start = now - self.window

            # Remove timestamps fora da janela
            self._requests[client_id] = [
                t for t in self._requests[client_id] if t > window_start
            ]

            if len(self._requests[client_id]) >= self.max_requests:
                return False

            self._requests[client_id].append(now)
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
            window_start = now - self.window
            self._requests[client_id] = [
                t for t in self._requests[client_id] if t > window_start
            ]
            return max(0, self.max_requests - len(self._requests[client_id]))


# Instancia global compartilhada entre modulos
QUERY_LIMITER = SimpleRateLimiter(
    max_requests=int(os.getenv("RATE_LIMIT_MAX", "10")),
    window_seconds=int(os.getenv("RATE_LIMIT_WINDOW", "60")),
)
