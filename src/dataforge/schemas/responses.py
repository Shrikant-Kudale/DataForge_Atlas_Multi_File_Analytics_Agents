from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from .domain import Band, LinkStatus, NarrativeSource, Persona, WidgetKind


class ColumnOut(BaseModel):
    name: str
    dtype: str
    role: str
    null_rate: float
    n_distinct: int
    unique_ratio: float
    minimum: Any = None
    maximum: Any = None
    samples: list[str] = Field(default_factory=list)
    pii: bool = False
    bad_values: int = 0


class TableOut(BaseModel):
    name: str
    source: str
    kind: str
    n_rows: int
    columns: list[ColumnOut]


class CheckOut(BaseModel):
    n_child: int
    n_matched: int
    orphan_rate: float
    fanout_ratio: float
    ok: bool
    reasons: list[str] = Field(default_factory=list)


class LinkOut(BaseModel):
    id: str
    child_table: str
    child_col: str
    parent_table: str
    parent_col: str
    name: float
    containment: float
    overlap: float
    card: float
    type: float
    score: float
    band: Band
    origin: str
    ambiguous: bool = False
    reason: str = ""
    status: LinkStatus
    decision: str | None = None
    check: CheckOut | None = None


class UnifiedOut(BaseModel):
    root: str
    steps: list[dict[str, str]]
    rows: int
    columns: int
    unreached: list[str]
    sql: str


class PointOut(BaseModel):
    label: str
    value: float


class WidgetOut(BaseModel):
    id: str
    kind: WidgetKind
    title: str
    unit: str = ""
    size: str = "s"
    value: float | None = None
    data: list[PointOut] = Field(default_factory=list)
    formula: str = ""
    sources: list[str] = Field(default_factory=list)
    sql: str = ""
    join_path: list[str] = Field(default_factory=list)
    rows: int = 0
    confidence: float | None = None
    tags: list[str] = Field(default_factory=list)
    selected: bool = False
    order: int = 0
    note: str = ""


class FactOut(BaseModel):
    id: str
    label: str
    value: float


class NarrativeOut(BaseModel):
    text: str
    source: NarrativeSource
    provider: str | None = None
    model: str | None = None
    grounded_fraction: float
    ungrounded: list[str] = Field(default_factory=list)
    facts: list[FactOut] = Field(default_factory=list)


class TraceOut(BaseModel):
    agent: str
    status: str
    started_ms: float
    duration_ms: float
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class AnalysisResult(BaseModel):
    run_id: str
    runtime: str
    orchestrator: str
    generated_at: str
    goal: str
    persona: Persona
    rows_total: int
    tables: list[TableOut]
    links: list[LinkOut]
    unified: UnifiedOut | None
    widgets: list[WidgetOut]
    narrative: NarrativeOut
    report_markdown: str
    trace: list[TraceOut]
    thresholds: dict[str, Any]
    warnings: list[str]
    timings_ms: dict[str, float]
    requirements_source: str = "rules"
    requirements_rationale: str = ""
