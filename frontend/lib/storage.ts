import type { AnalysisResult } from "./types";

/** Results live in the browser (IndexedDB, localStorage as fallback). Every call is guarded: storage can be disabled or full. */
const DB = "dataforge-atlas", STORE = "runs", LS_KEY = "dataforge-atlas:last";

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    try {
      const req = indexedDB.open(DB, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "run_id" });
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    } catch (e) { reject(e); }
  });
}

function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return open().then((db) => new Promise<T>((resolve, reject) => {
    const r = fn(db.transaction(STORE, mode).objectStore(STORE));
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  }));
}

export async function saveRun(result: AnalysisResult): Promise<void> {
  try { await tx("readwrite", (s) => s.put({ ...result, saved_at: Date.now() })); }
  catch { try { localStorage.setItem(LS_KEY, JSON.stringify(result)); } catch { /* storage unavailable: results stay in memory */ } }
}

export async function lastRun(): Promise<AnalysisResult | null> {
  try {
    const all = await tx<any[]>("readonly", (s) => s.getAll());
    if (all.length) return all.sort((a, b) => (b.saved_at ?? 0) - (a.saved_at ?? 0))[0] as AnalysisResult;
  } catch { /* fall through */ }
  try { const raw = localStorage.getItem(LS_KEY); return raw ? (JSON.parse(raw) as AnalysisResult) : null; } catch { return null; }
}

export async function listRuns(): Promise<{ run_id: string; generated_at: string; persona: string; rows_total: number }[]> {
  try {
    const all = await tx<any[]>("readonly", (s) => s.getAll());
    return all.sort((a, b) => (b.saved_at ?? 0) - (a.saved_at ?? 0)).map((r) => ({ run_id: r.run_id, generated_at: r.generated_at, persona: r.persona, rows_total: r.rows_total }));
  } catch { return []; }
}

export async function getRun(id: string): Promise<AnalysisResult | null> {
  try { return ((await tx<any>("readonly", (s) => s.get(id))) as AnalysisResult) ?? null; } catch { return null; }
}

export async function clearRuns(): Promise<void> {
  try { await tx("readwrite", (s) => s.clear()); } catch { /* nothing to clear */ }
  try { localStorage.removeItem(LS_KEY); } catch { /* ignore */ }
}
