/** Cross-file relationship discovery: deterministic scoring, never decided by a language model (port of core/relationships.py). */
import T from "./thresholds.json";
import { canonicalTokens, dice, singular, tokens, trigrams } from "./text";
import type { TableProfile } from "./profile";
import type { StructuralLink, Table } from "./types";

export type Thresholds = typeof T;
export const thresholds: Thresholds = T;
const STRUCTURAL_COLS = new Set(["_rid", "_parent_rid", "line_no"]);
const ZERO_RUN = /(?<!\d)0+(?=\d)/g;

export function normalizeKey(v: unknown): string | null {
  if (v === null || v === undefined) return null;
  const s = String(v).trim().toLowerCase();
  return s ? s.replace(ZERO_RUN, "") : null;
}

const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
export function crc32(s: string): number {
  const b = new TextEncoder().encode(s);
  let c = 0xffffffff;
  for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

export interface KeyIndex { table: string; col: string; dtype: string; nNonnull: number; nDistinct: number; uniqueRatio: number; counts: Map<string, number> }
export interface Link {
  id: string; child_table: string; child_col: string; parent_table: string; parent_col: string;
  name: number; containment: number; overlap: number; card: number; type: number; score: number;
  band: "accept" | "review" | "reject"; origin: "scored" | "structural"; ambiguous: boolean; reason: string;
}
export const linkId = (ct: string, cc: string, pt: string, pc: string) => `${ct}.${cc}->${pt}.${pc}`;

export function buildKeyIndex(table: Table, col: string, dtype: string): KeyIndex {
  const counts = new Map<string, number>();
  let n = 0;
  for (const r of table.rows) { const k = normalizeKey(r[col]); if (k !== null) { counts.set(k, (counts.get(k) ?? 0) + 1); n++; } }
  return { table: table.name, col, dtype, nNonnull: n, nDistinct: counts.size, uniqueRatio: n ? counts.size / n : 0, counts };
}

const tokMatch = (a: string, b: string) => a === b || (Math.min(a.length, b.length) >= 3 && (a.startsWith(b) || b.startsWith(a)));

export function nameSimilarity(childCol: string, parentTable: string, parentCol: string): number {
  const ct = canonicalTokens(childCol);
  if ([...ct].every((t) => t === "id")) return 0;  // a bare 'id' names nothing
  const pt = canonicalTokens(parentCol);
  const tableTokens = new Set(tokens(parentTable).map(singular));
  const bareId = [...pt].every((t) => t === "id");
  const parentFull = bareId ? new Set([...pt, ...tableTokens]) : pt;
  let matched = 0;
  for (const a of ct) if ([...parentFull].some((b) => tokMatch(a, b))) matched++;
  const denom = ct.size + parentFull.size - matched;
  const jac = denom ? matched / denom : 0;
  const tri = dice(trigrams([...ct].sort().join("")), trigrams([...parentFull].sort().join("")));
  return Math.max(jac, tri);
}

function containment(child: KeyIndex, parent: KeyIndex, cap: number): number {
  let entries = [...child.counts.entries()];
  if (child.nDistinct > cap) { const step = Math.ceil(child.nDistinct / cap); entries = entries.filter(([v]) => crc32(v) % step === 0); }
  let total = 0, hit = 0;
  for (const [v, n] of entries) { total += n; if (parent.counts.has(v)) hit += n; }
  return total ? hit / total : 0;
}

const typeCompat = (a: string, b: string) => (a === b ? 1 : (a === "int" && b === "string") || (a === "string" && b === "int") ? 0.6 : 0);

export function bandFor(score: number, card: number, name: number, th: Thresholds = T): "accept" | "review" | "reject" {
  let band: "accept" | "review" | "reject" = score >= th.scoring.accept ? "accept" : score >= th.scoring.review ? "review" : "reject";
  if (band === "accept" && card < 1 && name < th.scoring.one_to_one_min_name) band = "review";
  return band;
}

export function scorePair(child: KeyIndex, parent: KeyIndex, th: Thresholds = T): { link: Link; containment: number } | null {
  const tc = typeCompat(child.dtype, parent.dtype);
  if (tc === 0 || child.nDistinct === 0) return null;
  const s = th.scoring;
  const cont = containment(child, parent, s.sample_distinct_cap);
  const overlap = cont * Math.min(1, child.nDistinct / s.min_child_distinct);
  const card = child.uniqueRatio < s.unique_key_ratio ? 1 : 0.6;
  const name = nameSimilarity(child.col, parent.table, parent.col);
  let score = s.w_name * name + s.w_overlap * overlap + s.w_card * card + s.w_type * tc;
  score = Number.isFinite(score) ? Math.min(Math.max(score, 0), 1) : 0;
  return { containment: cont, link: { id: linkId(child.table, child.col, parent.table, parent.col), child_table: child.table, child_col: child.col, parent_table: parent.table,
    parent_col: parent.col, name, containment: cont, overlap, card, type: tc, score, band: bandFor(score, card, name, th), origin: "scored", ambiguous: false, reason: "" } };
}

export function discoverLinks(tables: Table[], profiles: Record<string, TableProfile>, structural: StructuralLink[] = [], th: Thresholds = T): Link[] {
  const idx: KeyIndex[] = [];
  for (const t of tables) for (const [c, cp] of Object.entries(profiles[t.name].columns)) {
    if (!STRUCTURAL_COLS.has(c) && (cp.dtype === "int" || cp.dtype === "string") && ["id", "dimension", "text"].includes(cp.role) && cp.n_distinct >= 2) idx.push(buildKeyIndex(t, c, cp.dtype));
  }
  const parents = idx.filter((k) => k.uniqueRatio >= th.scoring.unique_key_ratio);
  const best = new Map<string, Link>();
  for (const p of parents) for (const ch of idx) {
    if (ch.table === p.table) continue;
    const r = scorePair(ch, p, th);
    if (!r || r.containment < 0.2) continue;
    const key = [`${ch.table}\u0000${ch.col}`, `${p.table}\u0000${p.col}`].sort().join("\u0001");
    const cur = best.get(key);
    // unique-to-unique pairs appear in both directions: keep the better supported one (shorter id wins a tie, as in the Python engine)
    if (!cur || r.link.score > cur.score || (r.link.score === cur.score && r.link.id.length < cur.id.length)) best.set(key, r.link);
  }
  const byChild = new Map<string, Link[]>();
  for (const l of best.values()) { const k = `${l.child_table}\u0000${l.child_col}`; byChild.set(k, [...(byChild.get(k) ?? []), l]); }
  const out: Link[] = [];
  for (const lst of byChild.values()) {
    lst.sort((a, b) => b.score - a.score || b.name - a.name || (a.parent_table < b.parent_table ? -1 : a.parent_table > b.parent_table ? 1 : a.parent_col < b.parent_col ? -1 : a.parent_col > b.parent_col ? 1 : 0));
    const top = lst[0];
    out.push({ ...top, ambiguous: lst.length > 1 && lst[1].parent_table !== top.parent_table && top.score - lst[1].score < 0.05 });
  }
  for (const s of structural) out.push({ id: linkId(s.childTable, s.childCol, s.parentTable, s.parentCol), child_table: s.childTable, child_col: s.childCol, parent_table: s.parentTable,
    parent_col: s.parentCol, name: 1, containment: 1, overlap: 1, card: 1, type: 1, score: 1, band: "accept", origin: "structural", ambiguous: false, reason: s.reason });
  out.sort((a, b) => b.score - a.score || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  return out;
}
