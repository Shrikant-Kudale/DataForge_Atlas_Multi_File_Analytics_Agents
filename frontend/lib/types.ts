export type Persona = "executive" | "operations" | "finance" | "analyst";
export type Band = "accept" | "review" | "reject";
export type LinkStatus = "accepted" | "review" | "rejected";

export interface ColumnInfo { name: string; dtype: string; role: string; null_rate: number; n_distinct: number; unique_ratio: number; minimum: unknown; maximum: unknown; samples: string[]; pii: boolean; bad_values: number }
export interface TableInfo { name: string; source: string; kind: string; n_rows: number; columns: ColumnInfo[] }
export interface JoinCheck { n_child: number; n_matched: number; orphan_rate: number; fanout_ratio: number; ok: boolean; reasons: string[] }
export interface LinkInfo {
  id: string; child_table: string; child_col: string; parent_table: string; parent_col: string;
  name: number; containment: number; overlap: number; card: number; type: number; score: number;
  band: Band; origin: "scored" | "structural"; ambiguous: boolean; reason: string; status: LinkStatus; decision: string | null; check: JoinCheck | null;
}
export interface Point { label: string; value: number }
export interface Widget {
  id: string; kind: "kpi" | "bar" | "line"; title: string; unit: string; size: string; value: number | null; data: Point[];
  formula: string; sources: string[]; sql: string; join_path: string[]; rows: number; confidence: number | null; tags: string[]; selected: boolean; order: number; note: string; why?: string; how?: string;
}
export interface Fact { id: string; label: string; value: number }
export interface Narrative { text: string; source: "llm" | "template"; provider: string | null; model: string | null; grounded_fraction: number; ungrounded: string[]; facts: Fact[] }
export interface TraceEvent { agent: string; status: string; started_ms: number; duration_ms: number; summary: string; details: Record<string, unknown> }
export interface Unified { root: string; steps: { child_table: string; child_col: string; parent_table: string; parent_col: string }[]; rows: number; columns: number; unreached: string[]; sql: string }
export interface Progress { agent: string; label: string; phase: "start" | "done"; summary: string; ms: number; step: number; steps: number }
export interface Thresholds {
  scoring: { w_name: number; w_overlap: number; w_card: number; w_type: number; accept: number; review: number; min_child_distinct: number; unique_key_ratio: number; sample_distinct_cap: number; one_to_one_min_name: number };
  validation: { max_fanout: number; max_orphan: number };
  grounding: { ignore_small_int_max: number }; kpi: { max_kpis: number; top_n: number }; personas: Record<string, Record<string, number>>;
}
export interface AnalysisResult {
  run_id: string; runtime: string; orchestrator: string; generated_at: string; goal: string; persona: Persona; rows_total: number;
  tables: TableInfo[]; links: LinkInfo[]; unified: Unified | null; widgets: Widget[]; narrative: Narrative; report_markdown: string; trace: TraceEvent[];
  thresholds: Thresholds; warnings: string[]; timings_ms: Record<string, number>; requirements_source: string; requirements_rationale: string; is_snapshot?: boolean;
}
export interface ProviderInfo { name: string; model: string; needs_key: boolean; has_key: boolean; env_key: string; active: boolean; position: number | null; key_hint?: string | null }
export interface ProbeResult { provider: string; model: string; ok: boolean; latency_ms: number; detail: string }
export interface Diagnostics { status: string; runtime: string; hosted?: boolean; engine?: string; llm: { enabled: boolean; providers: ProviderInfo[] }; probe?: { tested: boolean; results: ProbeResult[]; any_ok?: boolean } }
export type AiState = "checking" | "ready" | "off";

export interface Stat { mean: number; std: number; ci95: [number, number] }
export interface MethodResult { precision: Stat; recall: Stat; f1: Stat; micro: { tp: number; fp: number; fn: number }; n_datasets: number; tau_tuned_on_train?: number }
export interface EvalBundle {
  baselines: Record<string, MethodResult | any>; ablations: Record<string, any>;
  latency: { hardware: Record<string, string | number>; sizes: { n_orders: number; rows_total: number; repeats: number; stages: Record<string, { p50_ms: number; p95_ms: number }> }[] };
  grounding: { narratives: number; false_positive_narratives: number; single_number_corruptions: number; caught: number; detection_rate: number; note: string };
  threshold_sensitivity: { chosen_accept: number; chosen_review: number; rows: { tau: number; precision: number; recall: number; f1: number }[] };
  threshold_selection: { accept: number; review: number; accept_train_f1: number; gold_score_p5: number };
}
