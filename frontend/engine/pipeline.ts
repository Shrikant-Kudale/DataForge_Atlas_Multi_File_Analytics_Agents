/** The agent team, as a LangGraph: one supervisor routes six workers. Runs in the browser; the only network call is the optional AI helper. */
import { Annotation, END, START, StateGraph } from "@langchain/langgraph/web";
import type { AnalysisResult, Widget } from "../lib/types";
import { truncateTables, parseFile } from "./ingest";
import { buildFacts, checkGrounding, factsForPrompt, fmt, LlmUnavailable, narrativeWithLlm, reportMarkdown, selectWithLlm, templateNarrative, type LlmPort } from "./insights";
import { buildUnified, checkJoin, planUnified, type JoinCheck, type JoinStep, type UnifiedPlan } from "./joins";
import { driverRows, generateCandidates, rankCandidates, runScalar, runSeries, segmentContribution, type Candidate, type UCol, type MainInfo } from "./kpi";
import { profileTable, type TableProfile } from "./profile";
import { discoverLinks, thresholds as TH, type Link } from "./relationships";
import { tokens } from "./text";
import { ParseError, ValidationError, type StructuralLink, type Table } from "./types";

export const AGENTS = ["ingest", "relationships", "requirements", "kpi", "insight"] as const;
export const AGENT_LABELS: Record<string, string> = { ingest: "Reading your files", relationships: "Finding how they connect", requirements: "Choosing your key numbers", kpi: "Calculating", insight: "Writing your summary" };
const STOP = new Set("the a an and or of to for in on by with show me my our is are what how why from this that i want need".split(" "));

export interface AnalysisInput { files: { name: string; data: Uint8Array }[]; goal: string; persona: string; decisions: Record<string, "confirm" | "reject">; notes?: string[]; maxRows?: number }
export interface Progress { agent: string; label: string; phase: "start" | "done"; summary: string; ms: number; step: number; steps: number }
export interface Deps { llm?: LlmPort | null; onProgress?: (p: Progress) => void; now?: () => number }
export class AnalysisError extends Error {}

const A = <T,>() => Annotation<T>();
const State = Annotation.Root({
  input: A<AnalysisInput>(), done: A<string[]>(), next: A<string>(), error: A<string | null>(), trace: A<any[]>(), warnings: A<string[]>(), t0: A<number>(), llmDown: A<boolean>(),
  tables: A<Table[]>(), profiles: A<Record<string, TableProfile>>(), structural: A<StructuralLink[]>(), links: A<Link[]>(), status: A<Record<string, string>>(), checks: A<Record<string, JoinCheck>>(),
  plan: A<UnifiedPlan>(), candidates: A<Candidate[]>(), main: A<MainInfo>(), selection: A<string[]>(), reqSource: A<string>(), reqWhy: A<string>(),
  widgets: A<any[]>(), unifiedInfo: A<{ rows: number; columns: number }>(), drivers: A<any>(), narrative: A<any>(),
});
type S = typeof State.State;

const sha = async (s: string) => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)))).map((b) => b.toString(16).padStart(2, "0")).join("");

