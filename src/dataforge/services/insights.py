"""Facts, deterministic narrative and the Markdown report. Every number in the narrative comes from a Fact."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    id: str
    label: str
    value: float
    sentence: str


def fmt(v: float, unit: str = "") -> str:
    return f"{round(v):,}" if unit == "count" else f"{v:,.2f}"


def build_facts(widgets: list[dict], n_tables: int, rows_total: int, n_accepted: int, n_review: int,
                drivers: tuple[float, list] | None, main_title: str) -> list[Fact]:
    facts: list[Fact] = [Fact("rows", "Rows read", float(rows_total),
                              f"The files were read into {n_tables} tables holding {rows_total:,} rows.")]
    if n_accepted or n_review:
        facts.append(Fact("links", "Relationships accepted", float(n_accepted),
                          f"{n_accepted} relationship(s) were accepted automatically and {n_review} need review."))
    for w in widgets:
        if not w["selected"]:
            continue
        if w["kind"] == "kpi" and w["value"] is not None:
            v = w["value"]
            if w["id"] == "link_health":
                facts.append(Fact(w["id"], w["title"], v, f"{w['title']} is {v:.1%} across accepted relationships."))
            else:
                facts.append(Fact(w["id"], w["title"], v, f"{w['title']} is {fmt(v, w['unit'])}."))
        elif w["kind"] == "bar" and w["data"]:
            total = sum(p["value"] for p in w["data"])
            top = w["data"][0]
            share = top["value"] / total if total else 0.0
            facts.append(Fact(w["id"], f"Top segment: {w['title']}", top["value"],
                              f"{top['label']} leads {w['title'].lower()} at {fmt(top['value'], w['unit'])} ({share:.1%} of the shown total)."))
            facts.append(Fact(w["id"] + "_share", "Top segment share", share, ""))
        elif w["kind"] == "line" and len(w["data"]) >= 2:
            prev, last = w["data"][-2], w["data"][-1]
            if prev["value"]:
                pct = (last["value"] - prev["value"]) / abs(prev["value"])
                facts.append(Fact(w["id"], f"Latest change: {w['title']}", pct,
                                  f"{w['title']} moved {pct * 100:+.1f}% from {prev['label']} to {last['label']} "
                                  f"({fmt(prev['value'], w['unit'])} to {fmt(last['value'], w['unit'])}); the latest month may be incomplete."))
                facts.append(Fact(w["id"] + "_prev", "Previous period", prev["value"], ""))
                facts.append(Fact(w["id"] + "_last", "Latest period", last["value"], ""))
    if drivers and drivers[1]:
        total, top = drivers
        d = top[0]
        facts.append(Fact("driver", f"Largest driver: {d.label}", d.delta,
                          f"{d.label} contributed {fmt(d.delta)} of the {fmt(total)} month-over-month change in {main_title.lower()}."))
        facts.append(Fact("driver_total", "Total month-over-month change", total, ""))
    return facts


def template_narrative(facts: list[Fact]) -> str:
    return " ".join(f.sentence for f in facts if f.sentence)


def allowed_values(facts: list[Fact]) -> list[float]:
    return [f.value for f in facts]


def facts_for_prompt(facts: list[Fact]) -> str:
    return "\n".join(f"- {f.label}: {f.sentence}" for f in facts if f.sentence)


def report_markdown(goal: str, persona: str, tables: list[dict], links: list[dict], widgets: list[dict],
                    narrative: str, warnings: list[str], run_id: str) -> str:
    out = ["# DataForge Atlas report", f"Run `{run_id}` · persona: {persona}", ""]
    if goal:
        out += [f"**Goal:** {goal}", ""]
    out += ["## Summary", narrative or "No narrative was produced.", "", "## Data sources", "| Table | Source | Rows | Columns |", "|---|---|---:|---:|"]
    out += [f"| {t['name']} | {t['source']} | {t['n_rows']:,} | {len(t['columns'])} |" for t in tables]
    out += ["", "## Relationships", "| Link | Score | Status | Orphans |", "|---|---:|---|---:|"]
    for l in links:
        orphan = f"{l['check']['orphan_rate']:.1%}" if l.get("check") else "n/a"
        out.append(f"| {l['id']} | {l['score']:.2f} | {l['status']} | {orphan} |")
    out += ["", "## Key figures"]
    for w in widgets:
        if not w["selected"]:
            continue
        if w["kind"] == "kpi" and w["value"] is not None:
            out.append(f"- **{w['title']}**: {fmt(w['value'], w['unit']) if w['id'] != 'link_health' else format(w['value'], '.1%')} (`{w['formula']}`)")
        elif w["data"]:
            out.append(f"- **{w['title']}**: " + ", ".join(f"{p['label']} {fmt(p['value'], w['unit'])}" for p in w["data"][:5]))
    if warnings:
        out += ["", "## Data quality notes"] + [f"- {w}" for w in warnings]
    out += ["", "_Every figure above is computed by SQL over the linked data; the narrative is checked against those figures._"]
    return "\n".join(out)
