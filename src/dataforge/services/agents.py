"""The seven agents: one supervisor that routes, six workers with typed inputs and outputs.

Routing is deterministic (no LLM), so the graph is reproducible. LLMs are used in two places only,
both optional and validated: KPI selection and the narrative."""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, TypedDict

from ..adapters.duck_engine import DuckEngine, QueryError
from ..adapters.llm_client import LLMUnavailable
from ..core.attribution import segment_contribution
from ..core.grounding import check_grounding
from ..core.ingest import ParseError, Table, parse_file, truncate_tables
from ..core.joinplan import JoinStep, UnifiedPlan, check_join, key_col, plan_unified, unified_sql
from ..core.kpi import KpiCandidate, UCol, driver_sql, generate_candidates, rank_candidates
from ..core.profiling import coerce_table, profile_table
from ..core.relationships import Link, discover_links, normalize_key
from ..core.textutil import tokens
from ..core.thresholds import Thresholds
from ..core.validation import ValidationError, finite_number, validate_table
from ..observability.metrics import Metrics
from . import ai_service, insights

log = logging.getLogger("dataforge.agents")
STAGES = [("ingest", "ingest"), ("relationships", "relationships"), ("requirements", "requirements"), ("kpi", "kpi"), ("insight", "insight")]
_STOP = frozenset("the a an and or of to for in on by with show me my our is are what how why from this that i want need".split())


class AtlasState(TypedDict, total=False):
    files: list[tuple[str, bytes]]
    goal: str
    persona: str
    decisions: dict[str, str]
    done: list[str]
    next: str
    error: str | None
    trace: list[dict[str, Any]]
    warnings: list[str]
    tables: list[Table]
    profiles: dict[str, Any]
    structural: list[Any]
    links: list[Link]
    link_status: dict[str, str]
    link_checks: dict[str, Any]
    plan: UnifiedPlan
    candidates: list[KpiCandidate]
    main: Any
    selection: list[str]
    requirements_source: str
    requirements_rationale: str
    widgets: list[dict[str, Any]]
    unified_info: dict[str, Any]
    drivers: Any
    narrative: dict[str, Any]
    report: str
    t0: float
    llm_down: bool


