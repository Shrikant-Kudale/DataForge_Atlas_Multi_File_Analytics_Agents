"use client";
import Link from "next/link";
import { useState } from "react";
import { Messages } from "@/components/Messages";
import { WidgetView } from "@/components/Cards";
import { buildDashboardHtml, download, visibleWidgets } from "@/lib/export";
import { useAtlas } from "@/lib/store";

export default function Dashboard() {
  const { result: r, custom, toggle, rename, setKind, move, notice } = useAtlas();
  const [edit, setEdit] = useState(false);
  const [menu, setMenu] = useState(false);
  if (!r) return (
    <div className="card mx-auto max-w-xl p-10 text-center"><p className="text-5xl" aria-hidden>📊</p><h1 className="h1 mt-2">No dashboard yet</h1><p className="muted mt-2">Add your files, or try the example, and it will appear here.</p><Link href="/" className="btn mt-5">Go to the start</Link></div>
  );
  const shown = visibleWidgets(r, custom), ids = shown.map((w) => w.id);
  const hidden = r.widgets.filter((w) => !shown.includes(w) && !w.note);
  const review = r.links.filter((l) => l.status === "review" && l.origin === "scored").length;
  const slug = `dataforge-${r.run_id}`;
  const kpis = shown.filter((w) => w.kind === "kpi"), charts = shown.filter((w) => w.kind !== "kpi");
  const spec = { run_id: r.run_id, for: r.persona, goal: r.goal, widgets: shown.map((w) => ({ id: w.id, title: custom.titles[w.id] ?? w.title, kind: custom.kinds[w.id] ?? w.kind, based_on: w.sources })) };
  const controls = (w: (typeof shown)[number]) => edit && (
    <div className="no-print mt-2 flex flex-wrap items-center gap-2 rounded-2xl bg-line/60 p-2 text-sm">
      <input aria-label={`Rename ${w.title}`} className="min-w-0 flex-1 rounded-full border-2 border-line bg-paper px-3 py-1" placeholder="Rename this" value={custom.titles[w.id] ?? ""} onChange={(e) => rename(w.id, e.target.value)} />
      {w.kind !== "kpi" && <select aria-label="Chart style" className="rounded-full border-2 border-line bg-paper px-2 py-1" value={custom.kinds[w.id] ?? (w.kind === "line" ? "line" : "bar")} onChange={(e) => setKind(w.id, e.target.value as "bar" | "line" | "table")}><option value="bar">Bars</option><option value="line">Line</option><option value="table">List</option></select>}
      <button className="btn-soft !px-3 !py-1" onClick={() => move(w.id, -1, ids)} aria-label="Move earlier">←</button><button className="btn-soft !px-3 !py-1" onClick={() => move(w.id, 1, ids)} aria-label="Move later">→</button>
      <button className="btn-soft !px-3 !py-1 hover:!border-coral" onClick={() => toggle(w.id, false)}>Hide</button>
    </div>
  );
  return (
    <div className="space-y-8">
      <Messages />
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="h1">{r.goal ? r.goal.slice(0, 80) : "Your dashboard"}</h1>
          <p className="muted mt-1">{r.rows_total.toLocaleString("en-US")} rows · {r.tables.length} tables · {r.links.filter((l) => l.status === "accepted" && l.origin === "scored").length} connections found</p>
        </div>
        <div className="no-print flex flex-wrap items-center gap-2">
          <button className={edit ? "btn" : "btn-soft"} onClick={() => setEdit((e) => !e)}>{edit ? "✓ Done" : "✏️ Customise"}</button>
          <div className="relative">
            <button className="btn-sun" onClick={() => setMenu((m) => !m)} aria-expanded={menu}>⬇ Download ▾</button>
            {menu && (
              <div className="absolute right-0 z-20 mt-2 w-72 animate-pop rounded-2xl border-2 border-line bg-paper p-2 shadow-pop" role="menu" onMouseLeave={() => setMenu(false)}>
                {[["📊 Dashboard page", "One file you can open or email", () => download(`${slug}.html`, buildDashboardHtml(r, custom), "text/html")],
                  ["📝 Written report", "Plain text with all the figures", () => download(`${slug}-report.md`, r.report_markdown, "text/markdown")],
                  ["🖨️ PDF (print)", "Opens your print window: choose Save as PDF", () => window.print()],
                  ["🧾 Settings file", "For developers (JSON)", () => download(`${slug}-spec.json`, JSON.stringify(spec, null, 2), "application/json")]].map(([t, h, f]) => (
                  <button key={t as string} role="menuitem" className="block w-full rounded-xl px-3 py-2 text-left hover:bg-cream" onClick={() => { (f as () => void)(); setMenu(false); }}><span className="block font-bold text-navy">{t as string}</span><span className="block text-sm text-mute">{h as string}</span></button>
                ))}
              </div>
            )}
          </div>
        </div>
      </header>

      {review > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-sun bg-sun-soft px-5 py-4">
          <p className="font-semibold text-sun-ink">⚠️ {review} connection{review > 1 ? "s" : ""} between your files need{review === 1 ? "s" : ""} a quick OK, so some numbers may be incomplete.</p>
          <Link href="/connections/" className="btn-soft">Check connections</Link>
        </div>
      )}

      <section className="rounded-card bg-navy p-6 text-white shadow-pop md:p-8">
        <div className="flex flex-wrap items-center gap-2"><h2 className="text-xl font-extrabold">In plain words</h2>
          <span className="chip bg-white/15 text-white">{r.narrative.source === "llm" ? `✨ Written by the AI helper${r.narrative.provider ? ` (${r.narrative.provider})` : ""}` : "✍️ Written automatically"}</span>
          <span className="chip bg-leaf/90 text-white" title="Every number in this summary was matched against your data">✓ Numbers checked: {(r.narrative.grounded_fraction * 100).toFixed(0)}%</span></div>
        <p className="mt-3 text-lg leading-relaxed text-white/95 md:text-xl">{r.narrative.text}</p>
      </section>

      {kpis.length > 0 && <section aria-label="Key numbers"><h2 className="h2 mb-3">Your key numbers</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{kpis.map((w, i) => <div key={w.id} className="animate-rise" style={{ animationDelay: `${i * 50}ms` }}><WidgetView w={w} title={custom.titles[w.id]} index={i} />{controls(w)}</div>)}</div></section>}
      {charts.length > 0 && <section aria-label="Charts"><h2 className="h2 mb-3">What is behind them</h2>
        <div className="grid gap-4 md:grid-cols-2">{charts.map((w, i) => <div key={w.id} className={`animate-rise ${w.kind === "line" ? "md:col-span-2" : ""}`} style={{ animationDelay: `${(i + kpis.length) * 50}ms` }}><WidgetView w={w} title={custom.titles[w.id]} kind={custom.kinds[w.id]} index={i + kpis.length} />{controls(w)}</div>)}</div></section>}
      {shown.length === 0 && <p className="card p-8 text-center muted">Everything is hidden. Use “Add back” below.</p>}
      {edit && hidden.length > 0 && <section className="card no-print p-5"><h2 className="h2">Add back</h2><div className="mt-3 flex flex-wrap gap-2">{hidden.map((w) => <button key={w.id} className="btn-soft" onClick={() => toggle(w.id, true)}>＋ {w.title}</button>)}</div></section>}
      {r.warnings.length > 0 && (
        <section className="card p-5"><h2 className="h2">Good to know</h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-navy/80">{r.warnings.slice(0, 8).map((w, i) => <li key={i}>{w}</li>)}</ul></section>
      )}
    </div>
  );
}