export async function runAnalysis(input: AnalysisInput, deps: Deps = {}): Promise<AnalysisResult> {
  const now = deps.now ?? (() => performance.now());
  const maxRows = input.maxRows ?? 300_000;
  const t0 = now();
  const event = (s: S, agent: string, started: number, summary: string, details: Record<string, unknown> = {}, status = "ok") =>
    [...s.trace, { agent, status, started_ms: +(started - s.t0).toFixed(2), duration_ms: +(now() - started).toFixed(2), summary, details }];
  const announce = (agent: string, phase: "start" | "done", summary: string, ms: number) => {
    const step = AGENTS.indexOf(agent as (typeof AGENTS)[number]);
    deps.onProgress?.({ agent, label: AGENT_LABELS[agent], phase, summary, ms, step: step + 1, steps: AGENTS.length });
  };
  const worker = (agent: (typeof AGENTS)[number], fn: (s: S, started: number) => Promise<Partial<S>> | Partial<S>) => async (s: S): Promise<Partial<S>> => {
    const started = now();
    announce(agent, "start", "", 0);
    const out = await fn(s, started);
    const last = (out.trace ?? s.trace).slice(-1)[0];
    announce(agent, "done", last?.summary ?? "", last?.duration_ms ?? 0);
    return out;
  };

  const supervisor = (s: S): Partial<S> => {
    const started = now();
    const nxt = s.error ? "end" : AGENTS.find((a) => !s.done.includes(a)) ?? "end";
    return { next: nxt, trace: event(s, "supervisor", started, `route to ${nxt}`, { completed: s.done }) };
  };

  const ingest = worker("ingest", async (s, started) => {
    const tables: Table[] = [], structural: StructuralLink[] = [], warnings = [...s.warnings];
    const used = new Set<string>();
    try {
      for (const f of s.input.files) {
        const parsed = await parseFile(f.name, f.data, maxRows);
        const base = parsed.tables[0].name;
        let name = base, n = 2;
        while (used.has(name)) name = `${base}_${n++}`;
        if (name !== base) {
          for (const t of parsed.tables) t.name = name + t.name.slice(base.length);
          parsed.links = parsed.links.map((l) => ({ ...l, childTable: name + l.childTable.slice(base.length), parentTable: name + l.parentTable.slice(base.length) }));
        }
        used.add(name);
        tables.push(...parsed.tables); structural.push(...parsed.links);
        warnings.push(...parsed.warnings.map((w) => `${f.name}: ${w}`));
      }
      warnings.push(...truncateTables(tables, structural, maxRows));
      for (const t of tables) {
        if (!t.columns.length) throw new ValidationError(`${t.name}: no columns`);
        if (t.columns.length > 200) throw new ValidationError(`${t.name}: more than 200 columns`);
        if (!t.rows.length) throw new ValidationError(`${t.name}: no data rows`);
      }
      if (tables.reduce((a, t) => a + t.rows.length, 0) > maxRows * 3) throw new ValidationError("too many rows across all files; add fewer or smaller files");
    } catch (e) {
      if (e instanceof ParseError || e instanceof ValidationError) return { error: e.message, tables: [], done: [...s.done, "ingest"], trace: event(s, "ingest", started, `stopped: ${e.message}`, {}, "error") };
      throw e;
    }
    const profiles: Record<string, TableProfile> = {};
    for (const t of tables) profiles[t.name] = profileTable(t);
    for (const [name, tp] of Object.entries(profiles)) for (const c of Object.values(tp.columns)) if (c.bad_values) warnings.push(`${name}.${c.name}: ${c.bad_values} value(s) left out (not a usable ${c.dtype})`);
    const rows = tables.reduce((a, t) => a + t.rows.length, 0);
    return { tables, profiles, structural, warnings, done: [...s.done, "ingest"],
      trace: event(s, "ingest", started, `${s.input.files.length} file(s) -> ${tables.length} table(s), ${rows.toLocaleString("en-US")} rows`, { tables: Object.fromEntries(tables.map((t) => [t.name, t.rows.length])), structural_links: structural.length }) };
  });

  const relationships = worker("relationships", (s, started) => {
    const by = Object.fromEntries(s.tables.map((t) => [t.name, t]));
    const links = discoverLinks(s.tables, s.profiles, s.structural);
    const dec = s.input.decisions ?? {};
    const checks: Record<string, JoinCheck> = {}, status: Record<string, string> = {}, warnings = [...s.warnings];
    for (const l of links) {
      let chk: JoinCheck | undefined;
      if (l.band !== "reject" || dec[l.id]) { chk = checkJoin(by[l.child_table].rows.map((r) => r[l.child_col]), by[l.parent_table].rows.map((r) => r[l.parent_col])); checks[l.id] = chk; }
      const d = dec[l.id];
      if (d === "reject") status[l.id] = "rejected";
      else if (l.origin === "structural") status[l.id] = "accepted";
      else if (d === "confirm") {
        status[l.id] = chk && chk.fanout_ok ? "accepted" : "rejected";  // a person cannot override the row-multiplication guard
        if (status[l.id] === "rejected") warnings.push(`${l.child_table} → ${l.parent_table}: your confirmation was refused because joining them would multiply rows`);
      } else if (l.band === "accept" && chk?.ok) status[l.id] = "accepted";
      else if ((l.band === "accept" || l.band === "review") && chk) status[l.id] = "review";
      else status[l.id] = "rejected";
      if (l.ambiguous && status[l.id] !== "rejected") warnings.push(`${l.child_table}.${l.child_col}: another file matched almost as well; please confirm which is right`);
    }
    const accepted = links.filter((l) => status[l.id] === "accepted");
    const plan = planUnified(Object.fromEntries(s.tables.map((t) => [t.name, t.rows.length])), accepted)!;
    const nReview = Object.values(status).filter((x) => x === "review").length;
    return { links, status, checks, plan, warnings, done: [...s.done, "relationships"],
      trace: event(s, "relationships", started, `${accepted.length} accepted, ${nReview} need review; main table: ${plan.root}`,
        { candidates_scored: links.filter((l) => l.origin === "scored").length, root: plan.root, joins: plan.steps.map((x) => `${x.child_table}.${x.child_col}->${x.parent_table}.${x.parent_col}`) }) };
  });

  const requirements = worker("requirements", async (s, started) => {
    const reached = [s.plan.root, ...s.plan.steps.map((x) => x.parent_table)];
    const cols: UCol[] = reached.flatMap((tn) => Object.values(s.profiles[tn].columns).map((p) => ({ alias: `${tn}__${p.name}`, table: tn, col: p.name, dtype: p.dtype, role: p.role, nDistinct: p.n_distinct, pii: p.pii,
      isKey: p.role === "id" && p.unique_ratio >= 0.98 && !["_rid", "_parent_rid", "line_no"].includes(p.name) })));
    const { candidates: gen, main } = generateCandidates(cols, s.plan.root, TH.kpi.top_n);
    const okLinks = s.links.filter((l) => l.origin === "scored" && s.status[l.id] === "accepted");
    const cands = [...gen];
    if (okLinks.length) cands.push({ id: "link_health", kind: "kpi", title: "How well your files match up", formula: "1 - mean orphan rate over accepted links", sources: okLinks.map((l) => l.id), tags: ["quality"], unit: "ratio", spec: { t: "linkHealth" },
      why: "The share of rows that found their match in the other files. High means the combined data is trustworthy.", how: "Looks at each accepted connection and measures how many rows found a partner, then averages them." });
    const goalTerms = new Set(tokens(s.input.goal ?? "").filter((w) => !STOP.has(w)));
    const ranked = rankCandidates(cands, (TH.personas as Record<string, Record<string, number>>)[s.input.persona] ?? {}, goalTerms);
    const quota: Record<string, number> = { kpi: Math.max(2, TH.kpi.max_kpis - 4), bar: 2, line: 1 }, taken: Record<string, number> = {};
    let selection: string[] = [];
    for (const c of ranked) if ((taken[c.kind] ?? 0) < quota[c.kind] && selection.length < TH.kpi.max_kpis) { selection.push(c.id); taken[c.kind] = (taken[c.kind] ?? 0) + 1; }
    let source = "rules", why = "Chosen from what your data can support, weighted for who the dashboard is for and the words in your goal.", llmDown = s.llmDown ?? false, details: Record<string, unknown> = {};
    if (deps.llm && !llmDown) {
      try {
        const r = await selectWithLlm(deps.llm, s.input.goal ?? "", s.input.persona, ranked, TH.kpi.max_kpis);
        selection = r.selected; source = "llm"; why = r.rationale || why;
        details = { provider: r.reply.provider, model: r.reply.model, latency_ms: r.reply.ms };
      } catch (e) {
        details = { fallback: `${(e as Error).name}: ${(e as Error).message.slice(0, 120)}` };
        llmDown = e instanceof LlmUnavailable;
      }
    }
    return { candidates: ranked, main, selection, reqSource: source, reqWhy: why, llmDown, done: [...s.done, "requirements"],
      trace: event(s, "requirements", started, `${cands.length} candidate numbers, ${selection.length} chosen via ${source}`, { selected: selection, ...details }) };
  });

  const kpi = worker("kpi", (s, started) => {
    const by = Object.fromEntries(s.tables.map((t) => [t.name, t]));
    let plan = s.plan, warnings = [...s.warnings];
    let u = buildUnified(plan, by, s.profiles);
    const rootRows = by[plan.root].rows.length;
    if (u.size !== rootRows) {  // a many-to-one join must not change the row count
      warnings.push(`the combined view had ${u.size} rows but the main table has ${rootRows}; using the main table on its own`);
      plan = { root: plan.root, steps: [], unreached: s.tables.map((t) => t.name).filter((n) => n !== plan.root).sort() };
      u = buildUnified(plan, by, s.profiles);
    }
    const parentStep = new Map<string, JoinStep>(plan.steps.map((x) => [x.parent_table, x]));
    const linkById = new Map(s.links.map((l) => [l.id, l]));
    const pathFor = (sources: string[]): { path: string[]; conf: number } => {
      const steps: JoinStep[] = [];
      for (const src of sources) { let tn = src.split(".")[0]; while (parentStep.has(tn) && !steps.includes(parentStep.get(tn)!)) { const st = parentStep.get(tn)!; steps.push(st); tn = st.child_table; } }
      const ids = steps.map((x) => `${x.child_table}.${x.child_col}->${x.parent_table}.${x.parent_col}`);
      return { path: ids.map((i) => i.replace("->", " → ")), conf: Math.min(1, ...ids.map((i) => linkById.get(i)?.score ?? 1)) };
    };
    const widgets: any[] = s.candidates.map((c) => {
      const w: any = { id: c.id, kind: c.kind, title: c.title, unit: c.unit, size: { kpi: "s", bar: "m", line: "l" }[c.kind], value: null, data: [], formula: c.formula, sources: c.sources, sql: "", join_path: [], rows: u.size,
        confidence: null, tags: c.tags, selected: s.selection.includes(c.id), order: 0, note: "", why: c.why, how: c.how };
      if (c.id === "link_health") {
        const rates = c.sources.filter((i) => s.checks[i]).map((i) => 1 - s.checks[i].orphan_rate);
        w.value = rates.length ? rates.reduce((a, b) => a + b, 0) / rates.length : null;
        w.confidence = Math.min(...c.sources.map((i) => linkById.get(i)!.score));
      } else {
        const p = pathFor(c.sources); w.join_path = p.path; w.confidence = p.conf;
        try {
          if (c.kind === "kpi") { const v = runScalar(u, c.spec); w.value = v !== null && Number.isFinite(v) ? v : null; }
          else w.data = runSeries(u, c.spec).filter((x) => Number.isFinite(x.value));
        } catch (e) { w.note = `not calculated: ${(e as Error).message}`; w.selected = false; }
      }
      return w;
    });
    widgets.forEach((w, i) => { const k = s.selection.indexOf(w.id); w.order = k >= 0 ? k : 100 + i; });
    let drivers = null;
    try { const rows = driverRows(u, s.main); if (rows.length) drivers = segmentContribution(rows, 3); } catch { drivers = null; }
    const reached = [plan.root, ...plan.steps.map((x) => x.parent_table)];
    return { widgets, plan, drivers, warnings, unifiedInfo: { rows: u.size, columns: reached.reduce((a, t) => a + by[t].columns.length, 0) }, done: [...s.done, "kpi"],
      trace: event(s, "kpi", started, `${widgets.length} numbers calculated over ${u.size.toLocaleString("en-US")} rows`, { widgets_computed: widgets.filter((w) => !w.note).length, unified_rows: u.size }) };
  });

  const insight = worker("insight", async (s, started) => {
    const nAcc = s.links.filter((l) => s.status[l.id] === "accepted" && l.origin === "scored").length;
    const nRev = Object.values(s.status).filter((x) => x === "review").length;
    const rowsTotal = s.tables.reduce((a, t) => a + t.rows.length, 0);
    const facts = buildFacts(s.widgets, s.tables.length, rowsTotal, nAcc, nRev, s.drivers, s.main.title);
    let text = templateNarrative(facts), source = "template", provider: string | null = null, model: string | null = null, details: Record<string, unknown> = {};
    const allowed = facts.map((f) => f.value);
    if (deps.llm && !s.llmDown) {
      try {
        const reply = await narrativeWithLlm(deps.llm, s.input.goal ?? "", s.input.persona, factsForPrompt(facts));
        const rep = checkGrounding(reply.text, allowed, TH.grounding.ignore_small_int_max);
        if (rep.fraction >= 1 && reply.text.trim()) { text = reply.text.trim(); source = "llm"; provider = reply.provider; model = reply.model; }
        else details = { rejected_ai_text: `${rep.ungrounded.length} number(s) were not in your data: ${rep.ungrounded.slice(0, 4).join(", ")}` };
      } catch (e) { details = { fallback: `AI helper unavailable: ${(e as Error).message.slice(0, 120)}` }; }
    }
    const final = checkGrounding(text, allowed, TH.grounding.ignore_small_int_max);
    return { narrative: { text, source, provider, model, grounded_fraction: final.fraction, ungrounded: final.ungrounded, facts: facts.map((f) => ({ id: f.id, label: f.label, value: f.value })) }, done: [...s.done, "insight"],
      trace: event(s, "insight", started, `summary via ${source}; ${final.grounded}/${final.total} numbers checked`, details) };
  });

  const g = new StateGraph(State).addNode("supervisor", supervisor);
  const workers = { ingest, relationships, requirements, kpi, insight };
  for (const [name, fn] of Object.entries(workers)) { g.addNode(name, fn as never); g.addEdge(name as never, "supervisor" as never); }
  g.addEdge(START, "supervisor" as never);
  g.addConditionalEdges("supervisor" as never, (s: S) => s.next as never, { ...Object.fromEntries(AGENTS.map((a) => [a, a])), end: END } as never);
  const final = (await g.compile().invoke({ input, done: [], next: "", error: null, trace: [], warnings: (input.notes ?? []).map((n) => `Upload: ${n}`), t0, llmDown: false } as never, { recursionLimit: 40 })) as S;

  if (final.error) throw new AnalysisError(final.error);
  const tables = final.tables.map((t) => ({ name: t.name, source: t.source, kind: t.kind, n_rows: t.rows.length, columns: Object.values(final.profiles[t.name].columns) }));
  const links = final.links.map((l) => { const c = final.checks[l.id]; return { ...l, type: l.type, status: final.status[l.id], decision: input.decisions?.[l.id] ?? null, check: c ? { n_child: c.n_child, n_matched: c.n_matched, orphan_rate: c.orphan_rate, fanout_ratio: c.fanout_ratio, ok: c.ok, reasons: c.reasons } : null }; });
  const plan = final.plan, rowsTotal = final.tables.reduce((a, t) => a + t.rows.length, 0);
  const widgets = [...final.widgets].sort((a, b) => a.order - b.order) as Widget[];
  const runId = (await sha(JSON.stringify([input.files.map((f) => [f.name, f.data.length]), input.goal, input.persona, Object.entries(input.decisions ?? {}).sort()]))).slice(0, 12);
  const narrative = final.narrative;
  const timings: Record<string, number> = {};
  for (const e of final.trace) if (e.agent !== "supervisor") timings[e.agent] = e.duration_ms;
  timings.total = +(now() - t0).toFixed(2);
  return {
    run_id: runId, runtime: "browser", orchestrator: "langgraph-js", generated_at: new Date().toISOString().slice(0, 19), goal: input.goal ?? "", persona: input.persona as AnalysisResult["persona"], rows_total: rowsTotal,
    tables, links: links as AnalysisResult["links"], unified: { root: plan.root, steps: plan.steps, rows: final.unifiedInfo.rows, columns: final.unifiedInfo.columns, unreached: plan.unreached, sql: "" }, widgets, narrative,
    report_markdown: reportMarkdown(input.goal ?? "", input.persona, tables, links, widgets as never, narrative.text, final.warnings, runId), trace: final.trace, thresholds: TH as AnalysisResult["thresholds"], warnings: final.warnings,
    timings_ms: timings, requirements_source: final.reqSource, requirements_rationale: final.reqWhy,
  };
}
export { fmt };
