/** KPI candidates, ranking and execution. Candidates are fixed templates over named columns; nothing is evaluated from text (port of core/kpi.py). */
import { humanize, tokens } from "./text";
import type { Unified } from "./joins";
import type { Cell, Dtype, Role } from "./types";

export interface UCol { alias: string; table: string; col: string; dtype: Dtype; role: Role; nDistinct: number; pii: boolean; isKey: boolean }
export type Expr = { t: "col"; col: string } | { t: "prod"; a: string; b: string } | { t: "one" };
export type Spec =
  | { t: "count" } | { t: "distinct"; col: string } | { t: "sum"; expr: Expr } | { t: "avg"; expr: Expr }
  | { t: "group"; dim: string; expr: Expr; limit: number } | { t: "month"; time: string; expr: Expr } | { t: "linkHealth" };
export interface Candidate {
  id: string; kind: "kpi" | "bar" | "line"; title: string; formula: string; sources: string[]; tags: string[]; unit: string; spec: Spec; why: string; how: string;
}
export interface MainInfo { expr: Expr; title: string; unit: string; dimAlias: string | null; timeAlias: string | null }

const REVENUE = new Set("revenue sales amount total price spend".split(" "));
const QTY = new Set("qty quantity units count".split(" "));
const SEGMENT = new Set("category status city region segment type channel country state tier".split(" "));
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60);
const hint = (c: UCol, set: Set<string>) => tokens(c.col).some((t) => set.has(t));
const lower = (s: string) => s.toLowerCase();

