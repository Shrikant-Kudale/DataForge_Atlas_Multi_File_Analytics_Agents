import { humanize } from "../engine/text";
import type { ColumnInfo, LinkInfo } from "./types";

export const niceTable = (name: string) => humanize(name.replace(/_/g, " ")).replace(/\bt (\d)/, "$1");
export const niceCol = (name: string) => humanize(name.replace(/^_+/, "")).replace(/^Rid$/, "Row number");

export function strength(score: number): { label: string; tone: "strong" | "ok" | "weak" } {
  return score >= 0.9 ? { label: "Very likely", tone: "strong" } : score >= 0.8 ? { label: "Likely", tone: "ok" } : { label: "Possible", tone: "weak" };
}

/** Why we think two columns are connected, in sentences anyone can check. */
export function reasons(l: LinkInfo): string[] {
  if (l.origin === "structural") return [l.reason === "nested list" ? "These rows sit inside each other in the same file." : "These lines of text mention the same identifiers."];
  const out: string[] = [];
  if (l.name >= 0.6) out.push(`The column names look alike (${l.child_col} and ${l.parent_col}).`);
  if (l.containment >= 0.9) out.push(`Almost every value in ${niceTable(l.child_table)} also appears in ${niceTable(l.parent_table)}.`);
  else if (l.containment >= 0.5) out.push(`Many values in ${niceTable(l.child_table)} also appear in ${niceTable(l.parent_table)}.`);
  if (l.card >= 1) out.push(`${niceTable(l.parent_table)} lists each one once, while ${niceTable(l.child_table)} repeats them. That is the usual "belongs to" pattern.`);
  if (!out.length) out.push("The values overlap, but the names do not give much away, so please check it.");
  return out;
}

export const matchText = (l: LinkInfo) => (l.check ? `${((1 - l.check.orphan_rate) * 100).toFixed(l.check.orphan_rate > 0 && l.check.orphan_rate < 0.001 ? 2 : 1)}% matched` : "");

const TYPES: Record<string, string> = { int: "Number", float: "Number", string: "Text", date: "Date", bool: "Yes / no" };
export const typeWord = (c: ColumnInfo) => (c.role === "id" ? "Identifier" : TYPES[c.dtype] ?? c.dtype);
