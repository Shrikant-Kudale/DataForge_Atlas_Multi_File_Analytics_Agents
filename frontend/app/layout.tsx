import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Providers } from "@/components/Providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "DataForge: combine your files, see what they say",
  description: "Combine CSV, JSON, XML and text files, see how they connect, and get a dashboard and a short report in seconds. Your data stays on your device.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body><Providers>{children}</Providers></body>
    </html>
  );
}
