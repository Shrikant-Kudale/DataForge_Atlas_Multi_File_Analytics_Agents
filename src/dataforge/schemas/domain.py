"""Enums and literals shared by API, services and tests (R5)."""
from __future__ import annotations

from typing import Literal

Persona = Literal["executive", "operations", "finance", "analyst"]
Decision = Literal["confirm", "reject"]
Band = Literal["accept", "review", "reject"]
LinkStatus = Literal["accepted", "review", "rejected"]
WidgetKind = Literal["kpi", "bar", "line"]
NarrativeSource = Literal["llm", "template"]
PERSONAS: tuple[str, ...] = ("executive", "operations", "finance", "analyst")
