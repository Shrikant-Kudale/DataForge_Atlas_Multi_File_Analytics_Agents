/** Join validation, planning and materialisation of the unified view (port of core/joinplan.py; the SQL join becomes a hash join). */
import { normalizeKey, thresholds as T, type Link } from "./relationships";
import type { TableProfile } from "./profile";
import type { Cell, Table } from "./types";

export interface JoinCheck { n_child: number; n_matched: number; orphan_rate: number; fanout_ratio: number; ok: boolean; fanout_ok: boolean; orphan_ok: boolean; reasons: string[] }

export function checkJoin(child: unknown[], parent: unknown[]): JoinCheck {
  const ck = child.map(normalizeKey);
  const nonnull = ck.filter((k): k is string => k !== null);
  if (!nonnull.length) return { n_child: 0, n_matched: 0, orphan_rate: 1, fanout_ratio: 1, ok: false, fanout_ok: true, orphan_ok: false, reasons: ["child key column has no values"] };
  const mult = new Map<string, number>();
  for (const v of parent) { const k = normalizeKey(v); if (k !== null) mult.set(k, (mult.get(k) ?? 0) + 1); }
  let matched = 0;
  for (const k of nonnull) if (mult.has(k)) matched++;
  const orphan = 1 - matched / nonnull.length;
  let out = 0;
  for (const k of ck) out += Math.max(1, k === null ? 0 : mult.get(k) ?? 0);
  const fanout = out / ck.length;
  const v = T.validation;
  const fanOk = fanout <= v.max_fanout, orphOk = orphan <= v.max_orphan;
  const reasons: string[] = [];
  if (!fanOk) reasons.push(`fan-out ${fanout.toFixed(2)} exceeds ${v.max_fanout.toFixed(2)}`);
  if (!orphOk) reasons.push(`orphan rate ${(orphan * 100).toFixed(1)}% exceeds ${(v.max_orphan * 100).toFixed(0)}%`);
  return { n_child: nonnull.length, n_matched: matched, orphan_rate: orphan, fanout_ratio: fanout, ok: fanOk && orphOk, fanout_ok: fanOk, orphan_ok: orphOk, reasons };
}

export interface JoinStep { child_table: string; child_col: string; parent_table: string; parent_col: string }
export interface UnifiedPlan { root: string; steps: JoinStep[]; unreached: string[] }

export function planUnified(tableRows: Record<string, number>, accepted: Link[]): UnifiedPlan | null {
  const names = Object.keys(tableRows);
  if (!names.length) return null;
  const parents = new Set(accepted.map((l) => l.parent_table));
  const outCount = new Map<string, number>();
  for (const l of accepted) outCount.set(l.child_table, (outCount.get(l.child_table) ?? 0) + 1);
  let roots = names.filter((t) => !parents.has(t) && (outCount.get(t) ?? 0) > 0);
  if (!roots.length) roots = names;
  roots.sort((a, b) => (outCount.get(b) ?? 0) - (outCount.get(a) ?? 0) || tableRows[b] - tableRows[a] || (a < b ? -1 : 1));
  const plan: UnifiedPlan = { root: roots[0], steps: [], unreached: [] };
  const reached = new Set([plan.root]);
  const frontier = [plan.root];
  const ordered = [...accepted].sort((a, b) => b.score - a.score || (a.id < b.id ? -1 : 1));
  while (frontier.length) {
    const cur = frontier.shift()!;
    for (const l of ordered) if (l.child_table === cur && !reached.has(l.parent_table)) {
      plan.steps.push({ child_table: l.child_table, child_col: l.child_col, parent_table: l.parent_table, parent_col: l.parent_col });
      reached.add(l.parent_table); frontier.push(l.parent_table);
    }
  }
  plan.unreached = names.filter((t) => !reached.has(t)).sort();
  return plan;
}

/** The linked data as one wide, read-only view: for each unified row, which row of each table it came from. */
export class Unified {
  readonly tables: string[];
  private cache = new Map<string, Cell[]>();
  constructor(readonly plan: UnifiedPlan, readonly rowIndex: Record<string, Int32Array>, readonly size: number, private profiles: Record<string, TableProfile>) { this.tables = Object.keys(rowIndex); }

  /** alias is "table__column" */
  col(alias: string): Cell[] {
    const hit = this.cache.get(alias);
    if (hit) return hit;
    const sep = alias.indexOf("__");
    const table = alias.slice(0, sep), column = alias.slice(sep + 2);
    const src = this.profiles[table].typed[column], idx = this.rowIndex[table];
    const out: Cell[] = new Array(this.size);
    for (let i = 0; i < this.size; i++) out[i] = idx[i] >= 0 ? src[idx[i]] : null;
    this.cache.set(alias, out);
    return out;
  }
}

export function buildUnified(plan: UnifiedPlan, tables: Record<string, Table>, profiles: Record<string, TableProfile>): Unified {
  const rootN = tables[plan.root].rows.length;
  let idx: Record<string, number[]> = { [plan.root]: Array.from({ length: rootN }, (_, i) => i) };
  for (const s of plan.steps) {
    const parentIndex = new Map<string, number[]>();
    tables[s.parent_table].rows.forEach((r, i) => { const k = normalizeKey(r[s.parent_col]); if (k !== null) { const a = parentIndex.get(k); if (a) a.push(i); else parentIndex.set(k, [i]); } });
    const childRows = tables[s.child_table].rows;
    const next: Record<string, number[]> = {};
    for (const t of Object.keys(idx)) next[t] = [];
    next[s.parent_table] = [];
    const n = idx[s.child_table].length;
    for (let r = 0; r < n; r++) {
      const ci = idx[s.child_table][r];
      const k = ci >= 0 ? normalizeKey(childRows[ci][s.child_col]) : null;
      const matches = k === null ? undefined : parentIndex.get(k);
      const reps = matches ? matches.length : 1;  // LEFT JOIN: an unmatched row survives once, a multiply-matched row is repeated
      for (let m = 0; m < reps; m++) {
        for (const t of Object.keys(idx)) next[t].push(idx[t][r]);
        next[s.parent_table].push(matches ? matches[m] : -1);
      }
    }
    idx = next;
  }
  const size = idx[plan.root].length;
  return new Unified(plan, Object.fromEntries(Object.entries(idx).map(([t, a]) => [t, Int32Array.from(a)])), size, profiles);
}
