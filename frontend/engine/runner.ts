import type { AnalysisResult, Progress } from "../lib/types";
import type { AnalysisInput } from "./pipeline";

/** Runs the analysis in a Web Worker so the page never freezes. If workers are missing or crash, the same engine runs in place. */
export class RunFailed extends Error { constructor(message: string, readonly friendly: boolean) { super(message); } }
class WorkerUnavailable extends Error {}
interface Opts { useAi: boolean; apiBase: string; onProgress: (p: Progress) => void }

async function inPlace(input: AnalysisInput, opts: Opts): Promise<AnalysisResult> {
  const { runAnalysis, AnalysisError } = await import("./pipeline");
  const { httpLlm } = await import("./insights");
  try { return await runAnalysis(input, { llm: opts.useAi ? httpLlm(opts.apiBase) : null, onProgress: opts.onProgress }); }
  catch (e) { throw new RunFailed(e instanceof Error ? e.message : "Something unexpected went wrong.", e instanceof AnalysisError); }
}

function inWorker(input: AnalysisInput, opts: Opts): Promise<AnalysisResult> {
  return new Promise((resolve, reject) => {
    let w: Worker;
    try { w = new Worker(new URL("./engine.worker.ts", import.meta.url)); } catch { reject(new WorkerUnavailable()); return; }
    let started = false;
    w.onmessage = (e: MessageEvent) => {
      started = true;
      if (e.data.type === "progress") opts.onProgress(e.data.p);
      else if (e.data.type === "result") { w.terminate(); resolve(e.data.result); }
      else { w.terminate(); reject(new RunFailed(e.data.message, !!e.data.friendly)); }
    };
    w.onerror = () => { w.terminate(); reject(started ? new RunFailed("The analysis stopped unexpectedly. Try again, or try fewer or smaller files.", false) : new WorkerUnavailable()); };
    const copies = input.files.map((f) => ({ name: f.name, data: f.data.slice(0) }));  // the originals stay for "update my dashboard"
    w.postMessage({ input: { ...input, files: copies }, useAi: opts.useAi, apiBase: opts.apiBase }, copies.map((c) => c.data.buffer));
  });
}

export async function analyze(input: AnalysisInput, opts: Opts): Promise<AnalysisResult> {
  if (typeof Worker === "undefined") return inPlace(input, opts);
  try { return await inWorker(input, opts); }
  catch (e) { if (e instanceof WorkerUnavailable) return inPlace(input, opts); throw e; }
}
