/** Column typing, roles and statistics; NaN, infinity and out-of-range numbers are dropped and counted (port of core/profiling.py). */
import { ID_TOKENS, isPiiColumn, maskValue, tokens } from "./text";
import type { Cell, Dtype, Role, Table } from "./types";

export interface ColumnProfile {
  name: string; dtype: Dtype; role: Role; n_rows: number; null_rate: number; n_distinct: number; unique_ratio: number;
  minimum: string | number | null; maximum: string | number | null; samples: string[]; pii: boolean; bad_values: number;
}
export interface TableProfile { name: string; n_rows: number; columns: Record<string, ColumnProfile>; typed: Record<string, Cell[]> }

const INT = /^[+-]?\d{1,18}$/;
const FLOAT = /^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$/;
const ZERO_LEAD = /^[+-]?0\d+$/;
const ISO_DATE = /^(\d{4})[-/](\d{2})[-/](\d{2})(?:[T ]\d{2}:\d{2}:\d{2}Z?)?$/;
const DMY_MON = /^(\d{1,2})-([A-Za-z]{3})-(\d{4})$/;
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const MEASURE_HINTS = new Set("amount price total revenue cost qty quantity count sales score rating margin profit discount weight age spend".split(" "));
const MAX_ABS = 1e18;
const BAD_WORDS = new Set(["nan", "inf", "-inf", "+inf", "infinity", "-infinity"]);

const pad = (n: number) => String(n).padStart(2, "0");
const validDate = (y: number, m: number, d: number) => { const dt = new Date(Date.UTC(y, m - 1, d)); return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d; };
const dateCache = new Map<string, string | null>();

/** ISO yyyy-mm-dd, or null. Cheap pattern checks first; cached because columns repeat values. */
export function parseDate(s: string): string | null {
  const hit = dateCache.get(s);
  if (hit !== undefined) return hit;
  let out: string | null = null;
  let m = ISO_DATE.exec(s);
  if (m) { const [y, mo, d] = [+m[1], +m[2], +m[3]]; if (validDate(y, mo, d)) out = `${m[1]}-${pad(mo)}-${pad(d)}`; }
  else if ((m = DMY_MON.exec(s))) { const mo = MONTHS.indexOf(m[2].toLowerCase()) + 1; if (mo && validDate(+m[3], mo, +m[1])) out = `${m[3]}-${pad(mo)}-${pad(+m[1])}`; }
  if (dateCache.size > 100_000) dateCache.clear();
  dateCache.set(s, out);
  return out;
}

type Kind = "int" | "float" | "bool" | "date" | "string" | "bad" | null;

export function kindOf(v: Cell | undefined): Kind {
  if (v === null || v === undefined) return null;
  if (typeof v === "boolean") return "bool";
  if (typeof v === "number") {
    if (!Number.isFinite(v) || Math.abs(v) > MAX_ABS) return "bad";
    return Number.isInteger(v) ? (Number.isSafeInteger(v) ? "int" : "string") : "float";
  }
  const s = String(v).trim();
  if (!s) return null;
  const low = s.toLowerCase();
  if (low === "true" || low === "false") return "bool";
  if (ZERO_LEAD.test(s)) return "string";
  if (INT.test(s)) return Number.isSafeInteger(Number(s)) ? "int" : "string";
  if (FLOAT.test(s)) { const f = Number(s); return Number.isFinite(f) && Math.abs(f) <= MAX_ABS ? "float" : "bad"; }
  if (BAD_WORDS.has(low)) return "bad";
  return parseDate(s) ? "date" : "string";
}

export function inferDtype(values: Cell[]): Dtype {
  const c: Record<string, number> = {};
  let n = 0;
  for (const v of values) { const k = kindOf(v); if (k) { c[k] = (c[k] ?? 0) + 1; n++; } }
  if (!n) return "string";
  const good = n - (c.bad ?? 0);
  if (good === 0) return "string";
  const numeric = (c.int ?? 0) + (c.float ?? 0);
  if ((c.bool ?? 0) === good) return "bool";
  if ((c.bad ?? 0) / n <= 0.2 && numeric / good >= 0.95 && !(c.string ?? 0)) return c.float ? "float" : "int";
  if ((c.date ?? 0) / n >= 0.95) return "date";
  return "string";
}

