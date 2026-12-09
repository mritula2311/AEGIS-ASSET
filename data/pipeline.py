"""17-step canonical data pipeline with reproducible weather-alignment audit, interim/processed/synthetic/manifest storage, and SQLite registration."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import (
    FEATURE_ENGINEERING_VERSION,
    INTERIM_DATA_DIR,
    MANIFESTS_DATA_DIR,
    PROCESSED_DATA_DIR,
    PROVENANCE_DERIVED_MEASURED,
    PROVENANCE_MEASURED_PUBLIC,
    PROVENANCE_MEASURED_SITE,
    PROVENANCE_SYNTHETIC_PROXY,
    PROVENANCE_UNKNOWN,
    RAW_DATA_DIR,
    SYNTHETIC_DATA_DIR,
    SYNTHETIC_FALLBACK_CSV,
    ZENODO_CATALOG,
)
from data.prepare_public_data import acquire_zenodo_record, md5_file
from storage.db import AegisDB, get_db

FEATURE_DERIVATIONS = {
    "ac_power_kw": "pv_power_w / 1000.0 (unit normalization W -> kW)",
    "wind_speed_ms": "wind_speed_kmh / 3.6 where source unit is km/h; direct copy where source unit is m/s",
    "hour_utc": "timestamp.dt.hour (UTC hour of day)",
    "month_utc": "timestamp.dt.month (UTC calendar month)",
    "ac_power_lag_1": "Previous consecutive interval AC power per inverter (lagged, inference-available)",
    "power_ramp_kw": "ac_power_kw - ac_power_lag_1 per inverter",
    "specific_yield_kw_per_m2": "ac_power_kw / rack_area_m2 (when physical rack area metadata exists)",
    "efficiency_pct": "100 * ac_power_kw / dc_power_kw when dc_power_kw > 0.2 kW",
    "estimated_losses_kw": "max(0, dc_power_kw - ac_power_kw) when both DC and AC power are measured",
}

ZENODO_17775544_RACK_AREAS = {"INV-1": 107.1, "INV-2": 95.2, "INV-3": 57.8}


def _detect_quality_events(
    df: pd.DataFrame,
    dataset_id: str,
    signal_cols: list[str],
    expected_step_sec: float | None = None,
) -> list[dict[str, Any]]:
    """Generate structured data-quality events across missingness, spikes, stuck sensors, duplicates, and sampling gaps."""
    events: list[dict[str, Any]] = []
    if df.empty:
        return events

    t_min = str(df["timestamp"].min()) if "timestamp" in df else None
    t_max = str(df["timestamp"].max()) if "timestamp" in df else None

    for inv_id, grp in df.groupby("inverter_id", sort=True):
        g = grp.sort_values("timestamp") if "timestamp" in grp else grp

        if "timestamp" in g and g["timestamp"].notna().any():
            dups = int(g["timestamp"].duplicated().sum())
            if dups > 0:
                events.append(
                    {
                        "asset_id": str(inv_id),
                        "signal_name": "timestamp",
                        "event_type": "DUPLICATE_TIMESTAMP",
                        "severity": "MEDIUM",
                        "count": dups,
                        "details": f"{dups} duplicate timestamps detected for {inv_id}.",
                        "window_start": t_min,
                        "window_end": t_max,
                    }
                )
            diffs = g["timestamp"].diff().dt.total_seconds().dropna()
            if len(diffs):
                med_step = expected_step_sec or float(diffs.median())
                if med_step > 0:
                    gaps = int((diffs > med_step * 3.0).sum())
                    if gaps > 0:
                        events.append(
                            {
                                "asset_id": str(inv_id),
                                "signal_name": "timestamp",
                                "event_type": "IRREGULAR_SAMPLING",
                                "severity": "LOW" if gaps < 20 else "MEDIUM",
                                "count": gaps,
                                "details": f"{gaps} intervals exceeded 3x nominal step ({med_step:.0f}s); max gap {diffs.max():.0f}s.",
                                "window_start": t_min,
                                "window_end": t_max,
                            }
                        )

        for col in signal_cols:
            if col not in g:
                continue
            s = pd.to_numeric(g[col], errors="coerce")
            miss_cnt = int(s.isna().sum())
            if miss_cnt > 0:
                pct = 100.0 * miss_cnt / len(g)
                events.append(
                    {
                        "asset_id": str(inv_id),
                        "signal_name": col,
                        "event_type": "MISSING_DATA",
                        "severity": "HIGH" if pct > 20 else ("MEDIUM" if pct > 5 else "LOW"),
                        "count": miss_cnt,
                        "details": f"{miss_cnt:,} missing readings ({pct:.2f}%).",
                        "window_start": t_min,
                        "window_end": t_max,
                    }
                )

            non_na = s.dropna()
            if len(non_na) < 20:
                continue

            if col in ("ac_power_kw", "irradiance_wm2", "dc_power_kw", "wind_speed_ms"):
                neg_cnt = int((non_na < -0.05).sum())
                if neg_cnt > 0:
                    events.append(
                        {
                            "asset_id": str(inv_id),
                            "signal_name": col,
                            "event_type": "NEGATIVE_VALUE",
                            "severity": "MEDIUM",
                            "count": neg_cnt,
                            "details": f"{neg_cnt} negative readings below -0.05 detected in {col}.",
                            "window_start": t_min,
                            "window_end": t_max,
                        }
                    )

            d1 = non_na.diff().abs().dropna()
            mad = float(np.median(np.abs(d1 - np.median(d1)))) if len(d1) else 0.0
            if mad > 1e-6:
                spikes = int((d1 > max(mad * 12.0, non_na.std() * 3.5)).sum())
                if spikes > 0:
                    events.append(
                        {
                            "asset_id": str(inv_id),
                            "signal_name": col,
                            "event_type": "SPIKE_DETECTED",
                            "severity": "MEDIUM" if spikes > 5 else "LOW",
                            "count": spikes,
                            "details": f"{spikes} abrupt step jumps exceeding robust threshold in {col}.",
                            "window_start": t_min,
                            "window_end": t_max,
                        }
                    )

            if col in ("heatsink_temp_c", "ambient_temp_c", "junction_temp_c", "ac_power_kw"):
                active = non_na[non_na > 0.5] if col == "ac_power_kw" else non_na
                if len(active) >= 12:
                    rstd = active.rolling(8, min_periods=8).std()
                    stuck_windows = int((rstd < 1e-6).sum())
                    if stuck_windows > 0:
                        events.append(
                            {
                                "asset_id": str(inv_id),
                                "signal_name": col,
                                "event_type": "STUCK_SENSOR",
                                "severity": "HIGH" if stuck_windows > 10 else "MEDIUM",
                                "count": stuck_windows,
                                "details": f"{stuck_windows} rolling 8-step windows with zero variance in {col}.",
                                "window_start": t_min,
                                "window_end": t_max,
                            }
                        )

    return events


def investigate_open_meteo_utc_offset(raw_dir: Path, weather_keys: list[str]) -> dict[str, Any]:
    """Reproducibly measure solar-noon offset between Open-Meteo naive timestamps and Solcast explicit UTC."""
    sol_frames = []
    om_frames = []
    om_example = None
    sol_example = None

    for key in weather_keys:
        w = pd.read_csv(raw_dir / key)
        if "period_end" in w.columns and "gti" in w.columns:
            sol_example = sol_example or str(w["period_end"].iloc[0])
            ts = pd.to_datetime(w["period_end"], errors="coerce", utc=True)
            sol_frames.append(pd.DataFrame({"ts": ts, "irr": pd.to_numeric(w["gti"], errors="coerce")}))
        elif "time" in w.columns:
            om_example = om_example or str(w["time"].iloc[0])
            ts = pd.to_datetime(w["time"], errors="coerce")
            irr_col = next(
                (
                    c
                    for c in [
                        "global_tilted_irradiance_instant (W/m²)",
                        "global_tilted_irradiance (W/m²)",
                        "shortwave_radiation (W/m²)",
                    ]
                    if c in w.columns
                ),
                None,
            )
            if irr_col:
                om_frames.append(pd.DataFrame({"ts": ts, "irr": pd.to_numeric(w[irr_col], errors="coerce")}))

    offset_hours = 0.0
    basis_note = "No overlapping Solcast UTC and Open-Meteo files found; zero offset applied."
    overlap_days = 0

    if sol_frames and om_frames:
        sol = pd.concat(sol_frames, ignore_index=True).dropna()
        om = pd.concat(om_frames, ignore_index=True).dropna()
        sol["date"] = sol["ts"].dt.date
        om["date"] = om["ts"].dt.date
        common_dates = sorted(set(sol["date"]).intersection(set(om["date"])))
        overlap_days = len(common_dates)
        if common_dates:
            sol_ov = sol[sol["date"].isin(common_dates)]
            om_ov = om[om["date"].isin(common_dates)]
            sol_peak_h = sol_ov.groupby("date").apply(lambda g: g.loc[g["irr"].idxmax(), "ts"].hour, include_groups=False)
            om_peak_h = om_ov.groupby("date").apply(lambda g: g.loc[g["irr"].idxmax(), "ts"].hour, include_groups=False)
            # Filter clear/high-irradiance days (>400 W/m2) for reliable solar noon detection
            clear_dates = sol_ov.groupby("date")["irr"].max()
            valid = clear_dates[clear_dates > 400].index
            if len(valid):
                deltas = om_peak_h.loc[valid] - sol_peak_h.loc[valid]
                offset_hours = float(round(deltas.median()))
                basis_note = (
                    f"Reproducible solar-noon comparison across {len(valid)} clear overlapping days (>400 W/m2): "
                    f"Open-Meteo naive `time` peak lagged Solcast explicit UTC by median {offset_hours:+.1f} hours."
                )

    return {
        "solcast_original_timestamp_example": sol_example,
        "solcast_original_timezone_basis": "ISO-8601 with explicit +02:00 offset converted to UTC",
        "open_meteo_original_timestamp_example": om_example,
        "open_meteo_original_timezone_basis": "Naive local/shifted timestamp without offset",
        "normalised_timezone": "UTC",
        "alignment_method": "pd.merge_asof nearest timestamp in UTC",
        "resampling_method": "15-second inverter telemetry resampled to 5-minute mean intervals",
        "measured_open_meteo_offset_hours": offset_hours,
        "overlap_days_inspected": overlap_days,
        "join_tolerance_minutes": 45,
        "justification": basis_note,
    }


def _load_zenodo_weather(raw_dir: Path, weather_keys: list[str], alignment_info: dict[str, Any]) -> pd.DataFrame:
    """Load and normalize Solcast (5-min UTC) and Open-Meteo (hourly, corrected using measured offset)."""
    offset_h = float(alignment_info.get("measured_open_meteo_offset_hours", 0.0))
    frames: list[pd.DataFrame] = []
    for key in weather_keys:
        w = pd.read_csv(raw_dir / key)
        if "period_end" in w.columns:
            out = pd.DataFrame()
            out["timestamp"] = pd.to_datetime(w["period_end"], errors="coerce", utc=True)
            out["ambient_temp_c"] = pd.to_numeric(w.get("air_temp"), errors="coerce")
            out["irradiance_wm2"] = pd.to_numeric(w.get("gti", w.get("ghi")), errors="coerce")
            out["irradiance_ghi_wm2"] = pd.to_numeric(w.get("ghi"), errors="coerce")
            out["clearsky_gti_wm2"] = pd.to_numeric(w.get("clearsky_gti"), errors="coerce")
            out["relative_humidity_pct"] = pd.to_numeric(w.get("relative_humidity"), errors="coerce")
            out["wind_speed_ms"] = pd.to_numeric(w.get("wind_speed_10m"), errors="coerce")
            out["cloud_cover_pct"] = pd.to_numeric(w.get("cloud_opacity"), errors="coerce")
            out["weather_resolution_min"] = 5
            frames.append(out)
        elif "time" in w.columns:
            out = pd.DataFrame()
            out["timestamp"] = pd.to_datetime(w["time"], errors="coerce", utc=True) - pd.Timedelta(hours=offset_h)
            out["ambient_temp_c"] = pd.to_numeric(w.get("temperature_2m (°C)", w.get("temperature_2m")), errors="coerce")
            out["irradiance_wm2"] = pd.to_numeric(
                w.get(
                    "global_tilted_irradiance_instant (W/m²)",
                    w.get("global_tilted_irradiance (W/m²)", w.get("shortwave_radiation (W/m²)", w.get("shortwave_radiation"))),
                ),
                errors="coerce",
            )
            out["irradiance_ghi_wm2"] = pd.to_numeric(
                w.get("shortwave_radiation_instant (W/m²)", w.get("shortwave_radiation (W/m²)", w.get("shortwave_radiation"))),
                errors="coerce",
            )
            out["clearsky_gti_wm2"] = np.nan
            out["relative_humidity_pct"] = pd.to_numeric(
                w.get("relative_humidity_2m (%)", w.get("relative_humidity_2m")), errors="coerce"
            )
            wind_kmh = pd.to_numeric(w.get("wind_speed_10m (km/h)", w.get("wind_speed_10m")), errors="coerce")
            out["wind_speed_ms"] = wind_kmh / 3.6
            out["cloud_cover_pct"] = pd.to_numeric(w.get("cloud_cover (%)", w.get("cloud_cover")), errors="coerce")
            out["weather_resolution_min"] = 60
            frames.append(out)

    if not frames:
        return pd.DataFrame()
    wx = pd.concat(frames, ignore_index=True).dropna(subset=["timestamp"])
    wx = wx.sort_values(["timestamp", "weather_resolution_min"]).drop_duplicates("timestamp", keep="first")
    return wx.sort_values("timestamp").reset_index(drop=True)


def _process_zenodo_17775544(raw_manifest: dict[str, Any] | None = None) -> tuple[pd.DataFrame, dict[str, Any], list[dict[str, Any]]]:
    record_id = "17775544"
    raw_dir = RAW_DATA_DIR / record_id
    if raw_manifest is None:
        mpath = raw_dir / "raw_manifest.json"
        raw_manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else acquire_zenodo_record(record_id)

    inv_files = [f["key"] for f in raw_manifest["downloaded_files"] if f["role"] == "inverter_telemetry"]
    wx_files = [f["key"] for f in raw_manifest["downloaded_files"] if f["role"] == "meteorological"]

    alignment_report = investigate_open_meteo_utc_offset(raw_dir, wx_files)

    raw_chunks: list[pd.DataFrame] = []
    raw_row_total = 0
    for fname in inv_files:
        fpath = raw_dir / fname
        df_file = pd.read_csv(fpath)
        raw_row_total += len(df_file)
        time_col = next((c for c in df_file.columns if c.lower() in ("date", "datetime", "time", "timestamp")), None)
        if not time_col:
            raise ValueError(f"Missing timestamp column in {fname}")
        df_file[time_col] = pd.to_datetime(df_file[time_col], errors="coerce", utc=True)
        for col in [c for c in df_file.columns if c.lower().startswith("inverter")]:
            part = df_file[[time_col, col]].rename(columns={time_col: "timestamp", col: "pv_power_w"})
            part["inverter_id"] = col.upper().replace("INVERTER", "INV-")
            part["pv_power_w"] = pd.to_numeric(part["pv_power_w"], errors="coerce")
            raw_chunks.append(part)

    raw_long = pd.concat(raw_chunks, ignore_index=True).dropna(subset=["timestamp"])
    raw_long["ac_power_kw"] = raw_long["pv_power_w"] / 1000.0
    raw_events = _detect_quality_events(raw_long, "zenodo_17775544", ["ac_power_kw"], expected_step_sec=15.0)

    clean_raw = (
        raw_long.dropna(subset=["pv_power_w"])
        .sort_values(["inverter_id", "timestamp"])
        .drop_duplicates(["inverter_id", "timestamp"])
    )
    clean_raw["ac_power_kw"] = clean_raw["ac_power_kw"].clip(lower=0.0)

    resampled = (
        clean_raw.set_index("timestamp")
        .groupby("inverter_id")["ac_power_kw"]
        .resample("5min")
        .mean()
        .dropna()
        .reset_index()
    )

    # Save immutable interim pre-weather telemetry
    interim_dir = INTERIM_DATA_DIR / "zenodo_17775544"
    interim_dir.mkdir(parents=True, exist_ok=True)
    resampled.to_csv(interim_dir / "inverter_5min_utc.csv", index=False)

    wx = _load_zenodo_weather(raw_dir, wx_files, alignment_report)
    if not wx.empty:
        merged = pd.merge_asof(
            resampled.sort_values("timestamp"),
            wx.sort_values("timestamp"),
            on="timestamp",
            direction="nearest",
            tolerance=pd.Timedelta("45min"),
        )
    else:
        merged = resampled

    missing_wx_pct = round(float(merged["irradiance_wm2"].isna().mean() * 100.0), 3) if "irradiance_wm2" in merged else 100.0
    alignment_report["missing_weather_coverage_pct"] = missing_wx_pct
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (MANIFESTS_DATA_DIR / "weather_alignment_17775544.json").write_text(json.dumps(alignment_report, indent=2), encoding="utf-8")

    merged["rack_area_m2"] = merged["inverter_id"].map(ZENODO_17775544_RACK_AREAS)
    merged["pv_power_kw"] = merged["ac_power_kw"]
    merged["data_origin"] = PROVENANCE_MEASURED_PUBLIC
    merged["power_provenance"] = PROVENANCE_MEASURED_PUBLIC
    merged["weather_provenance"] = np.where(merged["irradiance_wm2"].notna(), PROVENANCE_MEASURED_PUBLIC, PROVENANCE_UNKNOWN)
    merged["hour_utc"] = merged["timestamp"].dt.hour
    merged["month_utc"] = merged["timestamp"].dt.month
    merged = merged.sort_values(["inverter_id", "timestamp"]).reset_index(drop=True)
    merged["ac_power_lag_1"] = merged.groupby("inverter_id")["ac_power_kw"].shift(1).fillna(0.0)
    merged["power_ramp_kw"] = merged["ac_power_kw"] - merged["ac_power_lag_1"]
    merged["specific_yield_kw_per_m2"] = merged["ac_power_kw"] / merged["rack_area_m2"]

    events = raw_events + _detect_quality_events(
        merged, "zenodo_17775544", ["irradiance_wm2", "ambient_temp_c", "wind_speed_ms"], expected_step_sec=300.0
    )

    meta = {
        "id": "zenodo_17775544",
        "name": ZENODO_CATALOG["17775544"]["name"],
        "source_type": PROVENANCE_MEASURED_PUBLIC,
        "doi": raw_manifest["doi"],
        "license": raw_manifest["license"],
        "retrieved_utc": raw_manifest["retrieved_utc"],
        "raw_row_count": raw_row_total,
        "checksums": {f["key"]: f["md5_actual"] for f in raw_manifest["downloaded_files"]},
        "weather_alignment": alignment_report,
        "output_dir": PROCESSED_DATA_DIR / "zenodo_17775544",
        "signal_provenance": {
            "ac_power_kw": ("kW", PROVENANCE_MEASURED_PUBLIC, FEATURE_DERIVATIONS["ac_power_kw"]),
            "pv_power_kw": ("kW", PROVENANCE_MEASURED_PUBLIC, "Alias of measured ac_power_kw"),
            "irradiance_wm2": ("W/m²", PROVENANCE_MEASURED_PUBLIC, "Solcast GTI / Open-Meteo GTI aligned in UTC"),
            "irradiance_ghi_wm2": ("W/m²", PROVENANCE_MEASURED_PUBLIC, "Solcast/Open-Meteo GHI"),
            "ambient_temp_c": ("°C", PROVENANCE_MEASURED_PUBLIC, "Measured 2m air temperature"),
            "relative_humidity_pct": ("%", PROVENANCE_MEASURED_PUBLIC, "Measured relative humidity"),
            "wind_speed_ms": ("m/s", PROVENANCE_MEASURED_PUBLIC, FEATURE_DERIVATIONS["wind_speed_ms"]),
            "cloud_cover_pct": ("%", PROVENANCE_MEASURED_PUBLIC, "Cloud opacity / cover percentage"),
            "ac_power_lag_1": ("kW", PROVENANCE_DERIVED_MEASURED, FEATURE_DERIVATIONS["ac_power_lag_1"]),
            "power_ramp_kw": ("kW", PROVENANCE_DERIVED_MEASURED, FEATURE_DERIVATIONS["power_ramp_kw"]),
            "specific_yield_kw_per_m2": ("kW/m²", PROVENANCE_DERIVED_MEASURED, FEATURE_DERIVATIONS["specific_yield_kw_per_m2"]),
        },
        "assets": [
            {"id": inv, "name": f"PV Inverter {inv}", "site_name": "Zenodo Record 17775544", "rack_area_m2": area}
            for inv, area in ZENODO_17775544_RACK_AREAS.items()
        ],
    }
    return merged, meta, events


def _process_dataframe_source(
    df_in: pd.DataFrame,
    dataset_id: str,
    dataset_name: str,
    source_type: str,
    default_provenance: str,
    raw_checksum: str | None = None,
    output_dir: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, Any], list[dict[str, Any]]]:
    """Process synthetic benchmark or user-uploaded dataset through canonical normalization."""
    d = df_in.copy()
    if "timestamp" not in d:
        for col in ["date", "datetime", "time", "Date", "Timestamp"]:
            if col in d:
                d = d.rename(columns={col: "timestamp"})
                break
    if "timestamp" in d:
        d["timestamp"] = pd.to_datetime(d["timestamp"], errors="coerce", utc=True)

    if "inverter_id" not in d:
        wide = [c for c in d.columns if c.lower().startswith("inverter") and pd.api.types.is_numeric_dtype(d[c])]
        if wide:
            idcol = "timestamp" if "timestamp" in d else None
            d = d.melt(id_vars=[idcol] if idcol else [], value_vars=wide, var_name="inverter_id", value_name="pv_power_w")
            d["inverter_id"] = d["inverter_id"].str.upper().str.replace("INVERTER", "INV-", regex=False)
        elif "device_id" in d:
            d["inverter_id"] = d["device_id"].astype(str)
        else:
            d["inverter_id"] = "INV-01"
    d["inverter_id"] = d["inverter_id"].astype(str)

    aliases = {
        "ac_power_kw": ["ac_power_kw", "ac_power_w", "pv_power_kw", "pv_power_w"],
        "dc_power_kw": ["dc_power_kw", "dc_power_w"],
        "dc_voltage_v": ["dc_voltage_v"],
        "dc_current_a": ["dc_current_a"],
        "ac_voltage_v": ["ac_voltage_v"],
        "ac_current_a": ["ac_current_a"],
        "irradiance_wm2": ["irradiance_wm2", "shortwave_radiation", "global_tilted_irradiance", "ghi", "gti"],
        "ambient_temp_c": ["ambient_temp_c", "temperature_2m", "air_temp"],
        "heatsink_temp_c": ["heatsink_temp_c"],
        "junction_temp_c": ["junction_temp_c", "tj_c"],
        "relative_humidity_pct": ["relative_humidity_pct", "relative_humidity"],
        "wind_speed_ms": ["wind_speed_ms"],
        "grid_frequency_hz": ["grid_frequency_hz"],
        "power_factor": ["power_factor"],
        "estimated_losses_kw": ["estimated_losses_kw"],
        "efficiency_pct": ["efficiency_pct"],
        "scenario_label": ["scenario_label", "fault_label_synthetic"],
    }
    for dst, opts in aliases.items():
        src = next((c for c in opts if c in d.columns), None)
        if src and src != dst:
            if src.endswith("_w"):
                d[dst] = pd.to_numeric(d[src], errors="coerce") / 1000.0
            elif dst == "scenario_label":
                d[dst] = d[src].astype(str)
            else:
                d[dst] = pd.to_numeric(d[src], errors="coerce")

    if "wind_speed_ms" not in d and "wind_speed_kmh" in d:
        d["wind_speed_ms"] = pd.to_numeric(d["wind_speed_kmh"], errors="coerce") / 3.6
    if "pv_power_kw" not in d and "ac_power_kw" in d:
        d["pv_power_kw"] = d["ac_power_kw"]
    if "timestamp" in d and d["timestamp"].notna().any():
        d = d.sort_values(["inverter_id", "timestamp"]).reset_index(drop=True)
        d["hour_utc"] = d["timestamp"].dt.hour
        d["month_utc"] = d["timestamp"].dt.month
    if "ac_power_kw" in d:
        d["ac_power_lag_1"] = d.groupby("inverter_id")["ac_power_kw"].shift(1).fillna(0.0)
        d["power_ramp_kw"] = d["ac_power_kw"] - d["ac_power_lag_1"]
    if {"ac_power_kw", "dc_power_kw"}.issubset(d.columns) and "efficiency_pct" not in d:
        d["efficiency_pct"] = np.where(d["dc_power_kw"] > 0.2, 100.0 * d["ac_power_kw"] / d["dc_power_kw"], 0.0)
    if {"ac_power_kw", "dc_power_kw"}.issubset(d.columns) and "estimated_losses_kw" not in d:
        d["estimated_losses_kw"] = (d["dc_power_kw"] - d["ac_power_kw"]).clip(lower=0.0)

    d["data_origin"] = default_provenance
    check_cols = [c for c in ["ac_power_kw", "irradiance_wm2", "ambient_temp_c", "heatsink_temp_c", "junction_temp_c"] if c in d]
    events = _detect_quality_events(d, dataset_id, check_cols)

    derived_prov = PROVENANCE_DERIVED_MEASURED if default_provenance != PROVENANCE_SYNTHETIC_PROXY else PROVENANCE_SYNTHETIC_PROXY
    sig_prov: dict[str, tuple[str, str, str]] = {}
    for col in d.columns:
        if col in ("timestamp", "inverter_id", "device_id", "device_name", "data_origin"):
            continue
        prov = derived_prov if (col in FEATURE_DERIVATIONS and col not in df_in.columns) else default_provenance
        sig_prov[col] = ("", prov, FEATURE_DERIVATIONS.get(col, "Source column"))

    assets_meta = []
    for inv in sorted(d["inverter_id"].unique()):
        sub = d[d["inverter_id"] == inv]
        rated = float(sub["rated_power_kw"].iloc[0]) if "rated_power_kw" in sub and sub["rated_power_kw"].notna().any() else None
        name = str(sub["device_name"].iloc[0]) if "device_name" in sub and sub["device_name"].notna().any() else f"Inverter {inv}"
        assets_meta.append({"id": inv, "name": name, "site_name": dataset_name, "rated_power_kw": rated})

    meta = {
        "id": dataset_id,
        "name": dataset_name,
        "source_type": source_type,
        "doi": None,
        "license": "Approved Upload" if source_type == PROVENANCE_MEASURED_SITE else "Synthetic Benchmark",
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "raw_row_count": len(df_in),
        "checksums": {"source": raw_checksum} if raw_checksum else {},
        "output_dir": output_dir or (PROCESSED_DATA_DIR / dataset_id),
        "signal_provenance": sig_prov,
        "assets": assets_meta,
    }
    return d, meta, events


PARAMETER_CATALOG_META: dict[str, dict[str, str]] = {
    "timestamp": {
        "source": "date / period_end / time",
        "description": "Synchronized UTC measurement timestamp",
        "unit": "UTC ISO-8601",
        "validity": "Monotonic non-null UTC timestamp",
        "apps": "Time-series alignment, chronological split, diurnal context",
    },
    "inverter_id": {
        "source": "inverter1..3 / device_id",
        "description": "Unique inverter channel identifier",
        "unit": "identifier",
        "validity": "Non-empty categorical identifier",
        "apps": "Asset grouping, LOIO validation, fleet comparison",
    },
    "ac_power_kw": {
        "source": "inverter1..3 (W) / ac_power_kw",
        "description": "Inverter AC active output power",
        "unit": "kW",
        "validity": ">= 0 kW during generation; non-negative after night-noise clip",
        "apps": "PV power prediction, performance ratio, anomaly detection",
    },
    "pv_power_kw": {
        "source": "inverter1..3 (W)",
        "description": "Measured PV inverter output power (canonical alias)",
        "unit": "kW",
        "validity": ">= 0 kW",
        "apps": "PV generation monitoring, energy integration",
    },
    "irradiance_wm2": {
        "source": "gti / global_tilted_irradiance_instant (W/m²)",
        "description": "Global tilted plane-of-array irradiance",
        "unit": "W/m²",
        "validity": "0 <= G <= 1400 W/m²",
        "apps": "PV physics baseline, weather-conditioned ML models, operating context",
    },
    "irradiance_ghi_wm2": {
        "source": "ghi / shortwave_radiation_instant (W/m²)",
        "description": "Global horizontal irradiance",
        "unit": "W/m²",
        "validity": "0 <= GHI <= 1400 W/m²",
        "apps": "Meteorological context & solar regression",
    },
    "clearsky_gti_wm2": {
        "source": "clearsky_gti (Solcast)",
        "description": "Clear-sky global tilted irradiance reference",
        "unit": "W/m²",
        "validity": ">= 0 W/m² where Solcast PT5M covers window",
        "apps": "Cloud/shading screening where available",
    },
    "ambient_temp_c": {
        "source": "air_temp / temperature_2m (°C)",
        "description": "Ambient air temperature at 2 m",
        "unit": "°C",
        "validity": "-30 <= Ta <= 60 °C",
        "apps": "Cell temperature derating, thermal boundary context",
    },
    "relative_humidity_pct": {
        "source": "relative_humidity / relative_humidity_2m (%)",
        "description": "Ambient relative humidity",
        "unit": "%",
        "validity": "0 <= RH <= 100 %",
        "apps": "Environmental context",
    },
    "wind_speed_ms": {
        "source": "wind_speed_10m (m/s or km/h)",
        "description": "Wind speed at 10 m normalized to m/s",
        "unit": "m/s",
        "validity": "0 <= v <= 50 m/s",
        "apps": "Convective cooling context in PV/thermal models",
    },
    "cloud_cover_pct": {
        "source": "cloud_opacity / cloud_cover (%)",
        "description": "Cloud opacity / cover percentage",
        "unit": "%",
        "validity": "0 <= C <= 100 %",
        "apps": "Irradiance variability & operating-regime context",
    },
    "rack_area_m2": {
        "source": "Zenodo record metadata (INV-1:107.1, INV-2:95.2, INV-3:57.8)",
        "description": "Physical PV array aperture area per inverter",
        "unit": "m²",
        "validity": "> 0 m²",
        "apps": "PV array physics baseline & specific yield normalization",
    },
    "ac_power_lag_1": {
        "source": "Derived from ac_power_kw",
        "description": "Previous interval AC power per inverter",
        "unit": "kW",
        "validity": ">= 0 kW",
        "apps": "Ramp calculation, anomaly screening (excluded from static context regression)",
    },
    "power_ramp_kw": {
        "source": "Derived from ac_power_kw",
        "description": "Interval-to-interval power change",
        "unit": "kW",
        "validity": "Finite difference",
        "apps": "Transient ramp & spike detection",
    },
    "specific_yield_kw_per_m2": {
        "source": "Derived from ac_power_kw / rack_area_m2",
        "description": "Area-normalised AC output power",
        "unit": "kW/m²",
        "validity": ">= 0 kW/m²",
        "apps": "Cross-inverter comparison across different array sizes",
    },
    "heatsink_temp_c": {
        "source": "heatsink_temp_c (synthetic benchmark / approved site)",
        "description": "Inverter heatsink temperature",
        "unit": "°C",
        "validity": "Tc >= Ta - 5 °C; <= 130 °C",
        "apps": "Thermal RC boundary & ML thermal benchmark (absent on Zenodo 17775544)",
    },
    "junction_temp_c": {
        "source": "junction_temp_c (synthetic benchmark / lab measurement)",
        "description": "Semiconductor IGBT junction temperature (or synthetic proxy)",
        "unit": "°C",
        "validity": "Tj >= Ta - 5 °C; <= 175 °C",
        "apps": "Synthetic thermal benchmark & Rainflow cycle testing (absent on Zenodo 17775544)",
    },
}


def build_parameter_registry(
    df: pd.DataFrame,
    signal_provenance: dict[str, tuple[str, str, str]],
    default_provenance: str,
) -> list[dict[str, Any]]:
    """Dynamically construct a complete 11-column parameter registry from observed columns + metadata."""
    registry: list[dict[str, Any]] = []
    for col in df.columns:
        if col in ("data_origin", "power_provenance", "weather_provenance"):
            continue
        meta = PARAMETER_CATALOG_META.get(col, {})
        unit_sig, prov_sig, deriv_sig = signal_provenance.get(col, ("", default_provenance, "Direct passthrough"))
        if col in ("timestamp", "inverter_id"):
            prov_sig = default_provenance
        miss_pct = round(float(df[col].isna().mean() * 100.0), 3)
        avail = "AVAILABLE" if miss_pct < 100.0 else "MISSING"
        registry.append(
            {
                "parameter_name": col,
                "original_source_column": meta.get("source", col),
                "description": meta.get("description", f"Telemetry/context signal `{col}`"),
                "unit": meta.get("unit") or unit_sig or "unitless",
                "data_type": str(df[col].dtype),
                "availability": avail,
                "provenance": prov_sig,
                "missing_data_pct": miss_pct,
                "transformation": deriv_sig,
                "validity_checks": meta.get("validity", "Non-null & finite check"),
                "permitted_engineering_applications": meta.get("apps", "Exploratory telemetry inspection"),
            }
        )
    return registry


def run_canonical_pipeline(
    source_type: str = "zenodo",
    record_id: str = "17775544",
    raw_manifest: dict[str, Any] | None = None,
    upload_df: pd.DataFrame | None = None,
    upload_name: str | None = None,
    db: AegisDB | None = None,
) -> dict[str, Any]:
    """Execute the 17-step canonical data pipeline and register results in SQLite."""
    db = db or get_db()
    for folder in (RAW_DATA_DIR, INTERIM_DATA_DIR, PROCESSED_DATA_DIR, SYNTHETIC_DATA_DIR, MANIFESTS_DATA_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    if source_type == "zenodo" and record_id == "17775544":
        df, meta, events = _process_zenodo_17775544(raw_manifest=raw_manifest)
    elif source_type == "synthetic":
        raw_df = pd.read_csv(SYNTHETIC_FALLBACK_CSV)
        df, meta, events = _process_dataframe_source(
            raw_df,
            dataset_id="synthetic_pv_benchmark",
            dataset_name="PV Sentinel Synthetic Thermal & Fault Benchmark",
            source_type=PROVENANCE_SYNTHETIC_PROXY,
            default_provenance=PROVENANCE_SYNTHETIC_PROXY,
            raw_checksum=md5_file(SYNTHETIC_FALLBACK_CSV),
            output_dir=SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark",
        )
    elif source_type == "upload" and upload_df is not None:
        safe_id = "upload_" + hashlib.md5((upload_name or "user").encode()).hexdigest()[:8]
        df, meta, events = _process_dataframe_source(
            upload_df,
            dataset_id=safe_id,
            dataset_name=f"Approved Upload: {upload_name or 'dataset'}",
            source_type=PROVENANCE_MEASURED_SITE,
            default_provenance=PROVENANCE_MEASURED_SITE,
            output_dir=PROCESSED_DATA_DIR / safe_id,
        )
    else:
        raise ValueError(f"Unsupported pipeline source: {source_type}/{record_id}")

    ds_id = meta["id"]
    out_dir: Path = meta["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    processed_csv = out_dir / "canonical_telemetry.csv"
    manifest_path = out_dir / "dataset_manifest.json"
    df.to_csv(processed_csv, index=False)

    # Keep processed mirror path for synthetic_pv_benchmark compatibility
    if ds_id == "synthetic_pv_benchmark":
        mirror_dir = PROCESSED_DATA_DIR / ds_id
        mirror_dir.mkdir(parents=True, exist_ok=True)
        df.to_csv(mirror_dir / "canonical_telemetry.csv", index=False)

    start_ts = str(df["timestamp"].min()) if "timestamp" in df and df["timestamp"].notna().any() else None
    end_ts = str(df["timestamp"].max()) if "timestamp" in df and df["timestamp"].notna().any() else None

    signals_meta = []
    for col in df.columns:
        if col in ("timestamp", "inverter_id", "data_origin"):
            continue
        unit, prov, deriv = meta["signal_provenance"].get(col, ("", meta["source_type"], "Derived/passthrough"))
        signals_meta.append(
            {
                "signal_name": col,
                "canonical_name": col,
                "unit": unit,
                "provenance": prov,
                "derivation": deriv,
                "missing_pct": round(float(df[col].isna().mean() * 100.0), 3),
            }
        )

    param_registry = build_parameter_registry(df, meta["signal_provenance"], meta["source_type"])
    (MANIFESTS_DATA_DIR / f"parameter_registry_{ds_id}.json").write_text(
        json.dumps(param_registry, indent=2), encoding="utf-8"
    )

    manifest = {
        "dataset_id": ds_id,
        "dataset_version": FEATURE_ENGINEERING_VERSION,
        "name": meta["name"],
        "source_type": meta["source_type"],
        "doi": meta["doi"],
        "license": meta["license"],
        "retrieved_utc": meta["retrieved_utc"],
        "raw_row_count": meta["raw_row_count"],
        "canonical_row_count": int(len(df)),
        "start_timestamp": start_ts,
        "end_timestamp": end_ts,
        "assets": [a["id"] for a in meta["assets"]],
        "checksums": meta["checksums"],
        "weather_alignment": meta.get("weather_alignment"),
        "processed_csv": str(processed_csv),
        "quality_event_count": len(events),
        "signals": signals_meta,
        "parameter_registry_path": str(MANIFESTS_DATA_DIR / f"parameter_registry_{ds_id}.json"),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (MANIFESTS_DATA_DIR / f"dataset_manifest_{ds_id}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    sample_df = df.iloc[:: max(1, len(df) // 600)].head(600)
    meas_sample = [
        {
            "asset_id": str(r["inverter_id"]),
            "timestamp": str(r.get("timestamp", "")),
            "ac_power_kw": float(r["ac_power_kw"]) if "ac_power_kw" in r and pd.notna(r["ac_power_kw"]) else None,
            "irradiance_wm2": float(r["irradiance_wm2"]) if "irradiance_wm2" in r and pd.notna(r["irradiance_wm2"]) else None,
            "ambient_temp_c": float(r["ambient_temp_c"]) if "ambient_temp_c" in r and pd.notna(r["ambient_temp_c"]) else None,
            "heatsink_temp_c": float(r["heatsink_temp_c"]) if "heatsink_temp_c" in r and pd.notna(r["heatsink_temp_c"]) else None,
            "junction_temp_c": float(r["junction_temp_c"]) if "junction_temp_c" in r and pd.notna(r["junction_temp_c"]) else None,
            "efficiency_pct": float(r["efficiency_pct"]) if "efficiency_pct" in r and pd.notna(r["efficiency_pct"]) else None,
            "provenance_tag": meta["source_type"],
        }
        for _, r in sample_df.iterrows()
    ]

    db.register_dataset_and_assets(
        dataset_meta={
            "id": ds_id,
            "name": meta["name"],
            "source_type": meta["source_type"],
            "doi": meta["doi"],
            "license": meta["license"],
            "retrieved_utc": meta["retrieved_utc"],
            "raw_checksums_json": json.dumps(meta["checksums"]),
            "processed_path": str(processed_csv),
            "manifest_path": str(manifest_path),
            "row_count": int(len(df)),
            "start_timestamp": start_ts,
            "end_timestamp": end_ts,
            "provenance_summary_json": json.dumps({s["signal_name"]: s["provenance"] for s in signals_meta}),
        },
        signals_meta=signals_meta,
        quality_events=events,
        assets_meta=meta["assets"],
        measurement_sample=meas_sample,
    )

    return {
        "df": df,
        "manifest": manifest,
        "events": events,
        "manifest_summary": {
            "dataset_id": ds_id,
            "canonical_rows": len(df),
            "assets": manifest["assets"],
            "quality_events": len(events),
            "processed_csv": str(processed_csv),
        },
    }
