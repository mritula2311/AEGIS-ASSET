"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { apiFetch } from "./api";

export interface GlobalContextValue {
  datasetId: string;
  setDatasetId: (id: string) => void;
  assetCategory: string;
  setAssetCategory: (cat: string) => void;
  assetId: string;
  setAssetId: (id: string) => void;
  siteFilter: string;
  setSiteFilter: (s: string) => void;
  provenanceFilter: string;
  setProvenanceFilter: (p: string) => void;
  dateStart: string;
  setDateStart: (d: string) => void;
  dateEnd: string;
  setDateEnd: (d: string) => void;
  theme: "dark" | "light";
  toggleTheme: () => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  impactingDrawerOpen: boolean;
  setImpactingDrawerOpen: (open: boolean) => void;
  impactingTarget: string;
  openImpactingDrawer: (target?: string) => void;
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
  const [assetCategory, setAssetCategory] = useState("ALL");
  const [assetId, setAssetId] = useState("All Assets");
  const [siteFilter, setSiteFilter] = useState("ALL");
  const [provenanceFilter, setProvenanceFilter] = useState("ALL");
  const [dateStart, setDateStart] = useState("");
  const [dateEnd, setDateEnd] = useState("");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [impactingDrawerOpen, setImpactingDrawerOpen] = useState(false);
  const [impactingTarget, setImpactingTarget] = useState("derating");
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
  const toggleSidebar = () => setSidebarCollapsed((prev) => !prev);
  const openImpactingDrawer = (target?: string) => {
    if (target) setImpactingTarget(target);
    setImpactingDrawerOpen(true);
  };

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
            if (id === "transformer_etth2") setAssetCategory("POWER_TRANSFORMER");
            else if (id === "bess_nasa_22964185") setAssetCategory("BESS");
            else if (id === "zenodo_17775544" || id === "synthetic_pv_benchmark") setAssetCategory("PV_INVERTER");
          },
          assetCategory,
          setAssetCategory: (cat) => {
            setAssetCategory(cat);
            setAssetId("All Assets");
            if (cat === "POWER_TRANSFORMER") setDatasetId("transformer_etth2");
            else if (cat === "BESS") setDatasetId("bess_nasa_22964185");
            else if (cat === "PV_INVERTER" && (datasetId === "transformer_etth2" || datasetId === "bess_nasa_22964185")) {
              setDatasetId("zenodo_17775544");
            }
          },
          assetId,
          setAssetId,
          siteFilter,
          setSiteFilter,
          provenanceFilter,
          setProvenanceFilter,
          dateStart,
          setDateStart,
          dateEnd,
          setDateEnd,
          theme,
          toggleTheme,
          sidebarCollapsed,
          toggleSidebar,
          impactingDrawerOpen,
          setImpactingDrawerOpen,
          impactingTarget,
          openImpactingDrawer,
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
