/** Parse CSV, TSV, JSON, NDJSON, XML and plain text into flat tables (port of core/ingest.py). */
import { XMLParser } from "fast-xml-parser";
import { redactText } from "./text";
import { ParseError, type Cell, type Parsed, type Row, type StructuralLink, type Table } from "./types";

const MAX_DEPTH = 3;
const DTD = /<!\s*(DOCTYPE|ENTITY)/i;
const ENTITY = /\b([A-Z]{2,6})-(\d{2,8})\b/g;
const POS = new Set("good great excellent love loved happy fast helpful perfect amazing thanks resolved".split(" "));
const NEG = new Set("bad slow broken late refund angry terrible damaged missing wrong cancel cancelled complaint poor".split(" "));

export function tableName(filename: string): string {
  const stem = filename.split("/").pop()!.replace(/\.[^.]*$/, "").toLowerCase();
  const name = stem.replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  if (!name) return "table";
  return /^\d/.test(name) ? `t_${name}` : name;
}

export function decodeBytes(data: Uint8Array): { text: string; warnings: string[] } {
  try { return { text: new TextDecoder("utf-8", { fatal: true }).decode(data).replace(/^\uFEFF/, ""), warnings: [] }; }
  catch { return { text: new TextDecoder("latin1").decode(data), warnings: ["file was not UTF-8; read as Latin-1"] }; }
}

function cleanHeaders(header: string[]): string[] {
  const seen = new Map<string, number>();
  return header.map((h, i) => {
    const base = (h || "").trim() || `col_${i + 1}`;
    const n = (seen.get(base) ?? 0) + 1;
    seen.set(base, n);
    return n === 1 ? base : `${base}_${n}`;
  });
}

/** Minimal RFC 4180 reader: quoted fields, doubled quotes, newlines inside quotes, CRLF. Stops after maxRecords records. */
function readCsv(text: string, delim: string, maxRecords: number): { records: string[][]; rest: number } {
  const records: string[][] = [];
  let row: string[] = [], field = "", inQ = false, i = 0;
  const n = text.length;
  while (i < n) {
    const c = text[i];
    if (inQ) {
      if (c === '"') { if (text[i + 1] === '"') { field += '"'; i += 2; continue; } inQ = false; i++; continue; }
      field += c; i++; continue;
    }
    if (c === '"' && field === "") { inQ = true; i++; continue; }
    if (c === delim) { row.push(field); field = ""; i++; continue; }
    if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field); field = ""; records.push(row); row = []; i++;
      if (records.length >= maxRecords) {  // count what is left without parsing it
        let rest = 0;
        for (let j = i; j < n; j++) if (text.charCodeAt(j) === 10 && j > i && text.charCodeAt(j - 1) !== 10) rest++;
        if (n > i && text.charCodeAt(n - 1) !== 10 && text.charCodeAt(n - 1) !== 13) rest++;  // a last line with no trailing newline
        return { records, rest };
      }
      continue;
    }
    field += c; i++;
  }
  if (field !== "" || row.length) { row.push(field); records.push(row); }
  return { records, rest: 0 };
}

export function parseCsv(name: string, text: string, source = "", maxRows = Infinity): Parsed {
  text = text.replace(/^\uFEFF/, "");
  if (!text.trim()) throw new ParseError("file is empty");
  const first = text.split(/\r?\n/, 1)[0];
  const counts: Record<string, number> = {};
  for (const d of [",", ";", "\t", "|"]) counts[d] = first.split(d).length - 1;
  const best = Object.keys(counts).reduce((a, b) => (counts[b] > counts[a] ? b : a), ",");
  const delim = counts[best] > 0 ? best : ",";
  const { records, rest } = readCsv(text, delim, Number.isFinite(maxRows) ? maxRows + 1 : Infinity);
  if (!records.length) throw new ParseError("file is empty");
  const columns = cleanHeaders(records[0]);
  const rows: Row[] = [];
  let ragged = 0;
  for (let r = 1; r < records.length; r++) {
    const rec = records[r];
    if (!rec.length || rec.every((c) => !c.trim())) continue;
    if (rec.length !== columns.length) ragged++;
    const row: Row = {};
    for (let c = 0; c < columns.length; c++) { const v = (rec[c] ?? "").trim(); row[columns[c]] = v === "" ? null : v; }
    rows.push(row);
  }
  const warnings = ragged ? [`${ragged} row(s) had a different number of fields and were padded or cut`] : [];
  const table: Table = { name, columns, rows, source, kind: "tabular" };
  if (rest > 0) table.totalRows = rows.length + rest;
  return { tables: [table], links: [], warnings };
}

