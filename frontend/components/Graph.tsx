"use client";
import { useMemo } from "react";
import type { AnalysisResult, LinkInfo } from "@/lib/types";
import { accent } from "@/lib/theme";
import { niceTable } from "@/lib/words";

const STATUS_COLOR = { accepted: "#3DBE7A", review: "#FFB627", rejected: "#CBD5E1" } as const;

export function ConnectionMap({ result, selected, onSelect, height = 400 }: { result: AnalysisResult; selected?: string | null; onSelect?: (id: string) => void; height?: number }) {
  const W = 780, H = height;
  const nodes = useMemo(() => {
    const t = result.tables, cx = W / 2, cy = H / 2, rx = W * 0.34, ry = H * 0.33, maxRows = Math.max(...t.map((x) => x.n_rows), 1);
    return t.map((tb, i) => {
      const a = (2 * Math.PI * i) / t.length - Math.PI / 2 + 0.3;
      return { ...tb, i, x: cx + rx * Math.cos(a), y: cy + ry * Math.sin(a), r: 26 + 18 * Math.sqrt(tb.n_rows / maxRows) };
    });
  }, [result.tables, H]);
  const pos = Object.fromEntries(nodes.map((n) => [n.name, n]));
  const links = result.links.filter((l) => pos[l.child_table] && pos[l.parent_table] && l.status !== "rejected");
  const geom = (l: LinkInfo) => {
    const a = pos[l.child_table], b = pos[l.parent_table], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
    const sx = a.x + (dx / d) * a.r, sy = a.y + (dy / d) * a.r, ex = b.x - (dx / d) * (b.r + 6), ey = b.y - (dy / d) * (b.r + 6);
    const mx = (sx + ex) / 2 + dy * 0.1, my = (sy + ey) / 2 - dx * 0.1;
    return { d: `M${sx},${sy} Q${mx},${my} ${ex},${ey}` };
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Map of your files and how they connect">
      <defs>
        <marker id="arrow-ok" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#3DBE7A" /></marker>
        <marker id="arrow-review" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#E09A00" /></marker>
      </defs>
      {links.map((l, i) => {
        const sel = selected === l.id, ok = l.status === "accepted";
        return (
          <g key={l.id} className="cursor-pointer" onClick={() => onSelect?.(l.id)}>
            <path d={geom(l).d} fill="none" stroke="transparent" strokeWidth="18" />
            <path d={geom(l).d} fill="none" stroke={ok ? STATUS_COLOR.accepted : "#E09A00"} strokeWidth={sel ? 6 : 3.5} strokeDasharray={ok ? undefined : "8 6"} strokeLinecap="round" markerEnd={ok ? "url(#arrow-ok)" : "url(#arrow-review)"}
              pathLength={ok ? 1 : undefined} style={ok ? { strokeDasharray: 1, animation: `draw .9s ${0.06 * i}s ease-out both` } : undefined} />
          </g>
        );
      })}
      {nodes.map((n) => {
        const a = accent(n.i), isRoot = n.name === result.unified?.root;
        return (
          <g key={n.name} transform={`translate(${n.x},${n.y})`}>
            <circle r={n.r + 5} fill="none" stroke={isRoot ? "#FFB627" : "transparent"} strokeWidth="4" strokeDasharray="2 6" strokeLinecap="round" />
            <circle r={n.r} fill={a.solid} />
            <text textAnchor="middle" y="5" fontSize="13" fontWeight="800" fill="#fff">{n.n_rows >= 1000 ? `${(n.n_rows / 1000).toFixed(1)}k` : n.n_rows}</text>
            <text y={n.r + 20} textAnchor="middle" fontSize="14" fontWeight="700" fill="#1B2A41">{niceTable(n.name).slice(0, 22)}</text>
          </g>
        );
      })}
    </svg>
  );
}

export function MapLegend() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-mute">
      <li><span className="mr-1.5 inline-block h-1 w-6 rounded bg-leaf align-middle" />connected automatically</li>
      <li><span className="mr-1.5 inline-block h-0 w-6 border-t-4 border-dashed border-sun align-middle" />needs your OK</li>
      <li><span className="mr-1.5 inline-block h-3 w-3 rounded-full bg-sun align-middle" />main table</li>
      <li>bigger circle = more rows</li>
    </ul>
  );
}
