"use client";

import React, { useEffect, useRef } from "react";
import { MapPinOff } from "lucide-react";

export interface MapAssetItem {
  asset_id: string;
  asset_name: string;
  asset_type: string;
  risk_tier?: string;
  latitude?: number | null;
  longitude?: number | null;
}

export function FleetMap({
  assets,
  coordinatesAvailable,
  locationNotice,
  onSelectAsset,
}: {
  assets: MapAssetItem[];
  coordinatesAvailable: boolean;
  locationNotice: string;
  onSelectAsset?: (assetId: string) => void;
}) {
  const mapRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<any>(null);

  const geoAssets = assets.filter((a) => typeof a.latitude === "number" && typeof a.longitude === "number");

  useEffect(() => {
    if (!coordinatesAvailable || geoAssets.length === 0 || !mapRef.current) return;
    let cancelled = false;
    import("leaflet").then((L) => {
      if (cancelled || !mapRef.current) return;
      if (instRef.current) {
        instRef.current.remove();
      }
      const map = L.map(mapRef.current).setView([geoAssets[0].latitude!, geoAssets[0].longitude!], 11);
      instRef.current = map;

      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(map);

      geoAssets.forEach((a) => {
        const marker = L.circleMarker([a.latitude!, a.longitude!], {
          radius: 8,
          color: "#0047AB",
          fillColor: "#82C8E5",
          fillOpacity: 0.85,
        }).addTo(map);
        marker.bindPopup(`<b>${a.asset_id}</b><br/>${a.asset_name}<br/>Type: ${a.asset_type}`);
        marker.on("click", () => onSelectAsset?.(a.asset_id));
      });
    });

    return () => {
      cancelled = true;
      instRef.current?.remove();
      instRef.current = null;
    };
  }, [coordinatesAvailable, geoAssets, onSelectAsset]);

  if (!coordinatesAvailable || geoAssets.length === 0) {
    return (
      <div className="aegis-card flex h-72 flex-col items-center justify-center gap-2 border-dashed p-6 text-center">
        <MapPinOff className="h-9 w-9 text-amber-400" />
        <div className="font-display text-sm font-bold text-slate-200">Verified Geographical Coordinates Unavailable</div>
        <p className="max-w-lg text-xs text-[#6D8196] dark:text-[#9EB0C2]">{locationNotice}</p>
        <div className="mt-1 rounded bg-slate-800/70 px-3 py-1 text-[11px] text-[#82C8E5]">
          Leaflet MapLibre layer active & ready — markers render automatically when approved datasets supply `latitude` & `longitude` metadata.
        </div>
      </div>
    );
  }

  return <div ref={mapRef} className="aegis-card h-72 w-full overflow-hidden" />;
}