type Json = unknown;
const isObj = (v: Json): v is Record<string, Json> => typeof v === "object" && v !== null && !Array.isArray(v);

function flattenRecord(rec: Record<string, Json>, prefix = ""): { flat: Record<string, Cell>; children: Map<string, Record<string, Json>[]> } {
  const flat: Record<string, Cell> = {};
  const children = new Map<string, Record<string, Json>[]>();
  for (const [k, v] of Object.entries(rec)) {
    const key = `${prefix}${k}`;
    if (isObj(v)) {
      const sub = flattenRecord(v, key + "_");
      Object.assign(flat, sub.flat);
      for (const [ck, cv] of sub.children) children.set(ck, cv);
    } else if (Array.isArray(v)) {
      if (v.length && v.every(isObj)) children.set(key, v as Record<string, Json>[]);
      else flat[key] = v.length ? v.map(String).join("|") : null;
    } else flat[key] = v as Cell;
  }
  return { flat, children };
}

export function recordsToTables(name: string, records: Record<string, Json>[], source: string, depth = 0): Parsed {
  const out: Parsed = { tables: [], links: [], warnings: [] };
  const flatRows: Record<string, Cell>[] = [];
  const childRows = new Map<string, Record<string, Json>[]>();
  records.forEach((rec, idx) => {
    const { flat, children } = flattenRecord(rec);
    flatRows.push(flat);
    for (const [ck, items] of children) {
      const arr = childRows.get(ck) ?? [];
      for (const it of items) arr.push({ ...it, _parent_rid: idx + 1 });
      childRows.set(ck, arr);
    }
  });
  const cols: string[] = [];
  const seen = new Set<string>();
  for (const r of flatRows) for (const c of Object.keys(r)) if (!seen.has(c)) { seen.add(c); cols.push(c); }
  const rows: Row[] = flatRows.map((r, i) => { const o: Row = { _rid: i + 1 }; for (const c of cols) o[c] = r[c] ?? null; return o; });
  out.tables.push({ name, columns: ["_rid", ...cols], rows, source, kind: depth ? "nested" : "tabular" });
  for (const [ck, items] of childRows) {
    if (depth + 1 >= MAX_DEPTH) { out.warnings.push(`nested list '${ck}' in ${name} skipped (depth limit ${MAX_DEPTH})`); continue; }
    const childName = `${name}_${tableName(ck)}`;
    const sub = recordsToTables(childName, items, source, depth + 1);
    out.tables.push(...sub.tables); out.links.push(...sub.links); out.warnings.push(...sub.warnings);
    out.links.push({ childTable: childName, childCol: "_parent_rid", parentTable: name, parentCol: "_rid", reason: "nested list" });
  }
  return out;
}

function findRecords(data: Json): { records: Record<string, Json>[]; warnings: string[] } {
  if (Array.isArray(data)) {
    if (data.length && data.every(isObj)) return { records: data as Record<string, Json>[], warnings: [] };
    if (data.length && data.every((x) => !isObj(x) && !Array.isArray(x))) return { records: data.map((x) => ({ value: x as Json })), warnings: [] };
    throw new ParseError("JSON array must contain objects");
  }
  if (isObj(data)) {
    const lists = Object.entries(data).filter(([, v]) => Array.isArray(v) && v.length && v.every(isObj));
    if (lists.length) {
      lists.sort((a, b) => (b[1] as Json[]).length - (a[1] as Json[]).length);
      return { records: lists[0][1] as Record<string, Json>[], warnings: Object.keys(data).length > 1 ? [`JSON key(s) other than '${lists[0][0]}' were ignored`] : [] };
    }
    return { records: [data], warnings: [] };
  }
  throw new ParseError("JSON must be an object or an array of objects");
}

