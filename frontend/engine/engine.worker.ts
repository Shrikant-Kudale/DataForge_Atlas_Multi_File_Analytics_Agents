/// <reference lib="webworker" />
import { runAnalysis, AnalysisError, type AnalysisInput } from "./pipeline";
import { httpLlm } from "./insights";

interface Job { input: AnalysisInput; useAi: boolean; apiBase: string }

self.onmessage = async (e: MessageEvent<Job>) => {
  const { input, useAi, apiBase } = e.data;
  try {
    const result = await runAnalysis(input, { llm: useAi ? httpLlm(apiBase) : null, onProgress: (p) => (self as unknown as Worker).postMessage({ type: "progress", p }) });
    (self as unknown as Worker).postMessage({ type: "result", result });
  } catch (err) {
    (self as unknown as Worker).postMessage({ type: "error", message: err instanceof Error ? err.message : "Something unexpected went wrong.", friendly: err instanceof AnalysisError });
  }
};
