"use client";
import { useEffect, useState } from "react";
import { useAtlas } from "@/lib/store";

const STEPS = [
  ["ingest", "Reading your files", "Opening every file and tidying the columns"],
  ["relationships", "Finding how they connect", "Looking for shared customer numbers, product codes and so on"],
  ["requirements", "Choosing your key numbers", "Picking what matters most for you"],
  ["kpi", "Calculating", "Adding everything up across your connected files"],
  ["insight", "Writing your summary", "Checking every number against your data"],
];

export function ProgressModal() {
  const { busy, progress } = useAtlas();
  const [secs, setSecs] = useState(0);
  useEffect(() => { if (!busy) { setSecs(0); return; } const t = setInterval(() => setSecs((s) => s + 1), 1000); return () => clearInterval(t); }, [busy]);
  if (!busy) return null;
  const state = (a: string) => (progress.some((p) => p.agent === a && p.phase === "done") ? "done" : progress.some((p) => p.agent === a) ? "running" : "waiting");
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-navy/50 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-label="Building your dashboard">
      <div className="card w-full max-w-lg animate-pop p-7">
        <h2 className="h2">Building your dashboard…</h2>
        <p className="muted mt-1 text-sm">This usually takes a few seconds. {secs > 8 ? "Big files take a little longer." : ""}</p>
        <ol className="mt-5 space-y-3">
          {STEPS.map(([id, title, sub]) => {
            const s = state(id), done = progress.find((p) => p.agent === id && p.phase === "done");
            return (
              <li key={id} className="flex items-start gap-3">
                <span className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-extrabold ${s === "done" ? "bg-leaf text-white" : s === "running" ? "border-2 border-teal bg-teal-soft" : "bg-line text-mute"}`}>
                  {s === "done" ? "✓" : s === "running" ? <span className="block h-3.5 w-3.5 animate-[spin_.9s_linear_infinite] rounded-full border-2 border-teal border-t-transparent" /> : "·"}
                </span>
                <div><p className={`font-bold ${s === "waiting" ? "text-mute" : "text-navy"}`}>{title}</p><p className="text-sm text-mute">{done?.summary ? done.summary : sub}</p></div>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
