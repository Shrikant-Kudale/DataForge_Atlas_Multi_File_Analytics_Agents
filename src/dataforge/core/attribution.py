"""Driver analysis. For an additive KPI (sum, count) the Shapley value of a segment equals its delta."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Driver:
    label: str
    previous: float
    current: float
    delta: float
    share_of_change: float


def segment_contribution(rows: list[tuple[str, float, float]], top: int = 3) -> tuple[float, list[Driver]]:
    """rows = (segment, previous, current). Returns (total delta, top drivers by absolute delta)."""
    clean = [(str(l), float(p), float(c)) for l, p, c in rows if math.isfinite(p) and math.isfinite(c)]
    total = sum(c - p for _, p, c in clean)
    drivers = [Driver(l, p, c, c - p, (c - p) / total if total else 0.0) for l, p, c in clean]
    drivers.sort(key=lambda d: (-abs(d.delta), d.label))
    return total, drivers[:top]
