"""Compose the agents into a LangGraph (or sequential) run and assemble the typed result."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Any, Callable

from ..adapters.graph_runtime import make_runner
from ..core.thresholds import Thresholds
from ..schemas.responses import AnalysisResult
from . import insights
from .agents import AtlasAgents, AtlasState

WORKERS = ("ingest", "relationships", "requirements", "kpi", "insight")


class AnalysisError(ValueError):
    """The input could not be analysed; the message is safe to show to the user."""


class Pipeline:
    def __init__(self, th: Thresholds, llm=None, runtime: str = "local", engine_factory=None, metrics=None,
                 max_rows: int = 300_000, prefer: str = "langgraph", clock: Callable[[], float] = time.perf_counter,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        kw: dict[str, Any] = {"llm": llm, "metrics": metrics, "max_rows": max_rows, "clock": clock}
        if engine_factory:
            kw["engine_factory"] = engine_factory
        self.agents = AtlasAgents(th, **kw)
        self.th, self.runtime, self.clock, self.now = th, runtime, clock, now
        workers = {name: getattr(self.agents, name) for name in WORKERS}
        self.runner = make_runner(AtlasState, self.agents.supervisor, workers, prefer)

    @staticmethod
    def run_id(files: list[tuple[str, bytes]], goal: str, persona: str, decisions: dict[str, str]) -> str:
        h = hashlib.sha256()
        for name, data in sorted(files):
            h.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
        h.update(json.dumps([goal, persona, sorted(decisions.items())]).encode())
        return h.hexdigest()[:12]

    def run(self, files: list[tuple[str, bytes]], goal: str = "", persona: str = "executive",
            decisions: dict[str, str] | None = None, notes: list[str] | None = None) -> AnalysisResult:
        decisions = decisions or {}
        t0 = self.clock()
        state = self.runner.invoke({"files": files, "goal": goal, "persona": persona, "decisions": decisions, "done": [],
                                    "trace": [], "warnings": [f"Upload: {n}" for n in (notes or [])], "t0": t0})
        if state.get("error"):
            raise AnalysisError(state["error"])
        tables = [{"name": t.name, "source": t.source, "kind": t.kind, "n_rows": len(t.rows),
                   "columns": [vars(c) for c in state["profiles"][t.name].columns.values()]} for t in state["tables"]]
        status = state["link_status"]
        links = []
        for l in state["links"]:
            chk = state["link_checks"].get(l.id)
            links.append({"id": l.id, "child_table": l.child_table, "child_col": l.child_col, "parent_table": l.parent_table,
                          "parent_col": l.parent_col, "name": l.name, "containment": l.containment, "overlap": l.overlap, "card": l.card,
                          "type": l.type_compat, "score": l.score, "band": l.band, "origin": l.origin, "ambiguous": l.ambiguous,
                          "reason": l.reason, "status": status[l.id], "decision": state["decisions"].get(l.id),
                          "check": ({"n_child": chk.n_child, "n_matched": chk.n_matched, "orphan_rate": chk.orphan_rate,
                                     "fanout_ratio": chk.fanout_ratio, "ok": chk.ok, "reasons": list(chk.reasons)} if chk else None)})
        plan = state["plan"]
        from ..core.joinplan import unified_sql  # pure helper; builds the SQL shown in the lineage panel
        by = {t.name: t for t in state["tables"]}
        reached = [plan.root] + [s.parent_table for s in plan.steps]
        sql, _ = unified_sql(plan, {tn: list(by[tn].columns) for tn in reached})
        unified = {"root": plan.root, "steps": [vars(s) for s in plan.steps], "rows": state["unified_info"]["rows"],
                   "columns": state["unified_info"]["columns"], "unreached": plan.unreached, "sql": sql}
        widgets = sorted(state["widgets"], key=lambda w: w["order"])
        rows_total = sum(len(t.rows) for t in state["tables"])
        run_id = self.run_id(files, goal, persona, decisions)
        report = insights.report_markdown(goal, persona, tables, links, widgets, state["narrative"]["text"], state["warnings"], run_id)
        trace = state["trace"]
        timings: dict[str, float] = {}
        for ev in trace:
            if ev["agent"] != "supervisor":
                timings[ev["agent"]] = ev["duration_ms"]
        timings["total"] = round((self.clock() - t0) * 1000, 2)
        return AnalysisResult.model_validate({
            "run_id": run_id, "runtime": self.runtime, "orchestrator": self.runner.name, "generated_at": self.now().isoformat(timespec="seconds"),
            "goal": goal, "persona": persona, "rows_total": rows_total, "tables": tables, "links": links, "unified": unified,
            "widgets": widgets, "narrative": state["narrative"], "report_markdown": report, "trace": trace,
            "thresholds": self.th.public_dict(), "warnings": state["warnings"], "timings_ms": timings,
            "requirements_source": state["requirements_source"], "requirements_rationale": state["requirements_rationale"]})