export function parseJson(name: string, text: string, source = ""): Parsed {
  text = text.replace(/^\uFEFF/, "").trim();
  if (!text) throw new ParseError("file is empty");
  let data: Json;
  const lenient = (t: string) => t.replace(/(?<=[:\[,]\s*)(NaN|-?Infinity)(?=\s*[,}\]])/g, "null");
  try { data = JSON.parse(text); }
  catch (first) {
    try { data = text.split(/\r?\n/).filter((l) => l.trim()).map((l) => JSON.parse(l)); }
    catch {
      try { data = JSON.parse(lenient(text)); }
      catch { throw new ParseError(`invalid JSON: ${(first as Error).message.slice(0, 120)}`); }
    }
  }
  const { records, warnings } = findRecords(data);
  const parsed = recordsToTables(name, records, source);
  parsed.warnings = [...warnings, ...parsed.warnings];
  return parsed;
}

// ---- XML ----------------------------------------------------------------------------------------------------------
const xml = new XMLParser({ ignoreAttributes: false, attributeNamePrefix: "@_", textNodeName: "#text", parseTagValue: false, parseAttributeValue: false,
  trimValues: true, processEntities: false, removeNSPrefix: true, ignoreDeclaration: true, ignorePiTags: true });
const childKeys = (n: Record<string, Json>) => Object.keys(n).filter((k) => !k.startsWith("@_") && k !== "#text");
const asItems = (v: Json): Json[] => (Array.isArray(v) ? v : [v]);
const textOf = (v: Json): string => (isObj(v) ? String(v["#text"] ?? "") : String(v ?? ""));
const isLeaf = (v: Json): boolean => !isObj(v) || (childKeys(v).length === 0 && !Object.keys(v).some((k) => k.startsWith("@_")));

function elementToRecord(node: Json): Record<string, Json> {
  if (!isObj(node)) return node === "" || node == null ? {} : { text: String(node) };
  const rec: Record<string, Json> = {};
  for (const k of Object.keys(node)) if (k.startsWith("@_")) rec[k.slice(2)] = String(node[k]);
  const keys = childKeys(node);
  for (const tag of keys) {
    const items = asItems(node[tag]);
    if (items.every(isLeaf)) {
      const vals = items.map((i) => textOf(i).trim() || null);
      rec[tag] = vals.length === 1 ? vals[0] : vals.filter(Boolean).join("|");
    } else if (items.length === 1) rec[tag] = elementToRecord(items[0]);
    else rec[tag] = items.map(elementToRecord);
  }
  if (!keys.length && String(node["#text"] ?? "").trim()) rec.text = String(node["#text"]).trim();
  return rec;
}

function mostCommonTag(node: Record<string, Json>): { tag: string; items: Json[] } {
  let best = "", bestN = 0;
  for (const k of childKeys(node)) { const n = asItems(node[k]).length; if (n > bestN) { best = k; bestN = n; } }
  return { tag: best, items: best ? asItems(node[best]) : [] };
}

export function parseXml(name: string, text: string, source = ""): Parsed {
  if (DTD.test(text)) throw new ParseError("XML with DOCTYPE or ENTITY declarations is rejected");
  let doc: Record<string, Json>;
  try { doc = xml.parse(text.replace(/^\uFEFF/, "").trim()); } catch (e) { throw new ParseError(`invalid XML: ${(e as Error).message.slice(0, 120)}`); }
  const rootKey = Object.keys(doc)[0];
  const root = rootKey ? doc[rootKey] : null;
  if (!isObj(root) || !childKeys(root).length) throw new ParseError("XML has no child elements to read as records");
  let { items } = mostCommonTag(root);
  if (items.length === 1 && isObj(items[0]) && childKeys(items[0]).reduce((s, k) => s + asItems((items[0] as Record<string, Json>)[k]).length, 0) > 1) {
    items = mostCommonTag(items[0] as Record<string, Json>).items;  // wrapper element such as <catalog><items><item/>..
  }
  return recordsToTables(name, items.map(elementToRecord), source);
}

