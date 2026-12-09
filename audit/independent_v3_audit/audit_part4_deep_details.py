"""Inspect DL loss curves, fault classifier confusion matrices, anomaly detector overlap, and documentation claims (read-only)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

APP_DIR = Path(__file__).resolve().parents[2]
AUDIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

from config import ARTIFACTS_DIR, MANIFESTS_DATA_DIR, PROCESSED_DATA_DIR, SYNTHETIC_DATA_DIR


def main() -> None:
    p2 = json.loads((AUDIT_DIR / "_audit_part2_ml_dl_uq.json").read_text(encoding="utf-8"))

    # 1. Inspect DL cards (param_count, epochs, best_epoch, loss curves)
    dl_cards = {}
    for ds in ["zenodo_17775544", "synthetic_pv_benchmark"]:
        for cpath in sorted((ARTIFACTS_DIR / ds).glob("*_dl.card.json")):
            c = json.loads(cpath.read_text(encoding="utf-8"))
            dl_cards[c["id"]] = {
                "name": c["name"],
                "metrics": c["metrics"],
                "seq_len": c.get("seq_len"),
                "card_horizon_field": c.get("horizon"),
                "loss_curves": c.get("loss_curves"),
            }

    # 2. Check Anomaly detectors on synthetic benchmark against scenario_label (fault vs normal)
    df_syn = pd.read_csv(SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv", parse_dates=["timestamp"])
    anom_eval = {}
    for slug in ["isolation_forest", "lof_detector", "ocsvm_detector"]:
        art = ARTIFACTS_DIR / "synthetic_pv_benchmark" / f"synthetic_pv_benchmark__{slug}.joblib"
        b = joblib.load(art)
        X = df_syn.reindex(columns=b["features"]).replace([np.inf, -np.inf], np.nan).fillna(pd.Series(b["medians"])).fillna(0.0)
        preds_anom = (b["model"].predict(X) == -1)
        is_fault = (df_syn["scenario_label"] != "NORMAL").values
        tp = int(np.sum(preds_anom & is_fault))
        fp = int(np.sum(preds_anom & (~is_fault)))
        fn = int(np.sum((~preds_anom) & is_fault))
        tn = int(np.sum((~preds_anom) & (~is_fault)))
        anom_eval[slug] = {
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "fpr": round(fp / max(1, fp + tn), 4),
            "recall_faults": round(tp / max(1, tp + fn), 4),
            "precision_faults": round(tp / max(1, tp + fp), 4),
        }

    # 3. Check Zenodo IsolationForest vs daytime/nighttime/high-ramp regimes (are flagged rows faults or valid extremes?)
    df_zen = pd.read_csv(PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv", parse_dates=["timestamp"])
    iso_z = joblib.load(ARTIFACTS_DIR / "zenodo_17775544" / "zenodo_17775544__isolation_forest.joblib")
    Xz = df_zen.reindex(columns=iso_z["features"]).replace([np.inf, -np.inf], np.nan).fillna(pd.Series(iso_z["medians"])).fillna(0.0)
    z_flags = (iso_z["model"].predict(Xz) == -1)
    anom_eval["zenodo_isolation_forest_profile"] = {
        "total_flagged": int(z_flags.sum()),
        "flagged_mean_irr": round(float(df_zen.loc[z_flags, "irradiance_wm2"].mean()), 2),
        "flagged_mean_power_kw": round(float(df_zen.loc[z_flags, "ac_power_kw"].mean()), 2),
        "flagged_abs_ramp_mean_kw": round(float(df_zen.loc[z_flags, "power_ramp_kw"].abs().mean()), 2),
        "normal_abs_ramp_mean_kw": round(float(df_zen.loc[~z_flags, "power_ramp_kw"].abs().mean()), 2),
        "flagged_by_inverter": df_zen.loc[z_flags, "inverter_id"].value_counts().to_dict(),
    }

    # 4. Inspect Hybrid vs GB/HistGB residuals on Zenodo LOIO & Chronological to explain divergence (Section 4.5)
    # Note rack_area_m2: INV-1=107.1, INV-2=95.2, INV-3=57.8 -> explain why trees fail LOIO on INV-3
    area_stats = {}
    for inv, g in df_zen.groupby("inverter_id"):
        area_stats[str(inv)] = {
            "rack_area_m2": float(g["rack_area_m2"].iloc[0]),
            "mean_ac_kw": round(float(g["ac_power_kw"].mean()), 3),
            "p95_ac_kw": round(float(np.percentile(g["ac_power_kw"], 95)), 3),
        }

    out = {
        "dl_cards": dl_cards,
        "clf_audit": p2["synthetic_pv_benchmark"]["clf_audit"],
        "leakage_feature_overlap_checks": {
            "zenodo": p2["zenodo_17775544"]["leakage_findings"],
            "synthetic": p2["synthetic_pv_benchmark"]["leakage_findings"],
        },
        "anomaly_eval": anom_eval,
        "zenodo_inverter_scale_difference": area_stats,
    }
    (AUDIT_DIR / "_audit_part4_deep_details.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"anom_eval": anom_eval, "area_stats": area_stats, "clf_classes": list(p2["synthetic_pv_benchmark"]["clf_audit"].values())[0]["test_class_counts"] if p2["synthetic_pv_benchmark"]["clf_audit"] else {}}, indent=2))


if __name__ == "__main__":
    main()

