"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Messages } from "@/components/Messages";
import { useAtlas } from "@/lib/store";
import type { Persona } from "@/lib/types";

const WHO: { id: Persona; icon: string; title: string; note: string; bg: string }[] = [
  { id: "executive", icon: "🧭", title: "The big picture", note: "Sales, growth, the headline numbers", bg: "bg-teal-soft" },
  { id: "operations", icon: "🛠️", title: "Day to day", note: "Volumes, orders, what is moving", bg: "bg-sun-soft" },
  { id: "finance", icon: "💰", title: "Money matters", note: "Revenue and trends over time", bg: "bg-leaf-soft" },
  { id: "analyst", icon: "🔎", title: "The details", note: "Data quality and every breakdown", bg: "bg-sky-soft" },
];
const IDEAS = ["Which products sell best?", "How are sales changing month by month?", "Which cities bring in the most money?", "Can I trust how these files connect?"];
const KINDS = [["📄", "CSV or Excel export"], ["🧩", "JSON data"], ["🗂️", "XML files"], ["📝", "Plain text notes"]];

export default function Start() {
  const s = useAtlas();
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const go = async (fn: () => Promise<boolean>) => { if (await fn()) router.push("/dashboard/"); };
  return (
    <div className="space-y-10">
      <Messages />
      <section className="grid items-center gap-8 md:grid-cols-[1.2fr_1fr]">
        <div>
          <p className="chip bg-sun-soft text-sun-ink">No sign-up. Nothing is uploaded.</p>
          <h1 className="h1 mt-3 md:text-5xl md:leading-[1.1]">Combine your files.<br /><span className="text-teal">See what they say.</span></h1>
          <p className="mt-4 max-w-xl text-lg text-navy/80">Drop in spreadsheets, JSON, XML or text notes, even from different systems. We work out how they fit together and build you a dashboard and a short report in seconds.</p>
          <div className="mt-5 flex flex-wrap gap-2">{KINDS.map(([i, t]) => <span key={t} className="chip bg-paper text-navy shadow-soft"><span aria-hidden>{i}</span>{t}</span>)}</div>
        </div>
        <svg viewBox="0 0 360 250" className="hidden h-auto w-full md:block" aria-hidden>
          <rect x="6" y="30" width="130" height="86" rx="18" fill="#E3F6F6" stroke="#0FA3A3" strokeWidth="3" /><rect x="224" y="12" width="130" height="86" rx="18" fill="#FFF4D6" stroke="#FFB627" strokeWidth="3" />
          <rect x="30" y="150" width="130" height="86" rx="18" fill="#FFE9E5" stroke="#FF6B5A" strokeWidth="3" /><rect x="214" y="140" width="130" height="96" rx="18" fill="#E3F2FC" stroke="#2D9CDB" strokeWidth="3" />
          <path d="M136 72 C180 72 180 55 224 55" stroke="#3DBE7A" strokeWidth="5" fill="none" strokeLinecap="round" strokeDasharray="1 11" /><path d="M95 116 C95 135 95 135 95 150" stroke="#3DBE7A" strokeWidth="5" fill="none" strokeLinecap="round" strokeDasharray="1 11" /><path d="M160 190 C190 190 190 188 214 188" stroke="#3DBE7A" strokeWidth="5" fill="none" strokeLinecap="round" strokeDasharray="1 11" />
          {[[24, 52], [24, 72], [24, 92], [240, 34], [240, 54], [240, 74], [48, 172], [48, 192], [48, 212], [230, 162], [230, 184], [230, 206]].map(([x, y], i) => <rect key={i} x={x} y={y} width={i % 3 === 2 ? 50 : 84} height="8" rx="4" fill="#1B2A41" opacity=".25" />)}
          <circle cx="180" cy="122" r="22" fill="#0FA3A3" /><text x="180" y="130" textAnchor="middle" fontSize="24" fill="#fff">✓</text>
        </svg>
      </section>

      <section className="grid gap-6 lg:grid-cols-[1.1fr_1fr]">
        <div className="card p-6">
          <h2 className="h2"><span className="mr-2 inline-grid h-8 w-8 place-items-center rounded-full bg-teal text-base text-white">1</span>Add your files</h2>
          <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); s.addFiles(e.dataTransfer.files); }}
            onClick={() => input.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
            className={`mt-4 cursor-pointer rounded-2xl border-[3px] border-dashed px-6 py-10 text-center transition ${over ? "border-teal bg-teal-soft" : "border-line bg-cream hover:border-teal hover:bg-teal-soft/50"}`}>
            <p className="text-4xl" aria-hidden>📂</p>
            <p className="mt-2 text-lg font-bold">Drop your files here</p>
            <p className="text-mute">or <span className="font-bold text-teal underline">choose files</span>. You can add several at once.</p>
            <input ref={input} type="file" multiple accept=".csv,.tsv,.json,.ndjson,.jsonl,.xml,.txt,.gz" className="hidden" onChange={(e) => { if (e.target.files) s.addFiles(e.target.files); e.target.value = ""; }} />
          </div>
          {s.picked.length > 0 && (
            <ul className="mt-4 space-y-2">
              {s.picked.map((f, i) => (
                <li key={f.name + i} className="flex items-center justify-between rounded-xl bg-leaf-soft px-4 py-2.5">
                  <span className="truncate font-semibold">📄 {f.name} <span className="font-normal text-mute">· {f.size > 1048576 ? `${(f.size / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(f.size / 1024))} KB`}</span></span>
                  <button className="ml-3 rounded-full px-2 text-xl text-mute hover:text-coral" aria-label={`Remove ${f.name}`} onClick={() => s.removeFile(i)}>×</button>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-5 flex flex-wrap items-center gap-3 border-t-2 border-line pt-4">
            <span className="text-mute">No files handy?</span>
            <button className="btn-sun" disabled={s.busy} onClick={() => void go(s.runExample)}>✨ Try the example files</button>
          </div>
        </div>

        <div className="card p-6">
          <h2 className="h2"><span className="mr-2 inline-grid h-8 w-8 place-items-center rounded-full bg-sun text-base text-navy">2</span>Who is this for?</h2>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {WHO.map((p) => (
              <button key={p.id} aria-pressed={s.persona === p.id} onClick={() => s.setPersona(p.id)}
                className={`rounded-2xl border-[3px] p-3 text-left transition hover:-translate-y-0.5 ${p.bg} ${s.persona === p.id ? "border-navy shadow-pop" : "border-transparent"}`}>
                <span className="text-2xl" aria-hidden>{p.icon}</span><span className="block font-extrabold text-navy">{p.title}</span><span className="block text-sm text-navy/70">{p.note}</span>
              </button>
            ))}
          </div>
          <label htmlFor="goal" className="mt-5 block font-bold">What do you want to find out? <span className="font-normal text-mute">(optional)</span></label>
          <textarea id="goal" rows={2} maxLength={500} value={s.goal} onChange={(e) => s.setGoal(e.target.value)} placeholder="For example: which products sell best?" className="mt-1 w-full rounded-2xl border-2 border-line bg-cream px-4 py-3 focus:border-teal focus:outline-none" />
          <div className="mt-2 flex flex-wrap gap-2">{IDEAS.map((t) => <button key={t} onClick={() => s.setGoal(t)} className="chip bg-cream text-navy ring-2 ring-line hover:ring-teal">{t}</button>)}</div>
        </div>
      </section>

      <section className="card flex flex-wrap items-center justify-between gap-4 p-6">
        <div><h2 className="h2"><span className="mr-2 inline-grid h-8 w-8 place-items-center rounded-full bg-coral text-base text-white">3</span>See your dashboard</h2>
          <p className="text-mute">{s.picked.length ? `${s.picked.length} file${s.picked.length > 1 ? "s" : ""} ready.` : "Add a file or try the examples to begin."}</p></div>
        <div className="flex flex-wrap items-center gap-3">
          {s.result && !s.picked.length && <Link href="/dashboard/" className="btn-soft">Open my last dashboard</Link>}
          <button className="btn px-8 py-4 text-lg" disabled={s.busy || !s.picked.length} onClick={() => void go(s.runUploads)}>Build my dashboard →</button>
        </div>
      </section>
    </div>
  );
}