export function generateCandidates(cols: UCol[], root: string, topN: number): { candidates: Candidate[]; main: MainInfo } {
  const out: Candidate[] = [];
  const measures = cols.filter((c) => c.role === "measure" && !c.pii);
  const dims = cols.filter((c) => c.role === "dimension" && c.nDistinct >= 2 && c.nDistinct <= 50 && !c.pii);
  const times = cols.filter((c) => c.role === "time");
  const ids = cols.filter((c) => c.role === "id" && !["_rid", "_parent_rid"].includes(c.col) && !c.pii);
  const price = measures.find((c) => hint(c, REVENUE));
  const qty = measures.find((c) => hint(c, QTY) && (!price || c.alias !== price.alias));
  const rootName = humanize(root).toLowerCase();

  out.push({ id: `rows_${slug(root)}`, kind: "kpi", title: `${humanize(root)} rows`, formula: `COUNT(*) over ${root}`, sources: [root], tags: ["volume"], unit: "count", spec: { t: "count" },
    why: "A quick check that all of your data was read.", how: `Counts every row in ${rootName}.` });
  const seen = new Set<string>();
  for (const c of ids) if (c.isKey && !seen.has(c.table)) {
    seen.add(c.table);
    out.push({ id: `distinct_${slug(c.table)}`, kind: "kpi", title: `Distinct ${humanize(c.table).toLowerCase()}`, formula: `COUNT(DISTINCT ${c.table}.${c.col})`, sources: [`${c.table}.${c.col}`],
      tags: ["volume"], unit: "count", spec: { t: "distinct", col: c.alias }, why: `How many different ${humanize(c.table).toLowerCase()} appear in your data.`, how: `Counts each ${lower(humanize(c.table))} once, however often it shows up.` });
  }
  let main: Expr | null = null, mainTitle: string | null = null, mainSources: string[] = [], mainUnit = "";
  if (price && qty) {
    const expr: Expr = { t: "prod", a: qty.alias, b: price.alias };
    main = expr; mainTitle = "Revenue"; mainUnit = "currency"; mainSources = [`${qty.table}.${qty.col}`, `${price.table}.${price.col}`];
    out.push({ id: "revenue_total", kind: "kpi", title: "Revenue", formula: `SUM(${qty.col} * ${price.col})`, sources: mainSources, tags: ["revenue"], unit: "currency", spec: { t: "sum", expr },
      why: "Your headline number: the total value of what was sold.", how: `Multiplies ${humanize(qty.col).toLowerCase()} by ${humanize(price.col).toLowerCase()} on every row, then adds it all up.` });
    out.push({ id: "revenue_avg_line", kind: "kpi", title: "Average line value", formula: `AVG(${qty.col} * ${price.col})`, sources: mainSources, tags: ["revenue", "quality"], unit: "currency", spec: { t: "avg", expr },
      why: "The typical size of one sale. Watch it to spot bigger or smaller baskets.", how: "The average of quantity times price across all rows." });
  }
  for (const m of measures) {
    if (main && (m.alias === price?.alias || m.alias === qty?.alias)) continue;
    const unit = hint(m, REVENUE) ? "currency" : "";
    const tags = unit ? ["revenue"] : ["volume"];
    const label = humanize(m.alias).toLowerCase();
    const col: Expr = { t: "col", col: m.alias };
    if (m.table === root) out.push({ id: `sum_${slug(m.alias)}`, kind: "kpi", title: `Total ${label}`, formula: `SUM(${m.table}.${m.col})`, sources: [`${m.table}.${m.col}`], tags, unit, spec: { t: "sum", expr: col },
      why: `The grand total of ${label}.`, how: `Adds up ${label} across all rows.` });
    out.push({ id: `avg_${slug(m.alias)}`, kind: "kpi", title: `Average ${label}${m.table === root ? "" : ` (${humanize(m.table).toLowerCase()})`}`, formula: `AVG(${m.table}.${m.col})`, sources: [`${m.table}.${m.col}`],
      tags: ["quality"], unit, spec: { t: "avg", expr: col }, why: `The typical ${label}. Helps you spot unusually high or low values.`, how: `The average ${label} across all rows.` });
    if (!main && mainTitle === null) { main = col; mainTitle = humanize(m.alias); mainUnit = unit; mainSources = [`${m.table}.${m.col}`]; }
  }
  if (!main) { main = { t: "one" }; mainTitle = "Rows"; mainUnit = "count"; }
  const title = mainTitle as string;
  const sorted = [...dims].sort((a, b) => Number(!hint(a, SEGMENT)) - Number(!hint(b, SEGMENT)) || a.nDistinct - b.nDistinct || (a.alias < b.alias ? -1 : 1));
  for (const d of sorted.slice(0, 3)) {
    const dl = humanize(d.alias).toLowerCase();
    out.push({ id: `by_${slug(d.alias)}`, kind: "bar", title: `${title} by ${dl}`, formula: `SUM(${title.toLowerCase()}) GROUP BY ${d.col}`, sources: [`${d.table}.${d.col}`, ...mainSources], tags: ["segment"], unit: mainUnit,
      spec: { t: "group", dim: d.alias, expr: main, limit: topN }, why: `Shows which ${dl} brings in the most ${title.toLowerCase()}, so you know where to focus.`, how: `Groups the rows by ${dl} and adds up ${title.toLowerCase()} for each group.` });
  }
  if (times.length) {
    const t = times[0];
    out.push({ id: `trend_${slug(t.alias)}`, kind: "line", title: `${title} by month`, formula: `SUM(${title.toLowerCase()}) GROUP BY month(${t.col})`, sources: [`${t.table}.${t.col}`, ...mainSources], tags: ["growth"], unit: mainUnit,
      spec: { t: "month", time: t.alias, expr: main }, why: `Shows how ${title.toLowerCase()} rises and falls over time, so you can spot growth or a dip early.`, how: `Adds up ${title.toLowerCase()} for each calendar month.` });
  }
  return { candidates: out, main: { expr: main, title, unit: mainUnit, dimAlias: sorted[0]?.alias ?? null, timeAlias: times[0]?.alias ?? null } };
}

export function rankCandidates(cands: Candidate[], weights: Record<string, number>, goalTerms: Set<string>): Candidate[] {
  const score = (c: Candidate) => {
    let s = c.tags.reduce((a, t) => a + (weights[t] ?? 0), 0);
    const words = new Set([...tokens(c.title), ...c.sources.flatMap(tokens)]);
    let hits = 0;
    for (const w of words) if (goalTerms.has(w)) hits++;
    return s + 1.5 * hits;
  };
  return cands.map((c) => ({ c, s: score(c) })).sort((a, b) => b.s - a.s || (a.c.id < b.c.id ? -1 : a.c.id > b.c.id ? 1 : 0)).map((x) => x.c);
}

// ---- execution over the unified view --------------------------------------------------------------------------------
const num = (v: Cell): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

