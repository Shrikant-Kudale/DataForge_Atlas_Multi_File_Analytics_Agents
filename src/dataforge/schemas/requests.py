from __future__ import annotations

from pydantic import BaseModel, Field

from .domain import Decision, Persona


class AnalyzeOptions(BaseModel):
    goal: str = Field(default="", max_length=500)
    persona: Persona = "executive"
    decisions: dict[str, Decision] = Field(default_factory=dict, max_length=200)
