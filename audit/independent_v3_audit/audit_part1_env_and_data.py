"""Independent read-only audit script Part 1: Environment, Data Integrity, MD5, Timestamps, Provenance."""
from __future__ import annotations

import hashlib
import importlib.metadata as md
import json
import os
import platform
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

APP_DIR = Path(__file__).resolve().parents[2]
AUDIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))


def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_env_manifest() -> dict:
    import torch
    pkgs = [
        "streamlit", "pandas", "numpy", "scipy", "scikit-learn", "xgboost",
        "catboost", "lightgbm", "torch", "langgraph", "langchain", "langchain-core",
        "plotly", "openpyxl", "requests", "sqlalchemy", "joblib", "reportlab",
        "pytest", "pytorch-forecasting", "psutil", "langgraph-checkpoint-sqlite",
    ]
    pkg_versions = {}
    for p in pkgs:
        try:
            pkg_versions[p] = md.version(p)
        except Exception:
            pkg_versions[p] = "NOT_INSTALLED"

    ram_gb = None
    ram_avail_gb = None
    try:
        import psutil
        vm = psutil.virtual_memory()
        ram_gb = round(vm.total / (1024 ** 3), 2)
        ram_avail_gb = round(vm.available / (1024 ** 3), 2)
    except Exception:
        pass

    env_vars = {
        k: ("SET" if os.environ.get(k) else "UNSET")
        for k in ["OPENAI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "AEGIS_DB_URL"]
    }

    conn = sqlite3.connect(f"file:{APP_DIR / 'aegis_platform.db'}?mode=ro", uri=True)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
    db_counts = {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    conn.close()

    lock_files = [
        str(p.relative_to(APP_DIR))
        for p in APP_DIR.rglob("*")
        if p.is_file() and p.name in ("requirements.txt", "pyproject.toml", "poetry.lock", "Pipfile.lock", "uv.lock", "environment.yml")
    ]

    info = {
        "project_dir": str(APP_DIR),
        "os": platform.platform(),
        "python": sys.version,
        "cpu_cores": os.cpu_count(),
        "ram_total_gb": ram_gb,
        "ram_available_gb": ram_avail_gb,
        "sqlite_version": sqlite3.sqlite_version,
        "torch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "packages": pkg_versions,
        "dependency_manifests": lock_files,
        "env_vars": env_vars,
        "db_tables_count": len(tables),
        "db_table_counts": db_counts,
    }

    lines = [
        "=== AEGIS ASSET INTELLIGENCE v3.0.0 — INDEPENDENT AUDIT ENVIRONMENT MANIFEST ===",
        f"Project Dir: {info['project_dir']}",
        f"OS: {info['os']}",
        f"Python: {info['python']}",
        f"CPU Cores: {info['cpu_cores']} | RAM Total GB: {info['ram_total_gb']} | Avail GB: {info['ram_available_gb']}",
        f"SQLite: {info['sqlite_version']}",
        f"PyTorch: {info['torch_version']} | CUDA: {info['cuda_available']} | Device: {info['cuda_device']}",
        f"Dependency Manifests: {info['dependency_manifests']}",
        "",
        "--- Installed Package Versions ---",
    ]
    for k, v in pkg_versions.items():
        lines.append(f"  {k}: {v}")
    lines.append("\n--- Environment Variables ---")
    for k, v in env_vars.items():
        lines.append(f"  {k}: {v}")
    lines.append(f"\n--- Read-Only DB Baseline ({len(tables)} tables) ---")
    for k, v in db_counts.items():
        lines.append(f"  {k}: {v}")

    (AUDIT_DIR / "AUDIT_ENVIRONMENT_MANIFEST.txt").write_text("\n".join(lines), encoding="utf-8")
    return info


def audit_datasets() -> dict:
    raw_dir = APP_DIR / "data" / "raw" / "17775544"
    raw_manifest = json.loads((raw_dir / "raw_manifest.json").read_text(encoding="utf-8"))

    raw_checks = []
    inv_samples = {}
    wx_samples = {}
    for item in raw_manifest["downloaded_files"]:
        fname = item["key"]
        fpath = raw_dir / fname
        actual_md5 = md5_file(fpath)
        df_head = pd.read_csv(fpath, nrows=5)
        raw_checks.append({
            "file": fname,
            "role": item["role"],
            "size_bytes": fpath.stat().st_size,
            "manifest_size_bytes": item["size_bytes"],
            "md5_expected": item["md5_expected"],
            "md5_actual": actual_md5,
            "md5_match": (actual_md5 == item["md5_expected"]),
            "columns": list(df_head.columns),
            "first_row": df_head.iloc[0].to_dict() if len(df_head) else {},
        })

    # Canonical processed Zenodo 17775544 audit
    canon_path = APP_DIR / "data" / "processed" / "zenodo_17775544" / "canonical_telemetry.csv"
    df_z = pd.read_csv(canon_path, parse_dates=["timestamp"])
    z_summary = {
        "path": str(canon_path),
        "rows": int(len(df_z)),
        "cols": int(len(df_z.columns)),
        "columns": list(df_z.columns),
        "dtypes": {c: str(df_z[c].dtype) for c in df_z.columns},
        "inverters": df_z["inverter_id"].value_counts().to_dict(),
        "timestamp_min": str(df_z["timestamp"].min()),
        "timestamp_max": str(df_z["timestamp"].max()),
        "duplicate_asset_timestamp": int(df_z.duplicated(["inverter_id", "timestamp"]).sum()),
        "missing_pct": {c: round(float(df_z[c].isna().mean() * 100.0), 4) for c in df_z.columns},
        "weather_coverage_pct": round(float(df_z["irradiance_wm2"].notna().mean() * 100.0), 3),
        "negative_ac_power_count": int((df_z["ac_power_kw"] < 0).sum()),
        "provenance_counts": df_z["data_origin"].value_counts().to_dict(),
        "weather_provenance_counts": df_z["weather_provenance"].value_counts().to_dict(),
        "sampling_step_median_s": {
            inv: float(g.sort_values("timestamp")["timestamp"].diff().dt.total_seconds().median())
            for inv, g in df_z.groupby("inverter_id")
        },
    }

    # Detailed Timestamp Alignment Investigation: Raw Inverter vs Solcast vs Open-Meteo
    inv_raw_dfs = []
    for f in sorted(raw_dir.glob("inverters_*.csv")):
        d = pd.read_csv(f)
        tcol = d.columns[0]
        raw_first = str(d[tcol].iloc[0])
        raw_last = str(d[tcol].iloc[-1])
        ts_utc = pd.to_datetime(d[tcol], utc=True)
        d_sub = pd.DataFrame({"timestamp": ts_utc, "ac_power_kw": pd.to_numeric(d["inverter1"], errors="coerce") / 1000.0, "source": f.name})
        inv_samples[f.name] = {"raw_first": raw_first, "raw_last": raw_last, "rows": len(d), "columns": list(d.columns)}
        inv_raw_dfs.append(d_sub)

    inv_all = pd.concat(inv_raw_dfs, ignore_index=True).dropna()
    inv_5m = inv_all.set_index("timestamp")["ac_power_kw"].resample("5min").mean().dropna().reset_index()

    sol_frames, om_frames = [], []
    for f in sorted(raw_dir.glob("weather_data_*.csv")):
        w = pd.read_csv(f)
        if "period_end" in w.columns:
            wx_samples[f.name] = {
                "type": "Solcast", "rows": len(w), "raw_first": str(w["period_end"].iloc[0]),
                "raw_last": str(w["period_end"].iloc[-1]), "cols": list(w.columns)
            }
            sol_frames.append(pd.DataFrame({"timestamp": pd.to_datetime(w["period_end"], utc=True), "irr": pd.to_numeric(w["gti"], errors="coerce")}))
        elif "time" in w.columns:
            wx_samples[f.name] = {
                "type": "Open-Meteo", "rows": len(w), "raw_first": str(w["time"].iloc[0]),
                "raw_last": str(w["time"].iloc[-1]), "cols": list(w.columns)
            }
            icol = next((c for c in ["global_tilted_irradiance_instant (W/m²)", "global_tilted_irradiance (W/m²)", "shortwave_radiation (W/m²)"] if c in w.columns), None)
            om_frames.append(pd.DataFrame({"raw_ts_str": w["time"], "irr": pd.to_numeric(w[icol], errors="coerce")}))

    sol_df = pd.concat(sol_frames, ignore_index=True).dropna().sort_values("timestamp")
    om_df = pd.concat(om_frames, ignore_index=True).dropna()

    # Check inverter vs Solcast correlation directly AND Open-Meteo shift sweep (-6h to +6h) vs BOTH Solcast & Inverter!
    inv_sol = pd.merge_asof(inv_5m.sort_values("timestamp"), sol_df, on="timestamp", direction="nearest", tolerance=pd.Timedelta("15min")).dropna()
    corr_inv_sol = float(inv_sol["ac_power_kw"].corr(inv_sol["irr"]))

    shift_sweep = []
    for shift_h in range(-6, 7):
        om_s = om_df.copy()
        om_s["timestamp"] = pd.to_datetime(om_s["raw_ts_str"], utc=True) - pd.Timedelta(hours=shift_h)
        om_s = om_s.sort_values("timestamp")
        m_inv = pd.merge_asof(inv_5m.sort_values("timestamp"), om_s, on="timestamp", direction="nearest", tolerance=pd.Timedelta("30min")).dropna()
        m_sol = pd.merge_asof(sol_df, om_s, on="timestamp", direction="nearest", tolerance=pd.Timedelta("30min")).dropna()
        # Filter to June-only or all overlap
        corr_inv = float(m_inv["ac_power_kw"].corr(m_inv["irr"])) if len(m_inv) > 100 else None
        corr_sol = float(m_sol["irr_x"].corr(m_sol["irr_y"])) if len(m_sol) > 100 else None
        # Check solar noon hour directly for both
        m_inv_clear = m_inv[m_inv["ac_power_kw"] > 2.0].copy()
        inv_peak_h = float(m_inv_clear.groupby(m_inv_clear["timestamp"].dt.date).apply(lambda g: g.loc[g["ac_power_kw"].idxmax(), "timestamp"].hour + g.loc[g["ac_power_kw"].idxmax(), "timestamp"].minute / 60.0).median()) if len(m_inv_clear) else None
        shift_sweep.append({
            "subtract_hours": shift_h,
            "corr_inv1_vs_openmeteo": round(corr_inv, 4) if corr_inv is not None else None,
            "corr_solcast_vs_openmeteo": round(corr_sol, 4) if corr_sol is not None else None,
            "n_inv_overlap": len(m_inv),
            "n_sol_overlap": len(m_sol),
        })

    # Inspect Inverter1 vs Solcast diurnal solar-noon hour in UTC by campaign
    inv_peak_by_month = {}
    for m, g in inv_sol.groupby(inv_sol["timestamp"].dt.month):
        clear_g = g[g["irr"] > 300]
        if len(clear_g):
            p_inv = clear_g.groupby(clear_g["timestamp"].dt.date).apply(lambda x: x.loc[x["ac_power_kw"].idxmax(), "timestamp"].hour + x.loc[x["ac_power_kw"].idxmax(), "timestamp"].minute / 60.0).median()
            p_sol = clear_g.groupby(clear_g["timestamp"].dt.date).apply(lambda x: x.loc[x["irr"].idxmax(), "timestamp"].hour + x.loc[x["irr"].idxmax(), "timestamp"].minute / 60.0).median()
            inv_peak_by_month[int(m)] = {"inv1_peak_utc_h": round(float(p_inv), 2), "solcast_peak_utc_h": round(float(p_sol), 2)}

    # Synthetic benchmark inspect
    syn_path = APP_DIR / "data" / "synthetic" / "synthetic_pv_benchmark" / "canonical_telemetry.csv"
    df_syn = pd.read_csv(syn_path, parse_dates=["timestamp"])
    syn_summary = {
        "path": str(syn_path),
        "rows": int(len(df_syn)),
        "cols": int(len(df_syn.columns)),
        "columns": list(df_syn.columns),
        "inverters": df_syn["inverter_id"].value_counts().to_dict(),
        "timestamp_min": str(df_syn["timestamp"].min()),
        "timestamp_max": str(df_syn["timestamp"].max()),
        "provenance_counts": df_syn["data_origin"].value_counts().to_dict(),
        "scenario_counts": df_syn["scenario_label"].value_counts().to_dict() if "scenario_label" in df_syn else {},
    }

    # External Zenodo 24791229 inspect
    ext_dir = APP_DIR / "data" / "external" / "24791229"
    ext_manifest = json.loads((ext_dir / "raw_manifest.json").read_text(encoding="utf-8"))
    ext_files = []
    for item in ext_manifest["downloaded_files"]:
        fp = ext_dir / item["key"]
        ext_files.append({
            "key": item["key"],
            "exists": fp.exists(),
            "size_bytes": fp.stat().st_size if fp.exists() else 0,
            "md5_match": (md5_file(fp) == item["md5_expected"]) if fp.exists() else False,
        })
    import zipfile
    zip_path = ext_dir / ext_manifest["downloaded_files"][0]["key"]
    ext_csv_check = {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = [n for n in zf.namelist() if n.endswith(".csv")]
        with zf.open("01_Input_Data/chennai.csv") as f:
            dfc = pd.read_csv(f, nrows=200)
        ext_csv_check = {"csv_count": len(names), "chennai_cols": list(dfc.columns), "sample_first": dfc.iloc[0].to_dict()}

    # Also test AEGMO applicability on external 24791229 & check legacy root CSV
    from engineering.models import check_model_applicability
    ext_app = check_model_applicability(dfc, asset_config={"rack_area_m2": None, "fatigue_curve_available": False})

    legacy_csv = APP_DIR.parent / "pv_inverter_training_dataset.csv"
    df_leg = pd.read_csv(legacy_csv)

    res = {
        "raw_checks_17775544": raw_checks,
        "inv_raw_samples": inv_samples,
        "wx_raw_samples": wx_samples,
        "canonical_17775544": z_summary,
        "inv1_vs_solcast_corr_utc": round(corr_inv_sol, 4),
        "inv1_solcast_overlap_rows": len(inv_sol),
        "solar_noon_utc_by_month": inv_peak_by_month,
        "open_meteo_shift_sweep": shift_sweep,
        "synthetic_benchmark": syn_summary,
        "external_24791229": {
            "manifest_files": ext_files,
            "zip_summary": ext_csv_check,
            "aegmo_applicability": ext_app,
        },
        "legacy_root_csv": {
            "path": str(legacy_csv),
            "rows": int(len(df_leg)),
            "cols": list(df_leg.columns),
        },
    }
    (AUDIT_DIR / "_audit_part1_data.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({
        "canonical_rows": z_summary["rows"],
        "weather_cov": z_summary["weather_coverage_pct"],
        "inv1_sol_corr": round(corr_inv_sol, 4),
        "solar_noon_by_month": inv_peak_by_month,
        "shift_sweep_best_inv": max([s for s in shift_sweep if s["corr_inv1_vs_openmeteo"] is not None], key=lambda x: x["corr_inv1_vs_openmeteo"]),
        "shift_sweep_best_sol": max([s for s in shift_sweep if s["corr_solcast_vs_openmeteo"] is not None], key=lambda x: x["corr_solcast_vs_openmeteo"]),
    }, indent=2))
    return res


if __name__ == "__main__":
    generate_env_manifest()
    audit_datasets()