function exprValues(u: Unified, e: Expr): (number | null)[] {
  if (e.t === "one") return new Array(u.size).fill(1);
  if (e.t === "col") return u.col(e.col).map(num);
  const a = u.col(e.a), b = u.col(e.b);
  return a.map((x, i) => { const p = num(x), q = num(b[i]); return p === null || q === null ? null : p * q; });
}
function sumOf(vals: (number | null)[]): number | null { let s = 0, any = false; for (const v of vals) if (v !== null) { s += v; any = true; } return any ? s : null; }

export function runScalar(u: Unified, spec: Spec): number | null {
  if (spec.t === "count") return u.size;
  if (spec.t === "distinct") return new Set(u.col(spec.col).filter((v) => v !== null).map(String)).size;
  if (spec.t === "sum") return sumOf(exprValues(u, spec.expr));
  if (spec.t === "avg") { const v = exprValues(u, spec.expr).filter((x): x is number => x !== null); return v.length ? sumOf(v)! / v.length : null; }
  return null;
}

export function runSeries(u: Unified, spec: Spec): { label: string; value: number }[] {
  if (spec.t === "group") {
    const dim = u.col(spec.dim), vals = exprValues(u, spec.expr), acc = new Map<string, number | null>();
    for (let i = 0; i < u.size; i++) { if (dim[i] === null) continue; const k = String(dim[i]); const v = vals[i]; acc.set(k, v === null ? acc.get(k) ?? null : (acc.get(k) ?? 0) + v); }
    return [...acc.entries()].filter((e): e is [string, number] => e[1] !== null).sort((a, b) => b[1] - a[1]).slice(0, spec.limit).map(([label, value]) => ({ label, value }));
  }
  if (spec.t === "month") {
    const t = u.col(spec.time), vals = exprValues(u, spec.expr), acc = new Map<string, number | null>();
    for (let i = 0; i < u.size; i++) { if (t[i] === null) continue; const k = String(t[i]).slice(0, 7); const v = vals[i]; acc.set(k, v === null ? acc.get(k) ?? null : (acc.get(k) ?? 0) + v); }
    return [...acc.entries()].filter((e): e is [string, number] => e[1] !== null).sort((a, b) => (a[0] < b[0] ? -1 : 1)).map(([label, value]) => ({ label, value }));
  }
  return [];
}

/** Last month versus the month before, per segment (port of driver_sql). */
export function driverRows(u: Unified, main: MainInfo): [string, number, number][] {
  if (!main.dimAlias || !main.timeAlias) return [];
  const dim = u.col(main.dimAlias), t = u.col(main.timeAlias), vals = exprValues(u, main.expr);
  const months = new Set<string>(), cell = new Map<string, number>();
  for (let i = 0; i < u.size; i++) {
    if (dim[i] === null || t[i] === null) continue;
    const mo = String(t[i]).slice(0, 7); months.add(mo);
    if (vals[i] !== null) { const k = `${mo}\u0000${dim[i]}`; cell.set(k, (cell.get(k) ?? 0) + (vals[i] as number)); }
  }
  const last2 = [...months].sort().reverse().slice(0, 2);
  if (!last2.length) return [];
  const prevM = last2[last2.length - 1], curM = last2[0];
  const segs = new Set<string>();
  for (let i = 0; i < u.size; i++) if (dim[i] !== null && t[i] !== null && last2.includes(String(t[i]).slice(0, 7))) segs.add(String(dim[i]));
  return [...segs].map((s) => [s, cell.get(`${prevM}\u0000${s}`) ?? 0, cell.get(`${curM}\u0000${s}`) ?? 0]);
}

export interface Driver { label: string; previous: number; current: number; delta: number; share: number }
export function segmentContribution(rows: [string, number, number][], top = 3): { total: number; drivers: Driver[] } {
  const clean = rows.filter(([, p, c]) => Number.isFinite(p) && Number.isFinite(c));
  const total = clean.reduce((s, [, p, c]) => s + (c - p), 0);
  const drivers = clean.map(([label, p, c]) => ({ label, previous: p, current: c, delta: c - p, share: total ? (c - p) / total : 0 }))
    .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta) || (a.label < b.label ? -1 : 1));
  return { total, drivers: drivers.slice(0, top) };
}
