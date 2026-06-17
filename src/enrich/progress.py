"""
Barra de progresso reutilizavel para operacoes batch no enrichment.

Fornece feedback visual com:
    - Registros processados vs total
    - Percentual de conclusao
    - Velocidade de processamento (rec/s)
    - Tempo transcorrido
    - Tempo restante estimado (ETA)
    - Status atual do processo

Uso tipico:
    from .progress import ProgressBar

    pbar = ProgressBar(total=1000, description="Processando chunks", unit="chunk")
    for batch in batches:
        process(batch)
        pbar.update(len(batch), status="batch 5/20")
    pbar.close()
"""

import shutil
import time


def _format_duration(seconds: float) -> str:
    """Formata duracao em HH:MM:SS ou MM:SS."""
    if seconds < 0:
        seconds = 0
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _format_count(value: int) -> str:
    """Formata numero com separadores de milhar."""
    return f"{value:,}"


def _get_bar_width() -> int:
    """Retorna largura da barra baseada no terminal (min 20, max 60)."""
    try:
        cols = shutil.get_terminal_size().columns
        # Barra ocupa ~40% da largura, com minimo de 20 e maximo de 60
        return max(20, min(60, cols // 3))
    except Exception:
        return 40


class ProgressBar:
    """
    Barra de progresso simples e reutilizavel para terminal.

    Exibe uma linha atualizada com:
        - Barra grafica [####.......]
        - Percentual
        - Processados / Total
        - Velocidade (unidade/s)
        - ETA
        - Status opcional
    """

    def __init__(
        self,
        total: int,
        description: str = "Processing",
        unit: str = "rec",
        bar_width: int | None = None,
    ) -> None:
        self.total = max(total, 1)  # Evita divisao por zero
        self.description = description
        self.unit = unit
        self.bar_width = bar_width or _get_bar_width()
        self.processed = 0
        self.errors = 0
        self.start_time = time.time()
        self._last_render_time = 0.0
        self._last_processed = 0
        self._closed = False

    def update(self, n: int = 1, status: str = "") -> None:
        """
        Atualiza o contador de processados e re-renderiza a barra.

        Args:
            n: Quantidade de itens processados neste incremento.
            status: Mensagem de status opcional (ex: "batch 12/45").
        """
        self.processed += n
        self._render(status)

    def add_errors(self, n: int = 1) -> None:
        """Incrementa o contador de erros."""
        self.errors += n

    def set_status(self, status: str) -> None:
        """Atualiza a mensagem de status sem incrementar o contador."""
        self._render(status)

    def _render(self, status: str = "") -> None:
        """Renderiza a barra de progresso no terminal."""
        now = time.time()

        # Throttle: re-renderiza no maximo a cada 100ms
        if now - self._last_render_time < 0.1 and self.processed < self.total:
            return

        self._last_render_time = now

        # Calcula metricas
        processed = min(self.processed, self.total)
        pct = (processed / self.total) * 100
        elapsed = now - self.start_time
        rate = processed / elapsed if elapsed > 0 else 0.0
        remaining = self.total - processed
        eta = remaining / rate if rate > 0 else 0.0

        # Constroi barra grafica
        filled = int(self.bar_width * processed / self.total) if self.total > 0 else 0
        empty = self.bar_width - filled
        bar = "█" * filled + "░" * empty

        # Formata tempos
        elapsed_str = _format_duration(elapsed)
        eta_str = _format_duration(eta)

        # Constroi linha base
        line = (
            f"\r\033[K  [{bar}] {pct:5.1f}% | "
            f"{_format_count(processed)}/{_format_count(self.total)} | "
            f"{rate:.1f} {self.unit}/s | "
            f"Elapsed: {elapsed_str} | ETA: {eta_str}"
        )

        # Adiciona erros se houver
        if self.errors > 0:
            line += f" | Erros: {self.errors}"

        # Adiciona status se fornecido
        if status:
            line += f" | {status}"

        # Garante que a linha atual nao deixe residuos da anterior
        print(line, end="", flush=True)

    def close(self) -> None:
        """Finaliza a barra de progresso com resumo."""
        if self._closed:
            return
        self._closed = True

        elapsed = time.time() - self.start_time
        rate = self.processed / elapsed if elapsed > 0 else 0.0
        elapsed_str = _format_duration(elapsed)

        # Limpa a linha da barra
        print("\r\033[K", end="")

        # Resumo final
        summary = (
            f"  ✅ {self.description}: {_format_count(self.processed)}/"
            f"{_format_count(self.total)} | "
            f"{rate:.1f} {self.unit}/s | "
            f"Tempo: {elapsed_str}"
        )
        if self.errors > 0:
            summary += f" | Erros: {self.errors}"
        print(summary, flush=True)
