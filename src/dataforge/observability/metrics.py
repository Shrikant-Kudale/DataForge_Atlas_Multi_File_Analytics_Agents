"""In-process counters and latency timers with percentile summaries, exposed as Prometheus text."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Iterator


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


class Metrics:
    def __init__(self, keep: int = 500) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, float] = {}
        self._timings: dict[str, list[float]] = {}
        self._keep = keep

    def inc(self, name: str, by: float = 1.0) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0.0) + by

    def observe(self, name: str, seconds: float) -> None:
        with self._lock:
            buf = self._timings.setdefault(name, [])
            buf.append(seconds)
            del buf[: max(0, len(buf) - self._keep)]

    @contextmanager
    def timer(self, name: str) -> Iterator[None]:
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self.observe(name, time.perf_counter() - t0)

    def summary(self) -> dict[str, dict[str, float]]:
        with self._lock:
            return {k: {"count": len(v), "p50": percentile(v, 0.5), "p95": percentile(v, 0.95)} for k, v in self._timings.items()}

    def render_prometheus(self) -> str:
        lines: list[str] = []
        with self._lock:
            for k, v in sorted(self._counters.items()):
                lines.append(f"dataforge_{k}_total {v:g}")
            for k, v in sorted(self._timings.items()):
                for q in (0.5, 0.95):
                    lines.append(f'dataforge_{k}_seconds{{quantile="{q}"}} {percentile(v, q):.6f}')
                lines.append(f"dataforge_{k}_seconds_count {len(v)}")
        return "\n".join(lines) + "\n"
