"""Independent deep-dive on Zenodo 17775544 timestamps, DST, solar noon, and Open-Meteo offset."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

APP_DIR = Path(__file__).resolve().parents[2]
AUDIT_DIR = Path(__file__).resolve().parent
RAW_DIR = APP_DIR / "data" / "raw" / "17775544"


def main() -> None:
    inv_files = sorted(RAW_DIR.glob("inverters_*.csv"))
    wx_files = sorted(RAW_DIR.glob("weather_data_*.csv"))

    # Load Open-Meteo
    om_list = []
    for f in wx_files:
        w = pd.read_csv(f)
        if "time" in w.columns:
            icol = "global_tilted_irradiance_instant (W/m²)"
            scol = "shortwave_radiation (W/m²)"
            om_list.append(
                pd.DataFrame(
                    {
                        "source_file": f.name,
                        "ts_naive": pd.to_datetime(w["time"]),
                        "gti_inst": pd.to_numeric(w[icol], errors="coerce"),
                        "ghi_avg": pd.to_numeric(w[scol], errors="coerce"),
                    }
                )
            )
    om = pd.concat(om_list, ignore_index=True).drop_duplicates("ts_naive").sort_values("ts_naive")
    om["date"] = om["ts_naive"].dt.date
    om["month"] = om["ts_naive"].dt.month

    # Load Solcast in UTC
    sol_list = []
    for f in wx_files:
        w = pd.read_csv(f)
        if "period_end" in w.columns:
            sol_list.append(
                pd.DataFrame(
                    {
                        "source_file": f.name,
                        "ts_utc": pd.to_datetime(w["period_end"], utc=True),
                        "sol_gti": pd.to_numeric(w["gti"], errors="coerce"),
                        "sol_ghi": pd.to_numeric(w["ghi"], errors="coerce"),
                    }
                )
            )
    sol = pd.concat(sol_list, ignore_index=True).drop_duplicates("ts_utc").sort_values("ts_utc")
    sol["date"] = sol["ts_utc"].dt.date
    sol["month"] = sol["ts_utc"].dt.month

    # Compare solar-noon hour by month between Open-Meteo (unshifted) & Solcast (UTC) on clear days
    monthly_offsets = {}
    for m in sorted(set(om["month"]).intersection(set(sol["month"]))):
        om_m = om[om["month"] == m]
        sol_m = sol[sol["month"] == m]
        common_d = sorted(set(om_m["date"]).intersection(set(sol_m["date"])))
        deltas_gti = []
        sol_peaks = []
        om_peaks = []
        for d in common_d:
            sd = sol_m[sol_m["date"] == d]
            od = om_m[om_m["date"] == d]
            if sd["sol_gti"].max() > 400 and od["gti_inst"].max() > 400:
                sp = sd.loc[sd["sol_gti"].idxmax(), "ts_utc"]
                op = od.loc[od["gti_inst"].idxmax(), "ts_naive"]
                sh = sp.hour + sp.minute / 60.0
                oh = op.hour + op.minute / 60.0
                sol_peaks.append(sh)
                om_peaks.append(oh)
                deltas_gti.append(oh - sh)
        if deltas_gti:
            monthly_offsets[int(m)] = {
                "clear_days": len(deltas_gti),
                "solcast_utc_noon_median": round(float(np.median(sol_peaks)), 2),
                "openmeteo_raw_noon_median": round(float(np.median(om_peaks)), 2),
                "median_diff_om_minus_solcast_h": round(float(np.median(deltas_gti)), 2),
                "mean_diff_h": round(float(np.mean(deltas_gti)), 2),
            }

    # Also test correlation of -3h vs -4h specifically during the Open-Meteo-only Summer gap (June 2024 after June 5)
    inv_june = pd.read_csv(RAW_DIR / "inverters_07.06.2024-25.06.2024.csv")
    inv_june["ts_utc"] = pd.to_datetime(inv_june["date"], utc=True)
    inv_june_5m = inv_june.set_index("ts_utc")[["inverter1", "inverter2", "inverter3"]].resample("5min").mean().dropna().reset_index()

    june_sweep = {}
    for sh in [0, 1, 2, 3, 4, 5]:
        om_s = om.copy()
        om_s["ts_utc"] = pd.to_datetime(om_s["ts_naive"], utc=True) - pd.Timedelta(hours=sh)
        mrg = pd.merge_asof(inv_june_5m.sort_values("ts_utc"), om_s.sort_values("ts_utc"), on="ts_utc", direction="nearest", tolerance=pd.Timedelta("45min"))
        june_sweep[f"shift_-{sh}h"] = {
            "corr_inv1_gti": round(float(mrg["inverter1"].corr(mrg["gti_inst"])), 4),
            "corr_inv1_ghi": round(float(mrg["inverter1"].corr(mrg["ghi_avg"])), 4),
            "mae_naive_bias_check_n": int(len(mrg.dropna())),
        }

    # Check whether Solcast period_end (2023-06..2024-06) has winter +01:00 vs summer +02:00 strings!
    sol_tz_offsets = {}
    for f in wx_files:
        w = pd.read_csv(f)
        if "period_end" in w.columns:
            suffixes = sorted(set(w["period_end"].astype(str).str[-6:].tolist()))
            sol_tz_offsets[f.name] = suffixes

    out = {
        "solcast_explicit_tz_offsets_in_raw_files": sol_tz_offsets,
        "monthly_solar_noon_om_vs_solcast": monthly_offsets,
        "june_2024_openmeteo_only_shift_sweep": june_sweep,
    }
    (AUDIT_DIR / "_audit_timestamps.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