// ---- text ---------------------------------------------------------------------------------------------------------
export function parseText(name: string, text: string, source = ""): Parsed {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  if (!lines.length) throw new ParseError("file is empty");
  const rows: Row[] = [];
  const ents = new Map<string, Row[]>();
  lines.forEach((ln, i) => {
    const words = new Set(ln.toLowerCase().match(/[a-z']+/g) ?? []);
    let sent = 0;
    for (const w of words) { if (POS.has(w)) sent++; if (NEG.has(w)) sent--; }
    rows.push({ line_no: i + 1, text: redactText(ln).slice(0, 500), sentiment: sent });
    const found = new Set<string>();
    for (const m of ln.matchAll(ENTITY)) found.add(`${m[1]}-${m[2]}`);
    for (const e of [...found].sort()) {
      const prefix = e.split("-")[0].toLowerCase();
      const arr = ents.get(prefix) ?? [];
      arr.push({ line_no: i + 1, entity: e });
      ents.set(prefix, arr);
    }
  });
  const out: Parsed = { tables: [{ name, columns: ["line_no", "text", "sentiment"], rows, source, kind: "text" }], links: [], warnings: [] };
  for (const [prefix, items] of ents) {
    const t = `${name}_${prefix}`;
    out.tables.push({ name: t, columns: ["line_no", "entity"], rows: items, source, kind: "entities" });
    out.links.push({ childTable: t, childCol: "line_no", parentTable: name, parentCol: "line_no", reason: "entity mentioned on line" });
  }
  return out;
}

export async function gunzip(data: Uint8Array, maxBytes: number): Promise<Uint8Array> {
  const stream = new Blob([data as BlobPart]).stream().pipeThrough(new DecompressionStream("gzip"));
  const reader = stream.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.length;
    if (total > maxBytes) { await reader.cancel(); throw new ParseError(`a compressed file expands to more than ${Math.round(maxBytes / 1048576)} MB`); }
    chunks.push(value);
  }
  const out = new Uint8Array(total);
  let o = 0;
  for (const c of chunks) { out.set(c, o); o += c.length; }
  return out;
}

export async function parseFile(filename: string, data: Uint8Array, maxRows = Infinity): Promise<Parsed> {
  let fname = filename;
  if (/\.gz$/i.test(fname)) { data = await gunzip(data, 400 * 1048576); fname = fname.slice(0, -3); }
  const ext = fname.includes(".") ? fname.split(".").pop()!.toLowerCase() : "";
  const name = tableName(fname);
  const { text, warnings } = decodeBytes(data);
  let parsed: Parsed;
  if (ext === "csv" || ext === "tsv") parsed = parseCsv(name, text, fname, maxRows);
  else if (["json", "ndjson", "jsonl"].includes(ext)) parsed = parseJson(name, text, fname);
  else if (ext === "xml") parsed = parseXml(name, text, fname);
  else if (["txt", "log", "md"].includes(ext)) parsed = parseText(name, text, fname);
  else throw new ParseError(`unsupported file type '.${ext}' (use csv, tsv, json, ndjson, xml or txt)`);
  parsed.warnings = [...warnings, ...parsed.warnings];
  return parsed;
}

/** Keep at most maxRows per table and drop child rows whose parent was cut, so nested data stays consistent. */
export function truncateTables(tables: Table[], links: StructuralLink[], maxRows: number): string[] {
  const original = new Map(tables.map((t) => [t.name, t.totalRows ?? t.rows.length]));
  const by = new Map(tables.map((t) => [t.name, t]));
  for (let pass = 0; pass < 6; pass++) {
    let changed = false;
    for (const t of tables) if (t.rows.length > maxRows) { t.rows = t.rows.slice(0, maxRows); changed = true; }
    for (const l of links) {
      const child = by.get(l.childTable)!, parent = by.get(l.parentTable)!;
      if (parent.rows.length < (original.get(parent.name) ?? 0)) {
        const keep = new Set(parent.rows.map((r) => r[l.parentCol]));
        const kept = child.rows.filter((r) => keep.has(r[l.childCol]));
        if (kept.length !== child.rows.length) { child.rows = kept; changed = true; }
      }
    }
    if (!changed) break;
  }
  return tables.filter((t) => t.rows.length < (original.get(t.name) ?? 0)).map((t) =>
    `${t.name}: analysed ${t.rows.length.toLocaleString("en-US")} of ${(original.get(t.name) as number).toLocaleString("en-US")} rows (limit ${maxRows.toLocaleString("en-US")} per table); totals and averages cover only those rows`);
}
