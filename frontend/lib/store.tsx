"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { API_BASE, fetchDiagnostics, loadEval, loadSampleFiles, probeAi } from "./api";
import type { AiState, AnalysisResult, Diagnostics, EvalBundle, Persona, Progress } from "./types";
import type { Customisation } from "./export";
import { lastRun, saveRun } from "./storage";
import { analyze, RunFailed } from "../engine/runner";

type Decision = "confirm" | "reject";
const emptyCustom = (): Customisation => ({ visible: {}, titles: {}, kinds: {}, order: [] });
const MAX_FILE_MB = 200;

interface Ctx {
  result: AnalysisResult | null; busy: boolean; progress: Progress[]; error: string | null; notice: string | null; evalData: EvalBundle | null;
  ai: AiState; diag: Diagnostics | null; refreshAi: () => Promise<void>; testAi: () => Promise<Diagnostics | null>;
  goal: string; setGoal: (g: string) => void; persona: Persona; setPersona: (p: Persona) => void;
  picked: File[]; addFiles: (f: FileList | File[]) => void; removeFile: (i: number) => void; canRerun: boolean;
  decisions: Record<string, Decision>; decide: (id: string, d: Decision | null) => void;
  custom: Customisation; toggle: (id: string, on: boolean) => void; rename: (id: string, t: string) => void;
  setKind: (id: string, k: "bar" | "line" | "table") => void; move: (id: string, dir: -1 | 1, ids: string[]) => void; resetCustom: () => void;
  runUploads: () => Promise<boolean>; runExample: () => Promise<boolean>; rerun: () => Promise<boolean>; runFiles: (files: { name: string; data: Uint8Array }[], decisions?: Record<string, Decision>, quiet?: boolean) => Promise<AnalysisResult | null>; clearMessages: () => void;
}

const AtlasContext = createContext<Ctx | null>(null);
export const useAtlas = (): Ctx => { const c = useContext(AtlasContext); if (!c) throw new Error("AtlasProvider is missing"); return c; };

