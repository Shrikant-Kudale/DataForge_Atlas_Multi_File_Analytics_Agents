/** Latency of the browser engine on growing single-table CSVs and on the multi-file sample. Writes eval/results/browser_latency.json. Run: npm run bench */
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { cpus } from "node:os";
import { join } from "node:path";
import { runAnalysis } from "./pipeline";

const enc = (s: string) => new TextEncoder().encode(s);
const csv = (n: number) => "id,customer,amount,city,date\n" + Array.from({ length: n }, (_, i) => `${i},C${i % 900},${((i * 37) % 500) + 0.5},City${i % 30},2025-0${1 + (i % 9)}-1${i % 10}`).join("\n");
const pct = (v: number[], q: number) => { const s = [...v].sort((a, b) => a - b), k = (s.length - 1) * q, lo = Math.floor(k), hi = Math.min(lo + 1, s.length - 1); return s[lo] + (s[hi] - s[lo]) * (k - lo); };

async function main() {
  const sampleDir = join(__dirname, "..", "public", "samples");
  const sample = readdirSync(sampleDir).filter((n) => n !== "manifest.json").map((name) => ({ name, data: new Uint8Array(readFileSync(join(sampleDir, name))) }));
  const cases: { label: string; files: { name: string; data: Uint8Array }[]; repeats: number }[] = [
    { label: "sample (5 files, mixed formats)", files: sample, repeats: 7 },
    ...[10_000, 50_000, 150_000, 300_000].map((n) => ({ label: `${n.toLocaleString("en-US")}-row CSV`, files: [{ name: "sales.csv", data: enc(csv(n)) }], repeats: n >= 150_000 ? 3 : 5 })),
  ];
  const out: Record<string, unknown>[] = [];
  for (const c of cases) {
    await runAnalysis({ files: c.files, goal: "", persona: "executive", decisions: {}, maxRows: 300_000 });  // warm-up, excluded
    const runs = [];
    for (let i = 0; i < c.repeats; i++) runs.push(await runAnalysis({ files: c.files, goal: "", persona: "executive", decisions: {}, maxRows: 300_000 }));
    const stages: Record<string, { p50_ms: number; p95_ms: number }> = {};
    for (const k of Object.keys(runs[0].timings_ms)) { const v = runs.map((r) => r.timings_ms[k]); stages[k] = { p50_ms: pct(v, 0.5), p95_ms: pct(v, 0.95) }; }
    out.push({ label: c.label, rows_total: runs[0].rows_total, repeats: c.repeats, stages });
  }
  const res = { hardware: { node: process.version, cpu: cpus()[0]?.model ?? "unknown", cpu_count: cpus().length }, note: "Browser engine run under Node on one thread, no AI helper. A real browser Web Worker is typically similar.", sizes: out };
  writeFileSync(join(__dirname, "..", "..", "eval", "results", "browser_latency.json"), JSON.stringify(res, null, 1));
  for (const s of out) console.log((s.label as string).padEnd(36), String(Math.round((s.stages as Record<string, { p50_ms: number }>).total.p50_ms)).padStart(6), "ms p50");
}
main().catch((e) => { console.error(e); process.exit(1); });
