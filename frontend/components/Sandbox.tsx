"use client";
import { useState } from "react";
import { analyze } from "@/engine/runner";
import { loadSampleFiles } from "@/lib/api";
import type { AnalysisResult } from "@/lib/types";
import { niceTable, strength } from "@/lib/words";

interface Faults { rename: boolean; orphans: boolean; messy: boolean; nan: boolean }
const OPTIONS: { key: keyof Faults; icon: string; title: string; note: string }[] = [
  { key: "rename", icon: "🏷️", title: "Rename the key columns", note: "customer_id becomes CustRef, order_id becomes orderRef" },
  { key: "messy", icon: "🧹", title: "Make the codes messy", note: "extra zeros, spaces and capital letters" },
  { key: "orphans", icon: "👻", title: "Remove 15% of the customers", note: "orders that point at customers who are not there" },
  { key: "nan", icon: "🕳️", title: "Break some prices", note: "about 5% of prices become the word NaN" },
];

function rng(a: number) { return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

async function faulted(f: Faults) {
  const base = await loadSampleFiles();
  const text: Record<string, string> = {};
  for (const x of base.files) text[x.name] = await x.blob.text();
  const rand = rng(7);
  const doc = JSON.parse(text["orders.json"]) as { orders: Record<string, any>[] };
  const cut = new Set<number>();
  for (const o of doc.orders) {
    if (f.orphans && rand() < 0.15) o.customer_id = 900000 + Math.floor(rand() * 9999);
    if (f.messy) o.customer_id = ` ${String(o.customer_id).padStart(6, "0")} `;
    if (f.nan) for (const it of o.items ?? []) if (rand() < 0.05) it.unit_price = "NaN";
    if (f.rename) { o.CustRef = o.customer_id; delete o.customer_id; }
  }
  void cut;
  let ship = text["shipments.csv"].split("\n");
  if (f.messy) ship = ship.map((ln, i) => { const c = ln.split(","); if (i > 0 && c.length > 1 && rand() < 0.4) c[1] = ` ${c[1].toLowerCase()} `; return c.join(","); });
  if (f.rename) ship[0] = ship[0].replace("order_id", "orderRef");
  const out: Record<string, string> = { ...text, "orders.json": JSON.stringify(doc), "shipments.csv": ship.join("\n") };
  return Object.entries(out).map(([name, body]) => ({ name, data: new TextEncoder().encode(body) }));
}

const say = (l: AnalysisResult["links"][number] | undefined) => (!l ? "not found" : l.status === "accepted" ? `✓ connected (${strength(l.score).label.toLowerCase()})` : l.status === "review" ? "⚠ asks for your OK" : "ignored");
const key = (l: AnalysisResult["links"][number]) => `${l.child_table}|${l.parent_table}`;

export function Sandbox() {
  const [f, setF] = useState<Faults>({ rename: true, messy: true, orphans: false, nan: false });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [res, setRes] = useState<{ clean: AnalysisResult; bad: AnalysisResult } | null>(null);
  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const sample = await loadSampleFiles();
      const clean = await Promise.all(sample.files.map(async (x) => ({ name: x.name, data: new Uint8Array(await x.blob.arrayBuffer()) })));
      const o = { useAi: false, apiBase: "", onProgress: () => {} };
      const [a, b] = await Promise.all([analyze({ files: clean, goal: "", persona: "executive", decisions: {} }, o), analyze({ files: await faulted(f), goal: "", persona: "executive", decisions: {} }, o)]);
      setRes({ clean: a, bad: b });
    } catch (e) { setErr(e instanceof Error ? e.message : "The test could not run."); } finally { setBusy(false); }
  };
  const rev = (r: AnalysisResult) => r.widgets.find((w) => w.id === "revenue_total")?.value;
  return (
    <div className="card p-6">
      <h3 className="h2">🧪 Break the data on purpose</h3>
      <p className="muted mt-1 max-w-2xl">Real files are messy. Pick some damage, and we will run the example files twice, once clean and once damaged, and show you what changes.</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {OPTIONS.map((o) => (
          <label key={o.key} className={`flex cursor-pointer items-start gap-3 rounded-2xl border-2 p-3 transition ${f[o.key] ? "border-teal bg-teal-soft" : "border-line hover:border-teal/50"}`}>
            <input type="checkbox" className="mt-1.5 h-4 w-4 accent-[#0FA3A3]" checked={f[o.key]} onChange={(e) => setF({ ...f, [o.key]: e.target.checked })} />
            <span><span className="font-bold">{o.icon} {o.title}</span><span className="block text-sm text-mute">{o.note}</span></span>
          </label>
        ))}
      </div>
      <button className="btn mt-4" disabled={busy} onClick={() => void run()}>{busy ? "Running both versions…" : "Run the test"}</button>
      {err && <p role="alert" className="mt-3 font-semibold text-coral-ink">{err}</p>}
      {res && (
        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[520px] text-[15px]"><thead><tr className="text-left text-sm text-mute"><th className="py-2">Connection</th><th>Clean files</th><th>Damaged files</th></tr></thead>
            <tbody>{res.clean.links.filter((l) => l.origin === "scored").map((l) => {
              const b = res.bad.links.find((x) => x.origin === "scored" && key(x) === key(l));
              return <tr key={l.id} className="border-t border-line"><td className="py-2 font-bold">{niceTable(l.child_table)} → {niceTable(l.parent_table)}</td><td>{say(l)}</td><td className={b && b.status !== l.status ? "font-bold text-coral-ink" : ""}>{say(b)}{b?.check && b.check.orphan_rate > 0.005 ? ` · ${(b.check.orphan_rate * 100).toFixed(0)}% unmatched` : ""}</td></tr>;
            })}</tbody></table>
          <p className="mt-3">Revenue: <b>{rev(res.clean)?.toLocaleString("en-US", { maximumFractionDigits: 0 })}</b> clean, <b>{rev(res.bad)?.toLocaleString("en-US", { maximumFractionDigits: 0 })}</b> damaged.</p>
          {res.bad.warnings.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm text-mute">{res.bad.warnings.slice(0, 5).map((w, i) => <li key={i}>{w}</li>)}</ul>}
        </div>
      )}
    </div>
  );
}
