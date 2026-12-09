import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "N/A";
  return Number(v).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function provenanceTone(p?: string | null): "ok" | "warn" | "info" | "crit" {
  const s = (p || "").toUpperCase();
  if (s.includes("MEASURED")) return "ok";
  if (s.includes("DERIVED")) return "info";
  if (s.includes("SYNTHETIC") || s.includes("PROXY")) return "warn";
  return "crit";
}

export function evidenceTone(s?: string | null): "ok" | "warn" | "info" | "crit" {
  switch ((s || "").toUpperCase()) {
    case "SUPPORTED":
      return "ok";
    case "SUPPORTED_WITH_LIMITATIONS":
      return "info";
    case "FURTHER_INVESTIGATION_REQUIRED":
      return "warn";
    case "INSUFFICIENT_EVIDENCE":
    case "MODEL_NOT_APPLICABLE":
      return "crit";
    default:
      return "info";
  }
}

