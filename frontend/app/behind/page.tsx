"use client";
import Link from "next/link";
import { useAtlas } from "@/lib/store";

const WHO: Record<string, [string, string, string]> = {
  supervisor: ["🧭", "The coordinator", "Decides which helper goes next."],
  ingest: ["📖", "The reader", "Opens each file and works out what every column holds."],
  relationships: ["🔗", "The matchmaker", "Looks for columns that share values and checks that joining them is safe."],
  requirements: ["🎯", "The planner", "Chooses which numbers matter for you."],
  kpi: ["🧮", "The calculator", "Combines the files and does the sums."],
  insight: ["✍️", "The writer", "Writes the summary and checks every number in it."],
};

export default function Behind() {
  const { result: r } = useAtlas();
  if (!r) return <div className="card mx-auto max-w-xl p-10 text-center"><p className="text-5xl" aria-hidden>🎬</p><h1 className="h1 mt-2">Nothing has run yet</h1><Link href="/" className="btn mt-5">Go to the start</Link></div>;
  const steps = r.trace.filter((e) => e.agent !== "supervisor");
  const total = Math.max(...r.trace.map((e) => e.started_ms + e.duration_ms), 1);
  const req = steps.find((e) => e.agent === "requirements")?.details as Record<string, unknown> | undefined;
  return (
    <div className="space-y-8">
      <header><h1 className="h1">Behind the scenes</h1><p className="muted mt-1 max-w-3xl">A team of helpers built your dashboard, coordinated by a LangGraph workflow that runs in your browser. Here is who did what, and how long it took ({(total / 1000).toFixed(1)} seconds in all).</p></header>
      <section className="card p-6"><ol className="space-y-4">
        {steps.map((e, i) => { const [icon, name, what] = WHO[e.agent] ?? ["•", e.agent, ""]; return (
          <li key={e.agent} className="grid items-center gap-3 md:grid-cols-[230px_1fr_90px]" style={{ animation: `rise .4s ${i * 70}ms both` }}>
            <div className="flex items-center gap-3"><span className="grid h-11 w-11 place-items-center rounded-2xl bg-teal-soft text-2xl">{icon}</span><div><p className="font-extrabold">{name}</p><p className="text-sm text-mute">{what}</p></div></div>
            <div><div className="h-4 rounded-full bg-line"><div className={`h-full rounded-full ${e.status === "error" ? "bg-coral" : "bg-teal"}`} style={{ marginLeft: `${(e.started_ms / total) * 100}%`, width: `${Math.max((e.duration_ms / total) * 100, 1.5)}%` }} /></div><p className="mt-1 text-sm text-navy/80">{e.summary}</p></div>
            <p className="text-right font-bold">{e.duration_ms < 1000 ? `${Math.round(e.duration_ms)} ms` : `${(e.duration_ms / 1000).toFixed(1)} s`}</p>
          </li>); })}
      </ol></section>
      <section className="grid gap-4 md:grid-cols-3">
        <div className="card p-5"><p className="text-sm font-bold text-mute">Key numbers chosen by</p><p className="h2 mt-1">{r.requirements_source === "llm" ? "The AI helper" : "Built-in rules"}</p><p className="mt-1 text-sm text-mute">{req && "fallback" in req ? "The AI helper did not answer, so the rules chose. Nothing is lost." : r.requirements_rationale}</p></div>
        <div className="card p-5"><p className="text-sm font-bold text-mute">Summary written by</p><p className="h2 mt-1">{r.narrative.source === "llm" ? `The AI helper (${r.narrative.provider})` : "Built-in writing"}</p><p className="mt-1 text-sm text-mute">An AI-written summary is only used when every number in it matches your data.</p></div>
        <div className="card p-5"><p className="text-sm font-bold text-mute">Numbers checked</p><p className="h2 mt-1">{(r.narrative.grounded_fraction * 100).toFixed(0)}%</p><p className="mt-1 text-sm text-mute">{r.narrative.ungrounded.length ? `Could not verify: ${r.narrative.ungrounded.join(", ")}` : "Every number in the summary appears in your calculated results."}</p></div>
      </section>
      {r.unified && <section className="card p-6"><h2 className="h2">The combined table</h2>
        <p className="mt-2 text-navy/80">Your files were joined into one table of <b>{r.unified.rows.toLocaleString("en-US")}</b> rows and <b>{r.unified.columns}</b> columns, starting from <b>{r.unified.root}</b>{r.unified.steps.length ? ` and following ${r.unified.steps.length} connection${r.unified.steps.length > 1 ? "s" : ""}` : ""}. It has exactly as many rows as the main table, which is how we know no join repeated or lost anything.</p></section>}
    </div>
  );
}
