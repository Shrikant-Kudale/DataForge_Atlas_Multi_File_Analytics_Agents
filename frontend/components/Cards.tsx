"use client";
import type { Widget } from "@/lib/types";
import { accent, iconFor } from "@/lib/theme";
import { barSvg, fmt, lineSvg, tableRows } from "@/lib/svg";

const trust = (c: number | null) => (c === null ? null : c >= 0.85 ? { label: "High", cls: "bg-leaf-soft text-leaf-ink" } : c >= 0.7 ? { label: "Medium", cls: "bg-sun-soft text-sun-ink" } : { label: "Check it", cls: "bg-coral-soft text-coral-ink" });

function Explain({ w }: { w: Widget }) {
  const t = trust(w.confidence);
  return (
    <details className="mt-3 text-sm text-mute">
      <summary className="cursor-pointer select-none font-bold text-navy/70 hover:text-navy">How this is worked out</summary>
      <div className="mt-2 space-y-1.5">
        <p>{w.how}</p>
        <p>Uses: {w.sources.map((s) => s.replace(".", " · ")).join(", ") || "your connection checks"}.</p>
        {w.join_path.length > 0 && <p>It relies on these connections: {w.join_path.join("; ")}.</p>}
        {t && <p>How sure we are the files line up for this number: <span className={`chip ml-1 ${t.cls}`}>{t.label}</span></p>}
      </div>
    </details>
  );
}

export function KpiCard({ w, title, index, big = false }: { w: Widget; title?: string; index: number; big?: boolean }) {
  const a = accent(index);
  return (
    <section className={`rounded-card border-2 p-5 shadow-soft ${big ? "md:col-span-2" : ""}`} style={{ background: a.soft, borderColor: a.solid }}>
      <div className="flex items-center gap-3">
        <span className="grid h-10 w-10 place-items-center rounded-xl text-xl" style={{ background: a.solid }} aria-hidden>{iconFor(w.tags, w.kind)}</span>
        <h3 className="font-bold text-navy">{title ?? w.title}</h3>
      </div>
      <p className={`mt-3 font-extrabold leading-none ${big ? "text-6xl" : "text-5xl"}`} style={{ color: a.ink }}>{w.id === "link_health" ? fmt(w.value, "ratio") : fmt(w.value, w.unit)}</p>
      <p className="mt-3 text-[15px] text-navy/80">{w.why}</p>
      <Explain w={w} />
    </section>
  );
}

export function ChartCard({ w, title, kind, index }: { w: Widget; title?: string; kind?: "bar" | "line" | "table"; index: number }) {
  const a = accent(index), k = kind ?? (w.kind === "line" ? "line" : "bar");
  return (
    <section className={`card p-5 ${w.kind === "line" ? "md:col-span-2" : ""}`}>
      <div className="mb-2 flex items-center gap-3">
        <span className="grid h-10 w-10 place-items-center rounded-xl text-xl" style={{ background: a.soft }} aria-hidden>{iconFor(w.tags, w.kind)}</span>
        <h3 className="font-bold text-navy">{title ?? w.title}</h3>
      </div>
      {k === "table" ? <table className="w-full text-[15px]"><tbody dangerouslySetInnerHTML={{ __html: tableRows(w.data, w.unit) }} /></table>
        : <div dangerouslySetInnerHTML={{ __html: k === "line" ? lineSvg(w.data, w.unit, a.solid) : barSvg(w.data, w.unit, a.solid) }} />}
      <p className="mt-2 text-[15px] text-navy/80">{w.why}</p>
      <Explain w={w} />
    </section>
  );
}

export function WidgetView({ w, title, kind, index }: { w: Widget; title?: string; kind?: "bar" | "line" | "table"; index: number }) {
  return w.kind === "kpi" ? <KpiCard w={w} title={title} index={index} /> : <ChartCard w={w} title={title} kind={kind} index={index} />;
}