export function coerceValue(v: Cell | undefined, dtype: Dtype): { value: Cell; bad: boolean } {
  const k = kindOf(v);
  if (k === null) return { value: null, bad: false };
  if (k === "bad") return { value: null, bad: true };
  const s = typeof v === "string" ? v.trim() : v;
  if (dtype === "int") { const n = typeof s === "number" ? s : Number(s); return Number.isFinite(n) && Number.isInteger(n) ? { value: n, bad: false } : { value: null, bad: true }; }
  if (dtype === "float") { const f = typeof s === "number" ? s : Number(s); return Number.isFinite(f) && Math.abs(f) <= MAX_ABS ? { value: f, bad: false } : { value: null, bad: true }; }
  if (dtype === "bool") return { value: typeof s === "boolean" ? s : String(s).toLowerCase() === "true", bad: false };
  if (dtype === "date") { const d = parseDate(String(s)); return d ? { value: d, bad: false } : { value: null, bad: true }; }
  return { value: String(s).trim(), bad: false };
}

function roleOf(name: string, dtype: Dtype, nDistinct: number, uniqueRatio: number, nRows: number): Role {
  const toks = tokens(name);
  const hasId = toks.some((t) => ID_TOKENS.has(t));
  if (dtype === "date") return "time";
  if ((dtype === "int" || dtype === "string") && (hasId || ["_rid", "_parent_rid", "line_no"].includes(name))) return "id";
  if ((dtype === "int" || dtype === "string") && uniqueRatio >= 0.98 && nRows >= 20) return "id";
  if (dtype === "float") return "measure";
  if (dtype === "int") return hasId === false && (toks.some((t) => MEASURE_HINTS.has(t)) || nDistinct > 12) ? "measure" : "dimension";
  if (dtype === "bool") return "dimension";
  return nDistinct <= Math.max(50, Math.floor(0.2 * nRows)) && uniqueRatio <= 0.9 ? "dimension" : "text";
}

export function profileColumn(name: string, values: Cell[]): { profile: ColumnProfile; typed: Cell[] } {
  const dtype = inferDtype(values);
  const typed: Cell[] = new Array(values.length);
  let bad = 0, nonNull = 0;
  const distinct = new Set<string>();
  let lo: string | number | null = null, hi: string | number | null = null;
  const ordered = dtype === "int" || dtype === "float" || dtype === "date";
  for (let i = 0; i < values.length; i++) {
    const { value, bad: b } = coerceValue(values[i], dtype);
    typed[i] = value;
    if (b) bad++;
    if (value !== null) {
      nonNull++; distinct.add(String(value));
      if (ordered) { const x = value as string | number; if (lo === null || x < lo) lo = x; if (hi === null || x > hi) hi = x; }
    }
  }
  const n = values.length;
  const uniqueRatio = nonNull ? distinct.size / nonNull : 0;
  const samples = [...distinct].sort().slice(0, 5);
  const pii = isPiiColumn(name, samples);
  const role = roleOf(name, dtype, distinct.size, uniqueRatio, n);
  return {
    typed,
    profile: { name, dtype, role, n_rows: n, null_rate: n ? (n - nonNull - bad) / n : 0, n_distinct: distinct.size, unique_ratio: uniqueRatio, minimum: lo, maximum: hi,
      samples: pii ? samples.map(maskValue) : samples, pii, bad_values: bad },
  };
}

export function profileTable(t: Table): TableProfile {
  const columns: Record<string, ColumnProfile> = {}, typed: Record<string, Cell[]> = {};
  for (const c of t.columns) {
    const r = profileColumn(c, t.rows.map((row) => row[c] as Cell));
    columns[c] = r.profile; typed[c] = r.typed;
  }
  return { name: t.name, n_rows: t.rows.length, columns, typed };
}
