"use client";
import type { ReactNode } from "react";
import { AtlasProvider } from "@/lib/store";
import { Shell } from "./Shell";

export function Providers({ children }: { children: ReactNode }) {
  return <AtlasProvider><Shell>{children}</Shell></AtlasProvider>;
}
