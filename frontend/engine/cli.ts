/** Developer tool: run the browser engine on a folder of files and print a comparable summary. Used by scripts/parity_check.py. */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { runAnalysis } from "./pipeline";

async function main() {
const [dir, goal = "", persona = "executive", decisionsJson = "{}"] = process.argv.slice(2);
const files = readdirSync(dir).filter((n) => !n.endsWith(".json") || n === "orders.json" || !n.startsWith("gold")).sort().map((name) => ({ name, data: new Uint8Array(readFileSync(join(dir, name))) }));
const r = await runAnalysis({ files, goal, persona, decisions: JSON.parse(decisionsJson) });
const round = (x: number | null) => (x === null ? null : Math.round(x * 1e6) / 1e6);
console.log(JSON.stringify({
  tables: r.tables.map((t) => [t.name, t.n_rows, t.columns.map((c) => `${c.name}:${c.dtype}:${c.role}`)]).sort(),
  links: r.links.map((l) => ({ id: l.id, score: round(l.score), band: l.band, status: l.status, ambiguous: l.ambiguous, orphan: l.check ? round(l.check.orphan_rate) : null, fanout: l.check ? round(l.check.fanout_ratio) : null })).sort((a, b) => (a.id < b.id ? -1 : 1)),
  unified: { root: r.unified!.root, rows: r.unified!.rows, steps: r.unified!.steps.map((s) => `${s.child_table}.${s.child_col}->${s.parent_table}.${s.parent_col}`), unreached: r.unified!.unreached },
  widgets: r.widgets.map((w) => ({ id: w.id, kind: w.kind, selected: w.selected, value: round(w.value), data: w.data.map((p) => [p.label, round(p.value)]), confidence: round(w.confidence), join_path: w.join_path })).sort((a, b) => (a.id < b.id ? -1 : 1)),
  selection: r.widgets.filter((w) => w.selected).map((w) => w.id),
  narrative: r.narrative.text, grounded: r.narrative.grounded_fraction, warnings: r.warnings,
}));
}
main().catch((e) => { console.error(e); process.exit(1); });
