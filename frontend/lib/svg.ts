/** Chart helpers return SVG strings so the page and the downloadable dashboard share one drawing routine. */
import type { Point } from "./types";

export const esc = (s: string) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c] as string));

export function fmt(v: number | null | undefined, unit = ""): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "n/a";
  if (unit === "ratio") return `${(v * 100).toFixed(1)}%`;
  if (unit === "count") return Math.round(v).toLocaleString("en-US");
  const a = Math.abs(v);
  if (a >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `${(v / 1e3).toFixed(1)}K`;
  return v.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

const INK = "#1B2A41", MUTE = "#6B7A90", GRID = "#E7E1D4";

export function barSvg(data: Point[], unit: string, color = "#0FA3A3", w = 560, h = 260): string {
  if (!data.length) return `<svg viewBox="0 0 ${w} 40" role="img"><text x="8" y="24" fill="${MUTE}" font-size="13">Nothing to show yet</text></svg>`;
  const left = 124, right = 74, rowH = Math.min(30, (h - 10) / data.length), max = Math.max(...data.map((d) => d.value), 1e-9);
  const rows = data.map((d, i) => {
    const y = 6 + i * rowH, bw = Math.max(3, ((w - left - right) * Math.max(d.value, 0)) / max);
    return `<text x="${left - 10}" y="${y + rowH * 0.62}" text-anchor="end" font-size="13" fill="${INK}">${esc(d.label.slice(0, 18))}</text>` +
      `<rect x="${left}" y="${y + 3}" width="${bw}" height="${rowH - 9}" rx="6" fill="${color}" opacity="${i === 0 ? 1 : 0.62}"/>` +
      `<text x="${left + bw + 8}" y="${y + rowH * 0.62}" font-size="13" font-weight="600" fill="${INK}">${esc(fmt(d.value, unit))}</text>`;
  }).join("");
  return `<svg viewBox="0 0 ${w} ${Math.max(40, rowH * data.length + 12)}" role="img" xmlns="http://www.w3.org/2000/svg">${rows}</svg>`;
}

export function lineSvg(data: Point[], unit: string, color = "#2D9CDB", w = 780, h = 240): string {
  if (data.length < 2) return `<svg viewBox="0 0 ${w} 40" role="img"><text x="8" y="24" fill="${MUTE}" font-size="13">Not enough months to draw a line</text></svg>`;
  const L = 58, R = 16, T = 14, B = 32, vals = data.map((d) => d.value), lo = Math.min(0, ...vals), hi = Math.max(...vals, lo + 1e-9);
  const x = (i: number) => L + ((w - L - R) * i) / (data.length - 1), y = (v: number) => T + (h - T - B) * (1 - (v - lo) / (hi - lo));
  const pts = data.map((d, i) => `${x(i).toFixed(1)},${y(d.value).toFixed(1)}`);
  const area = `${x(0)},${y(lo)} ${pts.join(" ")} ${x(data.length - 1)},${y(lo)}`;
  const ticks = [0, 0.5, 1].map((t) => { const v = lo + (hi - lo) * t; return `<line x1="${L}" x2="${w - R}" y1="${y(v)}" y2="${y(v)}" stroke="${GRID}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="${MUTE}">${esc(fmt(v, unit))}</text>`; }).join("");
  const step = Math.ceil(data.length / 8);
  const labels = data.map((d, i) => (i % step === 0 || i === data.length - 1) ? `<text x="${x(i)}" y="${h - 10}" text-anchor="middle" font-size="11" fill="${MUTE}">${esc(d.label.slice(2))}</text>` : "").join("");
  const last = data[data.length - 1];
  return `<svg viewBox="0 0 ${w} ${h}" role="img" xmlns="http://www.w3.org/2000/svg">${ticks}<polygon points="${area}" fill="${color}" opacity="0.12"/><polyline fill="none" stroke="${color}" stroke-width="3" stroke-linejoin="round" points="${pts.join(" ")}"/>` +
    `<circle cx="${x(data.length - 1)}" cy="${y(last.value)}" r="6" fill="#FFB627" stroke="${INK}" stroke-width="2"/>${labels}</svg>`;
}

export const tableRows = (data: Point[], unit: string) => data.map((d) => `<tr><td>${esc(d.label)}</td><td style="text-align:right;font-weight:600">${esc(fmt(d.value, unit))}</td></tr>`).join("");