export function AtlasProvider({ children }: { children: ReactNode }) {
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<Progress[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [evalData, setEval] = useState<EvalBundle | null>(null);
  const [ai, setAi] = useState<AiState>("checking");
  const [diag, setDiag] = useState<Diagnostics | null>(null);
  const [goal, setGoal] = useState("");
  const [persona, setPersona] = useState<Persona>("executive");
  const [picked, setPicked] = useState<File[]>([]);
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [custom, setCustom] = useState<Customisation>(emptyCustom());
  const [canRerun, setCanRerun] = useState(false);
  const bytes = useRef<{ name: string; data: Uint8Array }[] | null>(null);

  const aiCheck = useRef<Promise<boolean> | null>(null);
  const refreshAi = useCallback(async () => {
    setAi("checking");
    const p = (async () => {
      const d = await fetchDiagnostics();
      setDiag(d);
      const ready = !!d && d.llm.enabled && d.llm.providers.some((x) => x.active && (!x.needs_key || x.has_key));
      setAi(ready ? "ready" : "off");
      return ready;
    })();
    aiCheck.current = p;
    await p;
  }, []);

  useEffect(() => {
    let live = true;
    (async () => {
      const saved = await lastRun();
      if (live && saved) setResult(saved);
      try { const e = await loadEval(); if (live) setEval(e); } catch { /* the proof page explains the gap */ }
      if (live) await refreshAi();
    })();
    return () => { live = false; };
  }, [refreshAi]);

  useEffect(() => { if (result) { setGoal((g) => g || result.goal); setPersona(result.persona); } }, [result?.run_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const runFiles = useCallback(async (files: { name: string; data: Uint8Array }[], decs: Record<string, Decision> = {}, quiet = false) => {
    if (!quiet) { setBusy(true); setProgress([]); setError(null); setNotice(null); }
    try {
      bytes.current = files; setCanRerun(true);
      // if the AI-helper check is still in flight (a quick click after page load), wait for it rather than silently skipping the AI
      const aiNow = aiCheck.current && ai === "checking" ? await Promise.race([aiCheck.current, new Promise<boolean>((r) => setTimeout(() => r(false), 6000))]) : ai === "ready";
      const r = await analyze({ files, goal, persona, decisions: decs, maxRows: 300_000 }, { useAi: aiNow, apiBase: API_BASE, onProgress: (p) => setProgress((prev) => [...prev, p]) });
      setResult(r); setCustom(emptyCustom()); void saveRun(r);
      const aiExpected = aiNow && r.narrative.source !== "llm";
      if (aiExpected) setNotice("The AI helper did not answer this time, so the summary was written automatically. Everything else is unaffected. Open System check to test the AI helper.");
      return r;
    } catch (e) {
      setError(e instanceof RunFailed ? e.message : "Something unexpected went wrong. Please try again.");
      return null;
    } finally { if (!quiet) setBusy(false); }
  }, [goal, persona, ai]);

  const addFiles = useCallback((list: FileList | File[]) => {
    const arr = Array.from(list), tooBig = arr.find((f) => f.size > MAX_FILE_MB * 1048576);
    if (tooBig) { setError(`${tooBig.name} is larger than ${MAX_FILE_MB} MB, which is more than a browser can comfortably handle. Try a smaller export.`); return; }
    setError(null);
    setPicked((p) => [...p, ...arr].slice(0, 8));
  }, []);

  const runUploads = useCallback(async () => {
    if (!picked.length) { setError("Add at least one file first."); return false; }
    setDecisions({}); setBusy(true); setProgress([]); setError(null);
    try {
      const files = await Promise.all(picked.map(async (f) => ({ name: f.name, data: new Uint8Array(await f.arrayBuffer()) })));
      return (await runFiles(files, {}, true)) !== null;
    } finally { setBusy(false); }
  }, [picked, runFiles]);

  const runExample = useCallback(async () => {
    setDecisions({}); setBusy(true); setProgress([]); setError(null);
    try {
      const s = await loadSampleFiles();
      setGoal((g) => g || s.goal);
      const files = await Promise.all(s.files.map(async (f) => ({ name: f.name, data: new Uint8Array(await f.blob.arrayBuffer()) })));
      return (await runFiles(files, {}, true)) !== null;
    } catch { setError("The example files could not be loaded. Check your connection and try again."); return false; }
    finally { setBusy(false); }
  }, [runFiles]);

  const rerun = useCallback(async () => {
    if (!bytes.current) { setError("Add your files again to change the connections: they are not kept after a page reload."); return false; }
    setBusy(true); setProgress([]); setError(null);
    try { return (await runFiles(bytes.current, decisions, true)) !== null; } finally { setBusy(false); }
  }, [runFiles, decisions]);

  const testAi = useCallback(async () => { const d = await probeAi(); if (d) setDiag(d); return d; }, []);
  const decide = useCallback((id: string, d: Decision | null) => setDecisions((prev) => { const n = { ...prev }; if (d) n[id] = d; else delete n[id]; return n; }), []);
  const toggle = useCallback((id: string, on: boolean) => setCustom((c) => ({ ...c, visible: { ...c.visible, [id]: on } })), []);
  const rename = useCallback((id: string, t: string) => setCustom((c) => ({ ...c, titles: { ...c.titles, [id]: t } })), []);
  const setKind = useCallback((id: string, k: "bar" | "line" | "table") => setCustom((c) => ({ ...c, kinds: { ...c.kinds, [id]: k } })), []);
  const move = useCallback((id: string, dir: -1 | 1, ids: string[]) => setCustom((c) => { const o = [...ids]; const i = o.indexOf(id), j = i + dir; if (i < 0 || j < 0 || j >= o.length) return c; [o[i], o[j]] = [o[j], o[i]]; return { ...c, order: o }; }), []);

  const value = useMemo<Ctx>(() => ({
    result, busy, progress, error, notice, evalData, ai, diag, refreshAi, testAi, goal, setGoal, persona, setPersona, picked, addFiles, removeFile: (i) => setPicked((p) => p.filter((_, j) => j !== i)), canRerun,
    decisions, decide, custom, toggle, rename, setKind, move, resetCustom: () => setCustom(emptyCustom()), runUploads, runExample, rerun, runFiles, clearMessages: () => { setError(null); setNotice(null); },
  }), [result, busy, progress, error, notice, evalData, ai, diag, refreshAi, testAi, goal, persona, picked, addFiles, canRerun, decisions, decide, custom, toggle, rename, setKind, move, runUploads, runExample, rerun, runFiles]);

  return <AtlasContext.Provider value={value}>{children}</AtlasContext.Provider>;
}
