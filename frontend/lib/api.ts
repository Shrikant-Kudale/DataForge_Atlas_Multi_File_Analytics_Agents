import type { Diagnostics, EvalBundle } from "./types";

/** Empty means same origin (Vercel). Locally, NEXT_PUBLIC_API_URL points at the optional Python server (see .env.example). */
export const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
export interface NamedFile { name: string; blob: Blob }

async function withTimeout(url: string, init: RequestInit, ms: number): Promise<Response> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), ms);
  try { return await fetch(url, { ...init, signal: ctl.signal }); } finally { clearTimeout(t); }
}

/** What the AI helper looks like right now (configuration only: no key is returned and nothing is spent). */
export async function fetchDiagnostics(): Promise<Diagnostics | null> {
  try {
    const r = await withTimeout(`${API_BASE}/api/diagnostics`, { cache: "no-store" }, 8000);
    if (!r.ok) return null;
    const d = (await r.json()) as Diagnostics;
    return d && d.llm && Array.isArray(d.llm.providers) ? d : null;
  } catch { return null; }
}

/** One tiny real request to each active AI provider, so a problem is shown in plain words instead of guessed at. */
export async function probeAi(): Promise<Diagnostics | null> {
  try {
    const r = await withTimeout(`${API_BASE}/api/diagnostics?probe=1`, { cache: "no-store", headers: { "x-atlas": "1" } }, 45000);
    return r.ok ? ((await r.json()) as Diagnostics) : null;
  } catch { return null; }
}

export async function loadEval(): Promise<EvalBundle> {
  const r = await fetch("/demo/eval.json", { cache: "force-cache" });
  if (!r.ok) throw new Error("Evaluation results are missing");
  return (await r.json()) as EvalBundle;
}

export async function loadSampleFiles(): Promise<{ files: NamedFile[]; goal: string }> {
  const m = await (await fetch("/samples/manifest.json")).json();
  const files = await Promise.all((m.files as string[]).map(async (name) => ({ name, blob: await (await fetch(`/samples/${name}`)).blob() })));
  return { files, goal: m.goal as string };
}