class AtlasAgents:
    def __init__(self, th: Thresholds, llm: ai_service.LLMPort | None = None,
                 engine_factory: Callable[[], DuckEngine] = DuckEngine, clock: Callable[[], float] = time.perf_counter,
                 metrics: Metrics | None = None, max_rows: int = 300_000) -> None:
        self.th, self.llm, self.engine_factory, self.clock = th, llm, engine_factory, clock
        self.metrics, self.max_rows = metrics or Metrics(), max_rows

    # ---- tracing -----------------------------------------------------------------------------------------------
    def _event(self, state: AtlasState, agent: str, started: float, summary: str, details: dict | None = None,
               status: str = "ok") -> list[dict[str, Any]]:
        now = self.clock()
        self.metrics.observe(f"stage_{agent}", now - started)
        ev = {"agent": agent, "status": status, "started_ms": round((started - state.get("t0", started)) * 1000, 2),
              "duration_ms": round((now - started) * 1000, 2), "summary": summary, "details": details or {}}
        return [*state.get("trace", []), ev]

    # ---- supervisor --------------------------------------------------------------------------------------------
    def supervisor(self, state: AtlasState) -> dict[str, Any]:
        t = self.clock()
        done = state.get("done", [])
        nxt = "end" if state.get("error") else next((n for n, s in STAGES if s not in done), "end")
        return {"next": nxt, "trace": self._event(state, "supervisor", t, f"route to {nxt}", {"completed": list(done)})}

    # ---- 1. ingest + profile -----------------------------------------------------------------------------------
    def ingest(self, state: AtlasState) -> dict[str, Any]:
        t = self.clock()
        tables: list[Table] = []
        structural, warnings = [], list(state.get("warnings", []))
        used: set[str] = set()
        try:
            for fname, data in state["files"]:
                parsed = parse_file(fname, data)
                base = parsed.tables[0].name
                new = base
                n = 2
                while new in used or any(x.startswith(new + "_") and x[len(new) + 1:] and False for x in used):
                    new, n = f"{base}_{n}", n + 1
                if new != base:
                    for tb in parsed.tables:
                        tb.name = new + tb.name[len(base):]
                    parsed.links = [type(l)(new + l.child_table[len(base):], l.child_col, new + l.parent_table[len(base):], l.parent_col, l.reason)
                                    for l in parsed.links]
                used.add(new)
                tables += parsed.tables
                structural += parsed.links
                warnings += [f"{fname}: {w}" for w in parsed.warnings]
            warnings += truncate_tables(tables, structural, self.max_rows)
            for tb in tables:
                validate_table(tb, self.max_rows)
            if sum(len(tb.rows) for tb in tables) > self.max_rows * 3:
                raise ValidationError("too many rows across all files; upload fewer or smaller files")
        except (ParseError, ValidationError) as exc:
            return {"error": str(exc), "tables": [], "done": [*state["done"], "ingest"],
                    "trace": self._event(state, "ingest", t, f"stopped: {exc}", status="error")}
        profiles = {tb.name: profile_table(tb) for tb in tables}
        for name, tp in profiles.items():
            for c in tp.columns.values():
                if c.bad_values:
                    warnings.append(f"{name}.{c.name}: {c.bad_values} value(s) dropped (NaN, infinite or invalid for {c.dtype})")
        rows_total = sum(len(tb.rows) for tb in tables)
        return {"tables": tables, "profiles": profiles, "structural": structural, "warnings": warnings, "done": [*state["done"], "ingest"],
                "trace": self._event(state, "ingest", t, f"{len(state['files'])} file(s) -> {len(tables)} table(s), {rows_total:,} rows",
                                     {"tables": {tb.name: len(tb.rows) for tb in tables}, "structural_links": len(structural)})}

    # ---- 2. relationship discovery -----------------------------------------------------------------------------
    def relationships(self, state: AtlasState) -> dict[str, Any]:
        t = self.clock()
        tables, profiles = state["tables"], state["profiles"]
        by = {tb.name: tb for tb in tables}
        links = discover_links(tables, profiles, self.th, state.get("structural"))
        decisions = state.get("decisions", {})
        checks: dict[str, Any] = {}
        status: dict[str, str] = {}
        warnings = list(state.get("warnings", []))
        for l in links:
            chk = None
            if l.band != "reject" or l.id in decisions:
                chk = check_join([r.get(l.child_col) for r in by[l.child_table].rows], [r.get(l.parent_col) for r in by[l.parent_table].rows], self.th)
                checks[l.id] = chk
            d = decisions.get(l.id)
            if d == "reject":
                status[l.id] = "rejected"
            elif l.origin == "structural":
                status[l.id] = "accepted"
            elif d == "confirm":
                status[l.id] = "accepted" if chk and chk.fanout_ok else "rejected"  # a human cannot override the fan-out guard
                if status[l.id] == "rejected":
                    warnings.append(f"{l.id}: confirmation refused because the join would multiply rows (fan-out)")
            elif l.band == "accept" and chk and chk.ok:
                status[l.id] = "accepted"
            elif l.band in ("accept", "review") and chk is not None:
                status[l.id] = "review"
            else:
                status[l.id] = "rejected"
            if l.ambiguous and status[l.id] != "rejected":
                warnings.append(f"{l.child_table}.{l.child_col}: another file matched almost as well; please confirm which is right")
        accepted = [l for l in links if status[l.id] == "accepted"]
        plan = plan_unified({tb.name: len(tb.rows) for tb in tables}, accepted)
        n_review = sum(1 for s in status.values() if s == "review")
        return {"links": links, "link_status": status, "link_checks": checks, "plan": plan, "warnings": warnings,
                "done": [*state["done"], "relationships"],
                "trace": self._event(state, "relationships", t, f"{len(accepted)} accepted, {n_review} need review; root table: {plan.root}",
                                     {"candidates_scored": sum(1 for l in links if l.origin == "scored"), "root": plan.root,
                                      "joins": [f"{s.child_table}.{s.child_col}->{s.parent_table}.{s.parent_col}" for s in plan.steps]})}

    # ---- 3. requirements ---------------------------------------------------------------------------------------
    def requirements(self, state: AtlasState) -> dict[str, Any]:
        t = self.clock()
        plan, profiles = state["plan"], state["profiles"]
        reached = [plan.root] + [s.parent_table for s in plan.steps]
        cols = [UCol(f"{tn}__{c}", tn, c, p.dtype, p.role, p.n_distinct, p.pii, p.role == "id" and p.unique_ratio >= 0.98 and c not in ("_rid", "_parent_rid", "line_no"))
                for tn in reached for c, p in profiles[tn].columns.items()]
        cands, main = generate_candidates("unified", cols, plan.root, self.th.top_n)
        scored_ok = [l for l in state["links"] if l.origin == "scored" and state["link_status"][l.id] == "accepted"]
        if scored_ok:
            cands.append(KpiCandidate("link_health", "kpi", "Join match rate", "", "1 - mean orphan rate over accepted links",
                                      tuple(l.id for l in scored_ok), ("quality",), "ratio"))
        goal_terms = {w for w in tokens(state.get("goal", "")) if w not in _STOP}
        ranked = rank_candidates(cands, dict(self.th.personas.get(state.get("persona", "executive"), {})), goal_terms)
        quota = {"kpi": max(2, self.th.max_kpis - 4), "bar": 2, "line": 1}
        taken: dict[str, int] = {}
        selection: list[str] = []
        for c in ranked:
            if taken.get(c.kind, 0) < quota[c.kind] and len(selection) < self.th.max_kpis:
                selection.append(c.id)
                taken[c.kind] = taken.get(c.kind, 0) + 1
        source, rationale, events = "rules", "Ranked by persona weights and goal keywords.", {}
        llm_down = state.get("llm_down", False)
        if self.llm is not None and not llm_down:
            try:
                ids, why, reply = ai_service.select_kpis(self.llm, state.get("goal", ""), state.get("persona", "executive"), ranked, self.th.max_kpis)
                selection, source, rationale = ids, "llm", why or rationale
                events = {"provider": reply.provider, "model": reply.model, "latency_ms": round(reply.latency_ms, 1), "attempts": reply.attempts}
            except (LLMUnavailable, ValidationError) as exc:
                events = {"fallback": f"{type(exc).__name__}: {str(exc)[:120]}"}
                llm_down = isinstance(exc, LLMUnavailable)  # skip the second model call if the providers are down
        return {"llm_down": llm_down, "candidates": ranked, "main": main, "selection": selection, "requirements_source": source, "requirements_rationale": rationale,
                "done": [*state["done"], "requirements"],
                "trace": self._event(state, "requirements", t, f"{len(cands)} KPI candidates, {len(selection)} selected via {source}",
                                     {"selected": selection, **events})}

    # ---- 4. KPI computation ------------------------------------------------------------------------------------
    def kpi(self, state: AtlasState) -> dict[str, Any]:
        t = self.clock()
        plan: UnifiedPlan = state["plan"]
        by = {tb.name: tb for tb in state["tables"]}
        profiles, warnings = state["profiles"], list(state.get("warnings", []))
        engine = self.engine_factory()
        widgets: list[dict[str, Any]] = []
        drivers = None
        try:
            def load_and_unify(p: UnifiedPlan) -> int:
                reached = [p.root] + [s.parent_table for s in p.steps]
                keycols = p.key_columns()
                for tn in reached:
                    tb, prof = by[tn], profiles[tn]
                    cols = list(tb.columns)
                    extra = sorted(keycols.get(tn, set()))
                    rows = coerce_table(tb, prof)
                    if extra:
                        rows = [r + tuple(normalize_key(src.get(c)) for c in extra) for r, src in zip(rows, tb.rows)]
                    engine.load_table(tn, cols + [key_col(c) for c in extra], [prof.columns[c].dtype for c in cols] + ["string"] * len(extra), rows)
                sql, _ = unified_sql(p, {tn: list(by[tn].columns) for tn in reached})
                engine.execute(f'CREATE TABLE "unified" AS {sql}')
                return int(engine.scalar('SELECT COUNT(*) FROM "unified"'))

            n_unified = load_and_unify(plan)
            root_rows = len(by[plan.root].rows)
            if n_unified != root_rows:  # cross-stage invariant: a many-to-one join must not change the row count
                warnings.append(f"unified view had {n_unified} rows but the root table has {root_rows}; falling back to the root table only")
                engine.close()
                engine = self.engine_factory()
                plan = UnifiedPlan(plan.root)
                n_unified = load_and_unify(plan)
            engine.lock_down()

            parent_step = {s.parent_table: s for s in plan.steps}
            link_by_id = {l.id: l for l in state["links"]}

            def path_for(sources: tuple[str, ...]) -> tuple[list[str], float]:
                steps: list[JoinStep] = []
                for src in sources:
                    tn = src.split(".")[0]
                    while tn in parent_step and parent_step[tn] not in steps:
                        steps.append(parent_step[tn])
                        tn = parent_step[tn].child_table
                ids = [f"{s.child_table}.{s.child_col}->{s.parent_table}.{s.parent_col}" for s in steps]
                conf = min([link_by_id[i].score for i in ids if i in link_by_id] or [1.0])
                return [i.replace("->", " → ") for i in ids], conf

            for order, c in enumerate(state["candidates"]):
                w: dict[str, Any] = {"id": c.id, "kind": c.kind, "title": c.title, "unit": c.unit, "size": {"kpi": "s", "bar": "m", "line": "l"}[c.kind],
                                     "value": None, "data": [], "formula": c.formula, "sources": list(c.sources), "sql": c.sql, "rows": n_unified,
                                     "tags": list(c.tags), "selected": c.id in state["selection"], "order": 0, "note": "", "join_path": [], "confidence": None}
                if c.id == "link_health":
                    rates = [1 - state["link_checks"][i].orphan_rate for i in c.sources if i in state["link_checks"]]
                    w["value"] = sum(rates) / len(rates) if rates else None
                    w["confidence"] = min(link_by_id[i].score for i in c.sources)
                else:
                    w["join_path"], w["confidence"] = path_for(c.sources)
                    try:
                        cols_, rows_ = engine.query(c.sql, limit=self.th.top_n * 20)
                        if c.kind == "kpi":
                            w["value"] = finite_number(rows_[0][0]) if rows_ and rows_[0][0] is not None else None
                        else:
                            w["data"] = [{"label": str(r[0]), "value": finite_number(r[1])} for r in rows_ if r[1] is not None]
                    except (QueryError, ValidationError) as exc:
                        w["note"] = f"not computed: {exc}"
                        w["selected"] = False
                widgets.append(w)
            sel = state["selection"]
            for w in widgets:
                w["order"] = sel.index(w["id"]) if w["id"] in sel else 100 + widgets.index(w)
            main = state["main"]
            if main.dim_alias and main.time_alias:
                try:
                    _, drows = engine.query(driver_sql("unified", main.expr, main.dim_alias, main.time_alias))
                    drivers = segment_contribution([(r[0], r[1], r[2]) for r in drows], top=3)
                except QueryError:
                    drivers = None
        finally:
            engine.close()
        return {"widgets": widgets, "plan": plan, "drivers": drivers, "warnings": warnings,
                "unified_info": {"rows": n_unified, "columns": sum(len(by[tn].columns) for tn in [plan.root] + [s.parent_table for s in plan.steps])},
                "done": [*state["done"], "kpi"],
                "trace": self._event(state, "kpi", t, f"{len(widgets)} KPIs computed over {n_unified:,} unified rows",
                                     {"widgets_computed": sum(1 for w in widgets if not w["note"]), "unified_rows": n_unified})}

    # ---- 5. insight --------------------------------------------------------------------------------------------
    def insight(self, state: AtlasState) -> dict[str, Any]:
        t = self.clock()
        widgets, status = state["widgets"], state["link_status"]
        n_acc = sum(1 for l in state["links"] if status[l.id] == "accepted" and l.origin == "scored")
        n_rev = sum(1 for s in status.values() if s == "review")
        rows_total = sum(len(tb.rows) for tb in state["tables"])
        facts = insights.build_facts(widgets, len(state["tables"]), rows_total, n_acc, n_rev, state.get("drivers"), state["main"].title)
        text, source, provider, model, details = insights.template_narrative(facts), "template", None, None, {}
        allowed = insights.allowed_values(facts)
        if self.llm is not None and not state.get("llm_down", False):
            try:
                reply = ai_service.write_narrative(self.llm, state.get("goal", ""), state.get("persona", "executive"), insights.facts_for_prompt(facts))
                rep = check_grounding(reply.text, allowed, self.th.ignore_small_int_max)
                if rep.fraction >= 1.0 and reply.text.strip():
                    text, source, provider, model = reply.text.strip(), "llm", reply.provider, reply.model
                else:
                    details = {"rejected_llm_narrative": f"{len(rep.ungrounded)} ungrounded number(s): {list(rep.ungrounded)[:4]}"}
            except LLMUnavailable as exc:
                details = {"fallback": f"LLM unavailable: {str(exc)[:120]}"}
        final = check_grounding(text, allowed, self.th.ignore_small_int_max)
        narrative = {"text": text, "source": source, "provider": provider, "model": model, "grounded_fraction": final.fraction,
                     "ungrounded": list(final.ungrounded), "facts": [{"id": f.id, "label": f.label, "value": f.value} for f in facts]}
        return {"narrative": narrative, "done": [*state["done"], "insight"],
                "trace": self._event(state, "insight", t, f"narrative via {source}; {final.grounded}/{final.total} numbers grounded", details)}
