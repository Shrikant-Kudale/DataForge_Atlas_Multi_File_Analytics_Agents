"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useAtlas } from "@/lib/store";
import { ProgressModal } from "./Progress";

const MAIN = [
  { href: "/", label: "Start" },
  { href: "/dashboard/", label: "Dashboard" },
  { href: "/connections/", label: "How files connect" },
  { href: "/data/", label: "Your data" },
];
const MORE = [
  { href: "/proof/", label: "How we checked it", hint: "Accuracy tests and a stress test you can run" },
  { href: "/behind/", label: "Behind the scenes", hint: "What each helper did, step by step" },
  { href: "/system/", label: "System check", hint: "Is the AI helper connected?" },
];

function Logo() {
  return (
    <Link href="/" className="flex items-center gap-2.5" aria-label="DataForge home">
      <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden><circle cx="17" cy="17" r="15" fill="#0FA3A3" /><circle cx="12" cy="13" r="4.5" fill="#FFB627" /><circle cx="22" cy="21" r="4.5" fill="#FF6B5A" /><path d="M12 13 L22 21" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" /></svg>
      <span className="text-xl font-extrabold tracking-tight text-navy">DataForge</span>
    </Link>
  );
}

export function AiChip() {
  const { ai, diag } = useAtlas();
  const name = diag?.llm.providers.find((p) => p.active && (!p.needs_key || p.has_key))?.name;
  if (ai === "checking") return <span className="chip bg-line text-mute">Checking AI helper…</span>;
  if (ai === "ready") return <Link href="/system/" className="chip bg-leaf-soft text-leaf-ink hover:shadow-soft">● AI helper ready{name ? ` (${name})` : ""}</Link>;
  return <Link href="/system/" className="chip bg-sun-soft text-sun-ink hover:shadow-soft" title="The app still works. Summaries are written automatically.">● AI helper not connected</Link>;
}

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname() ?? "/";
  const here = (h: string) => (h === "/" ? path === "/" : path.startsWith(h.replace(/\/$/, "")));
  const inMore = MORE.some((m) => here(m.href));
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [path]);
  return (
    <div className="min-h-screen">
      <header className="no-print sticky top-0 z-30 border-b-2 border-line bg-cream/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 md:px-6">
          <Logo />
          <nav className="order-3 -mx-1 flex w-full items-center gap-1 overflow-x-auto md:order-none md:w-auto" aria-label="Main">
            {MAIN.map((n) => (
              <Link key={n.href} href={n.href} className={`whitespace-nowrap rounded-full px-4 py-2 text-[15px] font-bold transition ${here(n.href) ? "bg-navy text-white" : "text-navy hover:bg-line"}`}>{n.label}</Link>
            ))}
            <div className="relative">
              <button aria-expanded={open} aria-haspopup="menu" onClick={() => setOpen((o) => !o)} className={`whitespace-nowrap rounded-full px-4 py-2 text-[15px] font-bold transition ${inMore ? "bg-navy text-white" : "text-navy hover:bg-line"}`}>More ▾</button>
              {open && (
                <div role="menu" className="absolute left-0 top-full z-40 mt-2 w-72 animate-pop rounded-2xl border-2 border-line bg-paper p-2 shadow-pop">
                  {MORE.map((m) => (
                    <Link key={m.href} role="menuitem" href={m.href} className="block rounded-xl px-3 py-2 hover:bg-cream"><span className="block font-bold text-navy">{m.label}</span><span className="block text-sm text-mute">{m.hint}</span></Link>
                  ))}
                </div>
              )}
            </div>
          </nav>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <span className="chip bg-teal-soft text-teal-ink" title="Your files are analysed inside this browser tab and are not uploaded.">🔒 Private: runs on your device</span>
            <AiChip />
          </div>
        </div>
      </header>
      <main key={path} className="mx-auto max-w-6xl animate-rise px-4 py-8 md:px-6 md:py-10">{children}</main>
      <ProgressModal />
    </div>
  );
}
