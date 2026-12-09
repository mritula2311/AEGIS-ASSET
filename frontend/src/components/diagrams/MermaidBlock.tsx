"use client";

import React, { useEffect, useId, useState } from "react";
import mermaid from "mermaid";

export function MermaidBlock({ code }: { code: string }) {
  const id = useId().replace(/:/g, "_");
  const [svg, setSvg] = useState<string>("");

  useEffect(() => {
    if (!code) return;
    mermaid.initialize({ startOnLoad: false, theme: "dark", securityLevel: "loose" });
    mermaid
      .render(`mmd_${id}`, code)
      .then((res) => setSvg(res.svg))
      .catch(() => setSvg(""));
  }, [code, id]);

  if (!svg) {
    return <pre className="aegis-elevated overflow-x-auto p-3 font-mono text-xs text-slate-300">{code}</pre>;
  }
  return <div className="aegis-elevated overflow-x-auto p-3" dangerouslySetInnerHTML={{ __html: svg }} />;
}

