from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    created_at: str
    persona: str
    n_files: int
    n_tables: int
    n_links: int
    rows_total: int
    total_ms: float
    narrative_source: str
    status: str
