"use client";
import { Sandbox } from "@/components/Sandbox";
import { useAtlas } from "@/lib/store";

const LADDER: [string, string][] = [["2_random_candidate", "Guessing among likely pairs"], ["3_name_only", "Matching column names only"], ["4_value_overlap_only", "Matching values only"], ["5_learned_logistic", "A small trained model"], ["6_atlas_accept_band", "DataForge, automatic connections"], ["7_atlas_accept_plus_review", "DataForge, including “needs your OK”"]];

export default function Proof() {
  const { evalData: e } = useAtlas();
  const pc = (x: number) => `${Math.round(x * 100)}%`;
  const a = e?.baselines["6_atlas_accept_band"];
  return (
    <div className="space-y-8">
      <header><h1 className="h1">How we checked it</h1><p className="muted mt-1 max-w-3xl">You should not have to take our word for it. Here is what we measured, including the weak spots. All of these tests use made-up shops and customers, because that is the only place we know the right answers in advance.</p></header>
      {e && a && (
        <section className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
          <div className="card p-6">
            <h2 className="h2">Does it find the right connections?</h2>
            <p className="mt-2 text-lg">On {a.n_datasets} practice datasets it had never seen, it found <b className="text-teal">{pc(a.recall.mean)}</b> of the real connections on its own, and <b className="text-teal">{pc(a.precision.mean)}</b> of what it reported was correct. The rest were passed to you as “needs your OK”.</p>
            <ul className="mt-4 space-y-2.5">
              {LADDER.map(([k, label]) => { const m = e.baselines[k]; const dk = label.startsWith("DataForge"); return (
                <li key={k} className="grid grid-cols-[1fr_auto] items-center gap-3 sm:grid-cols-[230px_1fr_auto]"><span className={`text-[15px] ${dk ? "font-bold" : ""}`}>{label}</span>
                  <div className="hidden h-4 overflow-hidden rounded-full bg-line sm:block"><div className={`h-full rounded-full transition-all duration-700 ${dk ? "bg-teal" : "bg-mute/60"}`} style={{ width: `${m.f1.mean * 100}%` }} /></div>
                  <span className="text-sm font-bold">{pc(m.f1.mean)}</span></li>); })}
            </ul>
            <p className="mt-3 text-sm text-mute">Score = how many connections were both found and correct (higher is better). A small trained model scored a little higher than our automatic rules; the gap is smaller than the natural variation between datasets, and our rules are easier to explain, so we kept them.</p>
          </div>
          <div className="card p-6">
            <h2 className="h2">Does the summary stay honest?</h2>
            <p className="mt-2">We took {e.grounding.narratives} written summaries and changed one number at a time, {e.grounding.single_number_corruptions} times in all. The number check caught <b className="text-teal">{e.grounding.caught}</b> of them, and wrongly flagged <b>{e.grounding.false_positive_narratives}</b> untouched summaries.</p>
            <p className="mt-2 text-sm text-mute">This tests the checker on our automatic summaries. The AI helper’s writing has not been measured, which is why every AI sentence goes through the same check before you see it.</p>
          </div>
        </section>
      )}
      <Sandbox />
      <section className="card p-6">
        <h2 className="h2">Two engines, same answers</h2>
        <p className="mt-2 text-navy/80">The app you are using runs a TypeScript engine in your browser. The accuracy tests above ran on a Python version of the same engine. We run both on the same files and compare tables, connections, scores, every key number and the written summary. They match exactly on all six test datasets (<code>scripts/parity_check.py</code>).</p>
      </section>
      <section className="card p-6"><h2 className="h2">What we have not proven</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-navy/80"><li>Results on your own real data. Please look at the “How files connect” page and confirm the connections.</li><li>How well the AI helper writes. We only check that its numbers are right.</li><li>Files over about 300,000 rows per table: extra rows are left out, and the dashboard tells you so.</li><li>Excel files (.xlsx): export them as CSV first.</li></ul></section>
    </div>
  );
}
