"""Numeric grounding: every number in a narrative must trace back to a computed value."""
from __future__ import annotations

import re
from dataclasses import dataclass

_DATE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b")
_NUM = re.compile(r"(?<![\w.-])([+-]?)\$?(\d[\d,]*(?:\.\d+)?)(%?)([KkMmBb]?)(?![\w])")
_SCALE = {"": 1.0, "k": 1e3, "m": 1e6, "b": 1e9}


@dataclass(frozen=True)
class GroundingReport:
    total: int
    grounded: int
    ungrounded: tuple[str, ...]

    @property
    def fraction(self) -> float:
        return self.grounded / self.total if self.total else 1.0


def _matches(x: float, decimals: int, allowed: list[float], suffix: str, pct: bool) -> bool:
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    scale = _SCALE[suffix.lower()]
    for a in allowed:
        for cand in ((a, a * 100.0) if pct else (a,)):
            if abs(abs(cand) / scale - abs(x)) <= tol:
                return True
    return False


def check_grounding(text: str, allowed: list[float], ignore_small_int_max: int = 10) -> GroundingReport:
    cleaned = _DATE.sub(" ", text)
    ungrounded, total = [], 0
    for m in _NUM.finditer(cleaned):
        sign, digits, pct, suffix = m.groups()
        raw = digits.replace(",", "")
        x = float(raw)
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        if decimals == 0 and not pct and not suffix and x <= ignore_small_int_max:
            continue  # counting words such as "top 3"
        total += 1
        if not _matches(x, decimals, allowed, suffix, bool(pct)):
            ungrounded.append(m.group(0))
    return GroundingReport(total, total - len(ungrounded), tuple(ungrounded))
