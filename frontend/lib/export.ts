import type { AnalysisResult, Widget } from "./types";
import { ACCENTS, accent, iconFor } from "./theme";
import { barSvg, esc, fmt, lineSvg, tableRows } from "./svg";

export interface Customisation { visible: Record<string, boolean>; titles: Record<string, string>; kinds: Record<string, "bar" | "line" | "table">; order: string[] }

export function download(filename: string, content: string, mime: string): void {
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const a = document.createElement("a");
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function visibleWidgets(r: AnalysisResult, c: Customisation): Widget[] {
  const rank = (w: Widget) => { const i = c.order.indexOf(w.id); return i >= 0 ? i : 1000 + w.order; };
  return r.widgets.filter((w) => !w.note && (c.visible[w.id] ?? w.selected)).sort((a, b) => rank(a) - rank(b));
}

export function renderWidgetHtml(w: Widget, c: Customisation, i: number): string {
  const a = accent(i), title = esc(c.titles[w.id] ?? w.title);
  const why = `<p class="why">${esc(w.why ?? "")}</p><details><summary>How this is worked out</summary><p>${esc(w.how ?? "")}</p><p class="mute">Based on: ${esc(w.sources.join(", "))}</p></details>`;
  if (w.kind === "kpi") return `<section class="card" style="background:${a.soft};border-color:${a.solid}"><div class="ic" style="background:${a.solid}">${iconFor(w.tags, w.kind)}</div><h3>${title}</h3><p class="big" style="color:${a.ink}">${esc(w.id === "link_health" ? fmt(w.value, "ratio") : fmt(w.value, w.unit))}</p>${why}</section>`;
  const kind = c.kinds[w.id] ?? (w.kind === "line" ? "line" : "bar");
  const body = kind === "table" ? `<table>${tableRows(w.data, w.unit)}</table>` : kind === "line" ? lineSvg(w.data, w.unit, a.solid) : barSvg(w.data, w.unit, a.solid);
  return `<section class="card ${w.kind === "line" ? "wide" : ""}"><h3>${title}</h3>${body}${why}</section>`;
}

/** One self-contained HTML file: no scripts, no network, prints cleanly to PDF. */
export function buildDashboardHtml(r: AnalysisResult, c: Customisation): string {
  const ws = visibleWidgets(r, c);
  const css = `*{box-sizing:border-box}body{margin:0;background:#FFF8EE;color:#1B2A41;font:16px/1.55 "Avenir Next","Segoe UI",system-ui,sans-serif}main{max-width:1100px;margin:0 auto;padding:36px 20px}` +
    `h1{font-size:32px;margin:0 0 4px}.sub{color:#6B7A90;margin:0 0 22px}.story{background:#1B2A41;color:#fff;padding:20px 24px;border-radius:18px;margin:0 0 22px;font-size:18px}` +
    `.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px}.card{background:#fff;border:2px solid #EFE7D6;border-radius:18px;padding:18px;break-inside:avoid}.wide{grid-column:1/-1}` +
    `.card h3{margin:6px 0 6px;font-size:14px;color:#6B7A90;font-weight:700}.big{font-size:38px;font-weight:800;margin:0;line-height:1.1}.ic{width:38px;height:38px;border-radius:12px;display:grid;place-items:center;font-size:20px}` +
    `.why{margin:8px 0 0;color:#334155;font-size:14px}details{margin-top:8px;font-size:13px;color:#6B7A90}.mute{color:#94A3B8}table{width:100%;border-collapse:collapse}td{padding:5px 0;border-bottom:1px solid #EFE7D6}svg{width:100%;height:auto}footer{margin-top:26px;font-size:13px;color:#6B7A90}`;
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Your dashboard</title><style>${css}</style></head><body><main>` +
    `<h1>${esc(r.goal ? r.goal.slice(0, 90) : "Your dashboard")}</h1><p class="sub">${r.rows_total.toLocaleString("en-US")} rows from ${r.tables.length} tables, built for ${esc(r.persona)}</p>` +
    `<div class="story">${esc(r.narrative.text)}</div><div class="grid">${ws.map((w, i) => renderWidgetHtml(w, c, i)).join("")}</div>` +
    `<footer>Every number is calculated from your files, and the summary is checked against those numbers (${(r.narrative.grounded_fraction * 100).toFixed(0)}% verified). Made with DataForge Atlas.</footer></main></body></html>`;
}
export { ACCENTS };
