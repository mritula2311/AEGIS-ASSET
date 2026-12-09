import type { Metadata } from "next";
import "./globals.css";
import { AegisProviders } from "@/lib/store";
import { AppShell } from "@/components/layout/AppShell";

export const metadata: Metadata = {
  title: "AEGIS Asset Intelligence | Agentic Engineering & Asset Reliability Platform",
  description: "Industrial PV, Thermal, ML/DL, LangGraph & AEGMO Engineering Decision-Support Platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="min-h-screen antialiased">
        <AegisProviders>
          <AppShell>{children}</AppShell>
        </AegisProviders>
      </body>
    </html>
  );
}

