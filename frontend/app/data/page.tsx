"use client";
import Link from "next/link";
import { Messages } from "@/components/Messages";
import { useAtlas } from "@/lib/store";
import { niceCol, niceTable, typeWord } from "@/lib/words";
import { accent } from "@/lib/theme";

export default function YourData() {
  const { result: r } = useAtlas();
  if (!r) return <div className="card mx-auto max-w-xl p-10 text-center"><p className="text-5xl" aria-hidden>🗃️</p><h1 className="h1 mt-2">No data yet</h1><Link href="/" className="btn mt-5">Go to the start</Link></div>;
  return (
    <div className="space-y-6">
      <Messages />
      <header><h1 className="h1">Your data</h1><p className="muted mt-1 max-w-2xl">Here is what we read from your files, and what kind of information each column holds. Personal details such as emails are hidden in the examples.</p></header>
      <div className="space-y-3">
        {r.tables.map((t, i) => {
          const a = accent(i), dropped = t.columns.reduce((s, c) => s + c.bad_values, 0);
          return (
            <details key={t.name} className="card overflow-hidden" open={i === 0}>
              <summary className="flex cursor-pointer flex-wrap items-center gap-3 px-5 py-4">
                <span className="h-4 w-4 rounded-full" style={{ background: a.solid }} aria-hidden />
                <span className="text-lg font-extrabold">{niceTable(t.name)}</span>
                <span className="chip bg-cream text-navy">{t.n_rows.toLocaleString("en-US")} rows</span><span className="chip bg-cream text-navy">{t.columns.filter((c) => !c.name.startsWith("_")).length} columns</span>
                <span className="text-sm text-mute">from {t.source}</span>{dropped > 0 && <span className="chip bg-sun-soft text-sun-ink">{dropped} value{dropped > 1 ? "s" : ""} left out</span>}
              </summary>
              <div className="overflow-x-auto border-t-2 border-line">
                <table className="w-full min-w-[640px] text-[15px]">
                  <thead><tr className="bg-cream text-left text-sm text-mute"><th className="px-5 py-2">Column</th><th className="px-3 py-2">Holds</th><th className="px-3 py-2">Empty</th><th className="px-3 py-2">Different values</th><th className="px-3 py-2">Examples</th></tr></thead>
                  <tbody>{t.columns.filter((c) => !c.name.startsWith("_")).map((c) => (
                    <tr key={c.name} className="border-t border-line">
                      <td className="px-5 py-2 font-bold">{niceCol(c.name)}<span className="ml-2 font-mono text-xs font-normal text-mute">{c.name}</span>{c.pii && <span className="chip ml-2 bg-coral-soft !py-0 text-coral-ink">private</span>}</td>
                      <td className="px-3 py-2"><span className="chip bg-teal-soft !py-0.5 text-teal-ink">{typeWord(c)}</span></td>
                      <td className="px-3 py-2">{c.null_rate === 0 ? "none" : `${(c.null_rate * 100).toFixed(1)}%`}{c.bad_values > 0 && <span className="text-coral-ink"> · {c.bad_values} unusable</span>}</td>
                      <td className="px-3 py-2">{c.n_distinct.toLocaleString("en-US")}</td><td className="max-w-[260px] truncate px-3 py-2 text-mute">{c.samples.join(", ")}</td>
                    </tr>))}</tbody>
                </table>
              </div>
            </details>
          );
        })}
      </div>
    </div>
  );
}
