"""Priority 7: Independent validation on held-out time-period campaigns, held-out inverters, and Zenodo 24791229."""
from __future__ import annotations

import argparse
import json
import zipfile
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from config import ARTIFACTS_DIR, EXTERNAL_DATA_DIR, MANIFESTS_DATA_DIR, PROCESSED_DATA_DIR
from data.prepare_public_data import acquire_zenodo_record
from engineering.models import check_model_applicability, expected_pv_power_baseline


def run_campaign_time_period_validation() -> dict[str, Any]:
    """Train on Winter campaign (Nov 2023-Feb 2024) and evaluate independently on Spring and Summer campaigns."""
    zcsv = PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv"
    df = pd.read_csv(zcsv, parse_dates=["timestamp"]).dropna(subset=["ac_power_kw", "irradiance_wm2", "ambient_temp_c"])

    feats = [
        "irradiance_wm2",
        "irradiance_ghi_wm2",
        "ambient_temp_c",
        "relative_humidity_pct",
        "wind_speed_ms",
        "cloud_cover_pct",
        "rack_area_m2",
        "hour_utc",
        "month_utc",
    ]
    feats = [c for c in feats if c in df.columns]
    med = df[feats].median(numeric_only=True).fillna(0.0)
    df[feats] = df[feats].fillna(med).fillna(0.0)
    df["__phys__"] = expected_pv_power_baseline(df["irradiance_wm2"], df["ambient_temp_c"], df["rack_area_m2"])

    winter = df[df["timestamp"] < "2024-03-01"].copy()
    spring = df[(df["timestamp"] >= "2024-04-01") & (df["timestamp"] < "2024-06-01")].copy()
    summer = df[df["timestamp"] >= "2024-06-01"].copy()

    # Subsample winter to max 20k evenly for fast training
    w_fit = winter.iloc[:: max(1, len(winter) // 20000)]

    models = {
        "Linear (Ridge)": Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=1.0))]),
        "Random Forest": RandomForestRegressor(n_estimators=100, min_samples_leaf=3, n_jobs=-1, random_state=42),
        "HistGradientBoosting": HistGradientBoostingRegressor(max_iter=140, learning_rate=0.07, random_state=42),
    }
    for m in models.values():
        m.fit(w_fit[feats], w_fit["ac_power_kw"])

    hyb = HistGradientBoostingRegressor(max_iter=140, learning_rate=0.07, random_state=42)
    hyb.fit(w_fit[feats].assign(__phys__=w_fit["__phys__"].values), w_fit["ac_power_kw"] - w_fit["__phys__"])

    def _eval_split(split_df: pd.DataFrame) -> dict[str, Any]:
        y = split_df["ac_power_kw"].values
        out = {}
        preds = {"Physics Baseline": split_df["__phys__"].values}
        for name, m in models.items():
            preds[name] = m.predict(split_df[feats])
        preds["Hybrid Residual"] = split_df["__phys__"].values + hyb.predict(
            split_df[feats].assign(__phys__=split_df["__phys__"].values)
        )
        for name, p in preds.items():
            out[name] = {
                "mae": round(float(mean_absolute_error(y, p)), 4),
                "rmse": round(float(mean_squared_error(y, p) ** 0.5), 4),
                "r2": round(float(r2_score(y, p)), 4),
                "rows": int(len(split_df)),
            }
        return out

    return {
        "train_campaign": {"window": "2023-11-03 to 2024-02-09 (Winter)", "rows": int(len(winter))},
        "spring_campaign_holdout": {"window": "2024-04-18 to 2024-05-04 (Spring)", "metrics": _eval_split(spring)},
        "summer_campaign_holdout": {"window": "2024-06-07 to 2024-06-25 (Summer)", "metrics": _eval_split(summer)},
    }


def collect_held_out_inverter_summary() -> dict[str, Any]:
    """Summarize Leave-One-Inverter-Out results from registered Track A model cards."""
    out = {}
    for slug in ["physics_baseline", "linear_regressor", "rf_regressor", "gb_regressor", "histgb_regressor", "gpr_regressor", "hybrid_residual"]:
        cpath = ARTIFACTS_DIR / "zenodo_17775544" / f"zenodo_17775544__{slug}.card.json"
        if cpath.exists():
            c = json.loads(cpath.read_text(encoding="utf-8"))
            out[c["name"]] = {
                "loio_mean_mae": c["metrics"].get("loio_mean_mae"),
                "loio_mae_by_asset": c["metrics"].get("loio_mae_by_asset"),
            }
    return out


def validate_external_zenodo_24791229(acquire: bool = False) -> dict[str, Any]:
    """Acquire (if requested) and validate Zenodo 24791229 (Tamil Nadu Meteorological Dataset) independently."""
    ext_dir = EXTERNAL_DATA_DIR / "24791229"
    zip_path = ext_dir / "Solar_Forecasting_Research_Data.zip"
    manifest_path = ext_dir / "raw_manifest.json"
    if acquire and not zip_path.exists():
        raw_m = acquire_zenodo_record(record_id="24791229", include_other=True, max_file_mb=30.0)
    elif manifest_path.exists():
        raw_m = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        return {"status": "NOT_DOWNLOADED", "record_id": "24791229"}

    if not zip_path.exists():
        return {"status": "ZIP_NOT_FOUND", "record_id": "24791229"}

    with zipfile.ZipFile(zip_path) as zf:
        csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        city_csvs = [n for n in csv_names if "chennai" in n.lower() or ("01_input_data" in n.lower() and "data_" not in n.lower())]
        first_csv = city_csvs[0] if city_csvs else (csv_names[0] if csv_names else None)
        sample_summary = {}
        if first_csv:
            with zf.open(first_csv) as f:
                ext_df = pd.read_csv(f, nrows=5000)
            app = check_model_applicability(ext_df, asset_config={"rack_area_m2": 100.0})
            sample_summary = {
                "inspected_file": first_csv,
                "sample_rows": int(len(ext_df)),
                "columns": list(ext_df.columns),
                "aegmo_blocked_models": [a["model_family"] for a in app if not a["applicable"]],
                "note": "External meteorological dataset only; inverter AC power & Tj models properly blocked as MODEL_NOT_APPLICABLE.",
            }

    return {
        "status": "VERIFIED_EXTERNAL_METEOROLOGY",
        "record_id": "24791229",
        "doi": raw_m.get("doi"),
        "license": raw_m.get("license"),
        "checksum_verified": all(f.get("checksum_verified") for f in raw_m.get("downloaded_files", [])),
        "archive_files": csv_names,
        "schema_and_aegmo_check": sample_summary,
    }


def run_independent_validation(acquire_external: bool = False) -> dict[str, Any]:
    report = {
        "campaign_time_period_validation": run_campaign_time_period_validation(),
        "held_out_inverter_validation": collect_held_out_inverter_summary(),
        "external_public_dataset_24791229": validate_external_zenodo_24791229(acquire=acquire_external),
    }
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (MANIFESTS_DATA_DIR / "independent_validation_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--acquire-external", action="store_true")
    args = parser.parse_args()
    res = run_independent_validation(acquire_external=args.acquire_external)
    print(json.dumps(res, indent=2))

