"use client";
import { useState } from "react";
import { API_BASE } from "@/lib/api";
import { useAtlas } from "@/lib/store";

const Tick = ({ ok }: { ok: boolean | null }) => <span className={`inline-grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-extrabold text-white ${ok === null ? "bg-mute" : ok ? "bg-leaf" : "bg-coral"}`} aria-label={ok === null ? "not tested" : ok ? "working" : "problem"}>{ok === null ? "?" : ok ? "✓" : "!"}</span>;

export default function System() {
  const { ai, diag, refreshAi, testAi } = useAtlas();
  const [testing, setTesting] = useState(false);
  const [tested, setTested] = useState(false);
  const results = Object.fromEntries((diag?.probe?.results ?? []).map((r) => [r.provider, r]));
  const run = async () => { setTesting(true); await testAi(); setTested(true); setTesting(false); };
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header><h1 className="h1">System check</h1><p className="muted mt-1">Is everything connected? Nothing on this page shows a secret key.</p></header>

      <section className="card p-6">
        <div className="flex items-center gap-3"><Tick ok /><div><h2 className="h2">Your analysis</h2><p className="text-navy/80">Runs inside this browser tab. It needs no server, so it works even when nothing else does, and your files never leave your device.</p></div></div>
      </section>

      <section className="card p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3"><Tick ok={ai === "checking" ? null : ai === "ready"} /><div><h2 className="h2">AI helper</h2><p className="text-navy/80">Writes the friendly summary and helps pick key numbers. If it is off, the app writes them automatically and everything still works.</p></div></div>
          <div className="flex gap-2"><button className="btn-soft" onClick={() => void refreshAi()}>Check again</button><button className="btn" disabled={testing || !diag} onClick={() => void run()}>{testing ? "Testing…" : "Test it now"}</button></div>
        </div>
        {!diag && ai !== "checking" && (
          <div className="mt-4 rounded-2xl bg-sun-soft p-4 text-sun-ink"><p className="font-bold">We could not reach the AI helper service at {API_BASE || "this site"}/api/diagnostics.</p>
            <ul className="mt-1 list-disc pl-5"><li>On Vercel: open your project, go to <b>Deployments → latest → Functions</b>, and look for <code>api/llm</code> and <code>api/diagnostics</code>. If they are missing, redeploy.</li><li>On your computer: run <code>python dev.py</code>.</li><li>The app keeps working without it.</li></ul></div>
        )}
        {diag && (
          <ul className="mt-4 divide-y-2 divide-line">
            {diag.llm.providers.map((p) => {
              const r = results[p.name];
              return (
                <li key={p.name} className="flex gap-3 py-3">
                  <Tick ok={r ? r.ok : p.active ? null : false} />
                  <div className="min-w-0">
                    <p className="font-bold capitalize">{p.name} <span className="font-mono text-sm font-normal text-mute">{p.model}</span> {p.position && <span className="chip ml-1 bg-cream !py-0 text-navy">tried #{p.position}</span>}</p>
                    <p className="text-sm text-mute">{p.needs_key ? (p.has_key ? `Key found (${p.env_key})` : `Needs a key: add ${p.env_key}`) : "No key needed"} · {p.active ? "switched on" : "switched off"}{r ? ` · ${r.ok ? `answered in ${(r.latency_ms / 1000).toFixed(1)} s` : "did not answer"}` : ""}</p>
                    {p.key_hint && <p className="mt-1 text-sm font-semibold text-coral-ink">{p.key_hint}</p>}
                    {!p.active && p.needs_key && !p.has_key && <p className="mt-1 text-sm">Fix: in Vercel open <b>Settings → Environment Variables</b>, add <code>{p.env_key}</code>, then <b>Redeploy</b>.</p>}
                    {r && !r.ok && <p className="mt-1 text-sm font-semibold text-coral-ink">{r.detail}</p>}
                    {r && r.ok && <p className="mt-1 text-sm text-leaf-ink">Working.</p>}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {tested && diag?.probe && !diag.probe.results.length && <p className="mt-3 rounded-2xl bg-sun-soft p-4 text-sun-ink">No provider is switched on yet. Add <code>GROQ_API_KEY</code> (and optionally <code>GROQ_MODEL</code>) and redeploy.</p>}
        {tested && diag?.probe && diag.probe.results.length > 0 && !diag.probe.results.some((r) => r.ok) && <p className="mt-3 rounded-2xl bg-sun-soft p-4 text-sun-ink">No AI provider answered. Your dashboards are not affected: summaries are written automatically.</p>}
        {tested && diag?.probe?.results.some((r) => r.ok) && <p className="mt-3 rounded-2xl bg-leaf-soft p-4 text-leaf-ink">The AI helper is working.</p>}
      </section>

      <section className="card p-6"><h2 className="h2">Settings we look for</h2>
        <p className="muted mt-1">Set these as environment variables (Vercel: Settings → Environment Variables; locally: the <code>.env</code> file). Both spellings work.</p>
        <dl className="mt-3 grid gap-x-6 gap-y-1 text-[15px] sm:grid-cols-[auto_1fr]">
          <dt className="font-mono font-bold">GROQ_API_KEY</dt><dd className="text-mute">your key from console.groq.com (starts with gsk_). <code>GROK_API_KEY</code> is accepted too.</dd>
          <dt className="font-mono font-bold">GROQ_MODEL</dt><dd className="text-mute">for example <code>openai/gpt-oss-120b</code> (default <code>openai/gpt-oss-20b</code>)</dd>
          <dt className="font-mono font-bold">OPENROUTER_API_KEY</dt><dd className="text-mute">optional backup provider</dd>
          <dt className="font-mono font-bold">POLLINATIONS_API_KEY</dt><dd className="text-mute">optional; the keyless Pollinations endpoint is tried last</dd>
          <dt className="font-mono font-bold">LLM_PROVIDER_ORDER</dt><dd className="text-mute">default <code>groq,openrouter,pollinations</code></dd>
        </dl>
        <p className="mt-3 text-sm text-mute">After changing a variable on Vercel you must redeploy for it to take effect.</p>
      </section>
    </div>
  );
}
