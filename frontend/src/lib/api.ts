export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("aegis_token");
}

export async function apiFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers || {});
  const tok = getToken();
  if (tok && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${tok}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const raw = await resp.text();
      if (raw) {
        try {
          const err = JSON.parse(raw);
          msg = err?.detail || JSON.stringify(err);
        } catch {
          const trimmed = raw.trim();
          if (resp.status >= 500 && trimmed === "Internal Server Error") {
            msg = "Backend API unreachable on http://127.0.0.1:8000 (start uvicorn backend.app.main:app --port 8000)";
          } else {
            msg = `HTTP ${resp.status}: ${trimmed.slice(0, 300)}`;
          }
        }
      }
    } catch {
      // Keep status fallback if response stream cannot be read.
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export function apiDownloadUrl(downloadPath: string): string {
  const tok = getToken();
  const sep = downloadPath.includes("?") ? "&" : "?";
  return `${API_BASE}${downloadPath}${tok ? `${sep}token=${encodeURIComponent(tok)}` : ""}`;
}

