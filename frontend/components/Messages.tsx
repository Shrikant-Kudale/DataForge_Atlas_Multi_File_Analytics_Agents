"use client";
import { useAtlas } from "@/lib/store";

export function Messages() {
  const { error, notice, clearMessages } = useAtlas();
  if (!error && !notice) return null;
  return (
    <div role={error ? "alert" : "status"} className={`mb-6 flex items-start justify-between gap-4 rounded-2xl border-2 px-5 py-4 ${error ? "border-coral bg-coral-soft text-coral-ink" : "border-sun bg-sun-soft text-sun-ink"}`}>
      <p className="font-semibold">{error ?? notice}</p>
      <button className="shrink-0 text-sm font-bold underline" onClick={clearMessages}>Dismiss</button>
    </div>
  );
}
