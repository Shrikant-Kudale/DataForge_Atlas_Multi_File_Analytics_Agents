"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ConnectionMap, MapLegend } from "@/components/Graph";
import { Messages } from "@/components/Messages";
import { useAtlas } from "@/lib/store";
import type { LinkInfo } from "@/lib/types";
import { matchText, niceCol, niceTable, reasons, strength } from "@/lib/words";

const TONE = { strong: "bg-leaf-soft text-leaf-ink", ok: "bg-teal-soft text-teal-ink", weak: "bg-sun-soft text-sun-ink" };

function LinkCard({ l, selected, onPick }: { l: LinkInfo; selected: boolean; onPick: () => void }) {
  const { decisions, decide, result } = useAtlas();
  const v = result!.thresholds.validation;
  const d = decisions[l.id], st = strength(l.score), blocked = !!l.check && l.check.fanout_ratio > v.max_fanout;
  return (
    <article onClick={onPick} className={`card cursor-pointer p-5 transition ${selected ? "!border-teal shadow-pop" : "hover:-translate-y-0.5"}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-lg font-extrabold">{niceTable(l.child_table)} <span className="text-teal">→</span> {niceTable(l.parent_table)}</h3>
        <span className={`chip ${TONE[st.tone]}`}>{st.label}</span>
        {l.status === "accepted" && <span className="chip bg-leaf-soft text-leaf-ink">✓ Connected</span>}
        {l.status === "review" && <span className="chip bg-sun-soft text-sun-ink">Needs your OK</span>}
        {l.status === "rejected" && <span className="chip bg-line text-mute">Ignored</span>}
      </div>
      <p className="mt-1 text-navy/80">Each row in <b>{niceTable(l.child_table)}</b> ({niceCol(l.child_col)}) points to a row in <b>{niceTable(l.parent_table)}</b> ({niceCol(l.parent_col)}). {l.check && <span className="font-semibold text-teal-ink">{matchText(l)}.</span>}</p>
      {blocked && <p className="mt-2 rounded-xl bg-coral-soft px-3 py-2 text-sm font-semibold text-coral-ink">We will not join these: it would repeat rows and make your totals wrong.</p>}
      {l.check && l.check.orphan_rate > v.max_orphan && !blocked && <p className="mt-2 rounded-xl bg-sun-soft px-3 py-2 text-sm text-sun-ink">About {(l.check.orphan_rate * 100).toFixed(0)}% of rows have no match in the other file, which is why we are asking.</p>}
      <details className="mt-2 text-sm text-mute"><summary className="cursor-pointer font-bold text-navy/70">Why we think so</summary>
        <ul className="mt-1.5 list-disc space-y-1 pl-5">{reasons(l).map((x) => <li key={x}>{x}</li>)}</ul></details>
      {l.origin === "scored" && (
        <div className="mt-3 flex flex-wrap gap-2" onClick={(e) => e.stopPropagation()}>
          {l.status !== "accepted" && !blocked && <button className={d === "confirm" ? "btn" : "btn-soft"} onClick={() => decide(l.id, d === "confirm" ? null : "confirm")}>{d === "confirm" ? "✓ You said yes" : "Yes, connect them"}</button>}
          {l.status !== "rejected" && <button className={d === "reject" ? "btn !bg-coral" : "btn-soft"} onClick={() => decide(l.id, d === "reject" ? null : "reject")}>{d === "reject" ? "✓ You said ignore it" : l.status === "accepted" ? "That is not right" : "No, ignore it"}</button>}
        </div>
      )}
    </article>
  );
}

export default function Connections() {
  const { result: r, decisions, rerun, busy, canRerun } = useAtlas();
  const router = useRouter();
  const [sel, setSel] = useState<string | null>(null);
  if (!r) return <div className="card mx-auto max-w-xl p-10 text-center"><p className="text-5xl" aria-hidden>🔗</p><h1 className="h1 mt-2">Nothing to show yet</h1><p className="muted mt-2">Add your files first and we will show how they connect.</p><Link href="/" className="btn mt-5">Go to the start</Link></div>;
  const scored = r.links.filter((l) => l.origin === "scored" && (l.status !== "rejected" || decisions[l.id] || l.band !== "reject"));
  const need = scored.filter((l) => l.status === "review"), ok = scored.filter((l) => l.status === "accepted"), off = scored.filter((l) => l.status === "rejected");
  const inside = r.links.filter((l) => l.origin === "structural");
  const n = Object.keys(decisions).length;
  const Group = ({ title, hint, items }: { title: string; hint: string; items: LinkInfo[] }) => items.length ? (
    <section><h2 className="h2">{title}</h2><p className="muted mb-3">{hint}</p><div className="grid gap-4 md:grid-cols-2">{items.map((l) => <LinkCard key={l.id} l={l} selected={sel === l.id} onPick={() => setSel(l.id)} />)}</div></section>
  ) : null;
  return (
    <div className="space-y-8">
      <Messages />
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div><h1 className="h1">How your files connect</h1><p className="muted mt-1 max-w-2xl">Files from different systems usually share things like customer numbers or product codes. This is what we found. You are in charge: say yes or no to any connection.</p></div>
        <div className="flex flex-col items-end gap-1">
          <button className="btn" disabled={busy || n === 0 || !canRerun} onClick={async () => { if (await rerun()) router.push("/dashboard/"); }}>{busy ? "Updating…" : `Update my dashboard${n ? ` (${n} change${n > 1 ? "s" : ""})` : ""}`}</button>
          {!canRerun && n > 0 && <p className="text-sm text-mute">Add your files again on the Start page to apply changes.</p>}
        </div>
      </header>
      <div className="card p-4"><ConnectionMap result={r} selected={sel} onSelect={setSel} /><div className="mt-1 px-2"><MapLegend /></div></div>
      {r.unified && r.unified.unreached.length > 0 && <p className="rounded-2xl bg-sky-soft px-5 py-3 text-sky-ink">ℹ️ <b>{r.unified.unreached.map((t) => niceTable(t)).join(", ")}</b> {r.unified.unreached.length > 1 ? "have" : "has"} many rows for each row in the main table, so {r.unified.unreached.length > 1 ? "they are" : "it is"} kept separate. Joining them would repeat rows and inflate your totals.</p>}
      <Group title="Needs your OK" hint="We are not sure enough to connect these on our own." items={need} />
      <Group title="Connected automatically" hint="These looked right and passed our checks." items={ok} />
      <Group title="Ignored" hint="Possible matches we did not use. You can still connect them." items={off} />
      {inside.length > 0 && <details className="card p-5"><summary className="cursor-pointer font-extrabold">Connections inside your files ({inside.length})</summary>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-navy/80">{inside.map((l) => <li key={l.id}><b>{niceTable(l.child_table)}</b> belongs to <b>{niceTable(l.parent_table)}</b>. {reasons(l)[0]}</li>)}</ul></details>}
    </div>
  );
}
