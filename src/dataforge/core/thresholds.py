"""Typed, validated view of configs/thresholds.yaml. Pure: the loader lives in configs/settings.py."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class Thresholds:
    w_name: float
    w_overlap: float
    w_card: float
    w_type: float
    accept: float
    review: float
    min_child_distinct: int
    unique_key_ratio: float
    sample_distinct_cap: int
    one_to_one_min_name: float
    max_fanout: float
    max_orphan: float
    ignore_small_int_max: int
    max_kpis: int
    top_n: int
    mask_pii: bool
    personas: Mapping[str, Mapping[str, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        nums = [self.w_name, self.w_overlap, self.w_card, self.w_type, self.accept, self.review,
                self.unique_key_ratio, self.one_to_one_min_name, self.max_fanout, self.max_orphan]
        if not all(isinstance(n, (int, float)) and math.isfinite(n) for n in nums):
            raise ValueError("thresholds must be finite numbers")
        if min(self.w_name, self.w_overlap, self.w_card, self.w_type) < 0:
            raise ValueError("weights must be non-negative")
        if abs(self.w_name + self.w_overlap + self.w_card + self.w_type - 1.0) > 1e-6:
            raise ValueError("scoring weights must sum to 1")
        if not (0.0 <= self.review < self.accept <= 1.0):
            raise ValueError("require 0 <= review < accept <= 1")
        if not (0.5 < self.unique_key_ratio <= 1.0):
            raise ValueError("unique_key_ratio must be in (0.5, 1]")
        if self.max_fanout < 1.0 or not (0.0 <= self.max_orphan <= 1.0):
            raise ValueError("invalid join validation limits")
        if self.min_child_distinct < 1 or self.sample_distinct_cap < 100 or self.max_kpis < 1 or self.top_n < 1:
            raise ValueError("invalid integer thresholds")

    @classmethod
    def from_mapping(cls, m: Mapping[str, Any]) -> "Thresholds":
        try:
            s, v, g, k, p = m["scoring"], m["validation"], m["grounding"], m["kpi"], m["privacy"]
            return cls(
                w_name=float(s["w_name"]), w_overlap=float(s["w_overlap"]), w_card=float(s["w_card"]),
                w_type=float(s["w_type"]), accept=float(s["accept"]), review=float(s["review"]),
                min_child_distinct=int(s["min_child_distinct"]), unique_key_ratio=float(s["unique_key_ratio"]),
                sample_distinct_cap=int(s["sample_distinct_cap"]), one_to_one_min_name=float(s["one_to_one_min_name"]),
                max_fanout=float(v["max_fanout"]), max_orphan=float(v["max_orphan"]),
                ignore_small_int_max=int(g["ignore_small_int_max"]),
                max_kpis=int(k["max_kpis"]), top_n=int(k["top_n"]), mask_pii=bool(p["mask_pii"]),
                personas={str(n): {str(t): float(w) for t, w in tags.items()} for n, tags in m.get("personas", {}).items()},
            )
        except KeyError as exc:  # fail fast on a malformed config
            raise ValueError(f"thresholds.yaml is missing key {exc}") from exc

    def public_dict(self) -> dict[str, Any]:
        return {
            "scoring": {"w_name": self.w_name, "w_overlap": self.w_overlap, "w_card": self.w_card, "w_type": self.w_type,
                        "accept": self.accept, "review": self.review, "min_child_distinct": self.min_child_distinct,
                        "unique_key_ratio": self.unique_key_ratio, "sample_distinct_cap": self.sample_distinct_cap,
                        "one_to_one_min_name": self.one_to_one_min_name},
            "validation": {"max_fanout": self.max_fanout, "max_orphan": self.max_orphan},
            "grounding": {"ignore_small_int_max": self.ignore_small_int_max},
            "kpi": {"max_kpis": self.max_kpis, "top_n": self.top_n},
            "personas": {n: dict(t) for n, t in self.personas.items()},
        }
