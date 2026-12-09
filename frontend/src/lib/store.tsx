"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { apiFetch } from "./api";

export interface GlobalContextValue {
  datasetId: string;
  setDatasetId: (id: string) => void;
  assetId: string;
  setAssetId: (id: string) => void;
  dateStart: string;
  setDateStart: (d: string) => void;
  dateEnd: string;
  setDateEnd: (d: string) => void;
  theme: "dark" | "light";
  toggleTheme: () => void;
  user: { username: string; display_name: string; role: string; authenticated: boolean };
  loginWithCredentials: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

const GlobalContext = createContext<GlobalContextValue | null>(null);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
  },
});

export function AegisProviders({ children }: { children: React.ReactNode }) {
  const [datasetId, setDatasetId] = useState("zenodo_17775544");
  const [assetId, setAssetId] = useState("All Assets");
  const [dateStart, setDateStart] = useState("");
  const [dateEnd, setDateEnd] = useState("");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [user, setUser] = useState({
    username: "anonymous_viewer",
    display_name: "Viewer Session",
    role: "Viewer",
    authenticated: false,
  });

  useEffect(() => {
    const savedTheme = (typeof window !== "undefined" && window.localStorage.getItem("aegis_theme")) as "dark" | "light" | null;
    if (savedTheme) setTheme(savedTheme);
    apiFetch("/api/v1/auth/me")
      .then((u) => setUser(u))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    window.localStorage.setItem("aegis_theme", theme);
  }, [theme]);

  const toggleTheme = () => setTheme((prev) => (prev === "dark" ? "light" : "dark"));

  const loginWithCredentials = async (username: string, password: string) => {
    const res = await apiFetch<{ access_token: string; username: string; display_name: string; role: string }>(
      "/api/v1/auth/login",
      { method: "POST", body: JSON.stringify({ username, password }) }
    );
    window.localStorage.setItem("aegis_token", res.access_token);
    setUser({ username: res.username, display_name: res.display_name, role: res.role, authenticated: true });
  };

  const logout = () => {
    window.localStorage.removeItem("aegis_token");
    setUser({ username: "anonymous_viewer", display_name: "Viewer Session", role: "Viewer", authenticated: false });
  };

  return (
    <QueryClientProvider client={queryClient}>
      <GlobalContext.Provider
        value={{
          datasetId,
          setDatasetId: (id) => {
            setDatasetId(id);
            setAssetId("All Assets");
            setDateStart("");
            setDateEnd("");
          },
          assetId,
          setAssetId,
          dateStart,
          setDateStart,
          dateEnd,
          setDateEnd,
          theme,
          toggleTheme,
          user,
          loginWithCredentials,
          logout,
        }}
      >
        {children}
      </GlobalContext.Provider>
    </QueryClientProvider>
  );
}

export function useAegisGlobal() {
  const ctx = useContext(GlobalContext);
  if (!ctx) throw new Error("useAegisGlobal must be used inside AegisProviders");
  return ctx;
}

