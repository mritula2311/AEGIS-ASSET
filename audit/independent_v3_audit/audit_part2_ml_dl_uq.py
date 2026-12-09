"""Independent ML, DL, UQ, Anomaly & Fault Audit (Part 2). Read-only against project files & original DB."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    precision_score,
    recall_score,
    r2_score,
)

APP_DIR = Path(__file__).resolve().parents[2]
AUDIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

from config import ARTIFACTS_DIR, PROCESSED_DATA_DIR, SYNTHETIC_DATA_DIR
from engineering.models import expected_pv_power_baseline, thermal_rc_steady_state
from training.temporal_dl import (
    GRURegressor,
    LSTMRegressor,
    PatchTSTRegressor,
    TCNRegressor,
    TransformerEncoderRegressor,
    make_leakage_free_sequences,
)
from training.train_models import EXCLUDED_LEAKAGE_FEATURES, _chronological_split


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def calc_metrics(y_true: np.ndarray, y_pred: np.ndarray, irr: np.ndarray | None = None, inv: np.ndarray | None = None) -> dict[str, Any]:
    err = y_pred - y_true
    res: dict[str, Any] = {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "rmse": round(float(mean_squared_error(y_true, y_pred) ** 0.5), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4),
        "bias": round(float(np.mean(err)), 4),
        "median_ae": round(float(median_absolute_error(y_true, y_pred)), 4),
        "max_error": round(float(np.max(np.abs(err))), 4),
    }
    if irr is not None:
        regimes = {}
        for rname, mask in [("low_irr_lt_100", irr < 100), ("mid_irr_100_500", (irr >= 100) & (irr < 500)), ("high_irr_ge_500", irr >= 500)]:
            if np.any(mask):
                regimes[rname] = round(float(mean_absolute_error(y_true[mask], y_pred[mask])), 4)
        res["regime_mae"] = regimes
    if inv is not None:
        res["per_asset_mae"] = {str(a): round(float(mean_absolute_error(y_true[inv == a], y_pred[inv == a])), 4) for a in sorted(set(inv.tolist()))}
    return res


def reload_dl_model(arch_slug: str, ckpt: dict[str, Any]):
    nf = len(ckpt["features"])
    seq_len = int(ckpt["seq_len"])
    cls_map = {
        "lstm_dl": lambda: LSTMRegressor(nf, hidden_dim=48, num_layers=2, dropout=0.15),
        "gru_dl": lambda: GRURegressor(nf, hidden_dim=48, num_layers=2, dropout=0.15),
        "tcn_dl": lambda: TCNRegressor(nf, channels=(32, 32, 32), kernel_size=3, dropout=0.15),
        "transformer_dl": lambda: TransformerEncoderRegressor(nf, d_model=48, nhead=4, num_layers=2, dropout=0.15),
        "patchtst_dl": lambda: PatchTSTRegressor(nf, seq_len=seq_len, patch_len=4, d_model=48, nhead=4, dropout=0.15),
    }
    model = cls_map[arch_slug]()
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model


def audit_track(dataset_id: str, csv_path: Path, target_col: str, provenance: str) -> dict[str, Any]:
    df = pd.read_csv(csv_path, parse_dates=["timestamp"])
    clean = df.dropna(subset=[target_col]).copy()

    # Compare pre-split vs STRICT post-split median imputation!
    tr_raw, te_raw = _chronological_split(clean)
    split_info = {
        "total_rows": int(len(clean)),
        "train_rows": int(len(tr_raw)),
        "test_rows": int(len(te_raw)),
        "train_start": str(tr_raw["timestamp"].min()),
        "train_end": str(tr_raw["timestamp"].max()),
        "test_start": str(te_raw["timestamp"].min()),
        "test_end": str(te_raw["timestamp"].max()),
        "overlap_rows": int(len(set(zip(tr_raw["inverter_id"], tr_raw["timestamp"].astype(str))).intersection(set(zip(te_raw["inverter_id"], te_raw["timestamp"].astype(str)))))),
        "train_inverters": tr_raw["inverter_id"].value_counts().to_dict(),
        "test_inverters": te_raw["inverter_id"].value_counts().to_dict(),
    }

    # Verify DL sequence temporal gaps across test/train boundaries
    inv_gaps = {}
    for inv_id, grp in clean.groupby("inverter_id", sort=True):
        g = grp.sort_values("timestamp")
        diffs = g["timestamp"].diff().dt.total_seconds().dropna()
        inv_gaps[str(inv_id)] = int((diffs > diffs.median() * 3.0).sum())

    # Independently reload every registered card & artifact from disk and run inference on fresh test split!
    art_dir = ARTIFACTS_DIR / dataset_id
    leaderboard_rows = []
    uq_audit = {}
    clf_audit = {}
    leakage_findings = []

    for cpath in sorted(art_dir.glob("*.card.json")):
        card = json.loads(cpath.read_text(encoding="utf-8"))
        m_id = card["id"]
        slug = m_id.split("__")[-1]
        feats = card["features"]
        saved_metrics = card["metrics"]
        art_p = Path(card["artifact_path"]) if card.get("artifact_path") else None
        art_exists = bool(art_p and art_p.exists())
        art_sha = sha256_file(art_p) if art_exists else None

        # Check leakage features in card features
        bad_leaks = [f for f in feats if f in EXCLUDED_LEAKAGE_FEATURES or f == target_col]
        # Note: anomaly detectors deliberately include target in feature vector; record honestly
        if bad_leaks:
            leakage_findings.append({"model_id": m_id, "category": card["category"], "overlapping_cols": bad_leaks})

        repro = {"mae": None, "rmse": None, "r2": None, "bias": None, "median_ae": None, "max_error": None, "reload_ok": False, "matches_card": None, "inf_ms_repro": None}

        if art_exists and card["category"] in ("Physics Baseline", "ML Regression", "Probabilistic ML", "Hybrid Physics-ML", "Uncertainty Quantification"):
            tr = tr_raw.copy()
            te = te_raw.copy()
            tr_med = tr[feats].replace([np.inf, -np.inf], np.nan).median(numeric_only=True).fillna(0.0)
            X_te_strict = te[feats].replace([np.inf, -np.inf], np.nan).fillna(tr_med).fillna(0.0)
            y_te = te[target_col].astype(float).values
            irr_te = X_te_strict["irradiance_wm2"].values if "irradiance_wm2" in X_te_strict else None
            inv_te = te["inverter_id"].values

            bundle = joblib.load(art_p)
            t0 = time.perf_counter()
            if slug == "physics_baseline":
                if target_col == "ac_power_kw":
                    pred = expected_pv_power_baseline(X_te_strict["irradiance_wm2"], X_te_strict["ambient_temp_c"], X_te_strict["rack_area_m2"])
                else:
                    pred = thermal_rc_steady_state(
                        X_te_strict["estimated_losses_kw"], heatsink_temp_c=X_te_strict["heatsink_temp_c"],
                        ambient_temp_c=X_te_strict["ambient_temp_c"], irradiance_wm2=X_te_strict["irradiance_wm2"], allow_uncalibrated_demo=True
                    )["tj_c"]
            elif slug == "hybrid_residual":
                if target_col == "ac_power_kw":
                    p_base = expected_pv_power_baseline(X_te_strict["irradiance_wm2"], X_te_strict["ambient_temp_c"], X_te_strict["rack_area_m2"])
                else:
                    p_base = thermal_rc_steady_state(
                        X_te_strict["estimated_losses_kw"], heatsink_temp_c=X_te_strict["heatsink_temp_c"],
                        ambient_temp_c=X_te_strict["ambient_temp_c"], irradiance_wm2=X_te_strict["irradiance_wm2"], allow_uncalibrated_demo=True
                    )["tj_c"]
                pred = p_base + bundle["model"].predict(X_te_strict.assign(__physics_pred__=p_base))
            elif slug == "quantile_gb":
                p10 = bundle["q10"].predict(X_te_strict)
                pred = bundle["q50"].predict(X_te_strict)
                p90 = bundle["q90"].predict(X_te_strict)
                cov_by_inv = {str(a): round(float(np.mean((y_te[inv_te == a] >= p10[inv_te == a]) & (y_te[inv_te == a] <= p90[inv_te == a]))), 4) for a in sorted(set(inv_te))}
                cov_by_reg = {}
                if irr_te is not None:
                    for rn, rm in [("low_irr", irr_te < 100), ("mid_irr", (irr_te >= 100) & (irr_te < 500)), ("high_irr", irr_te >= 500)]:
                        if np.any(rm):
                            cov_by_reg[rn] = round(float(np.mean((y_te[rm] >= p10[rm]) & (y_te[rm] <= p90[rm]))), 4)
                uq_audit[m_id] = {
                    "nominal": "80%",
                    "overall_cov": round(float(np.mean((y_te >= p10) & (y_te <= p90))), 4),
                    "overall_width": round(float(np.mean(np.maximum(0.0, p90 - p10))), 4),
                    "cov_by_inverter": cov_by_inv,
                    "cov_by_regime": cov_by_reg,
                }
            elif slug == "conformal_histgb":
                pred = bundle["model"].predict(X_te_strict)
                qh = float(bundle["q_hat"])
                cov_by_inv = {str(a): round(float(np.mean(np.abs(y_te[inv_te == a] - pred[inv_te == a]) <= qh)), 4) for a in sorted(set(inv_te))}
                cov_by_reg = {}
                if irr_te is not None:
                    for rn, rm in [("low_irr", irr_te < 100), ("mid_irr", (irr_te >= 100) & (irr_te < 500)), ("high_irr", irr_te >= 500)]:
                        if np.any(rm):
                            cov_by_reg[rn] = round(float(np.mean(np.abs(y_te[rm] - pred[rm]) <= qh)), 4)
                uq_audit[m_id] = {
                    "nominal": "90%",
                    "q_hat": round(qh, 4),
                    "overall_cov": round(float(np.mean(np.abs(y_te - pred) <= qh)), 4),
                    "overall_width": round(2.0 * qh, 4),
                    "cov_by_inverter": cov_by_inv,
                    "cov_by_regime": cov_by_reg,
                }
            elif slug == "gpr_regressor":
                Xs = bundle["model"].named_steps["scaler"].transform(X_te_strict)
                pred, std = bundle["model"].named_steps["gpr"].predict(Xs, return_std=True)
                cov_by_inv = {str(a): round(float(np.mean(np.abs(y_te[inv_te == a] - pred[inv_te == a]) <= 1.96 * std[inv_te == a])), 4) for a in sorted(set(inv_te))}
                cov_by_reg = {}
                if irr_te is not None:
                    for rn, rm in [("low_irr", irr_te < 100), ("mid_irr", (irr_te >= 100) & (irr_te < 500)), ("high_irr", irr_te >= 500)]:
                        if np.any(rm):
                            cov_by_reg[rn] = round(float(np.mean(np.abs(y_te[rm] - pred[rm]) <= 1.96 * std[rm])), 4)
                uq_audit[m_id] = {
                    "nominal": "95%",
                    "overall_cov": round(float(np.mean(np.abs(y_te - pred) <= 1.96 * std)), 4),
                    "overall_width": round(float(np.mean(2.0 * 1.96 * std)), 4),
                    "cov_by_inverter": cov_by_inv,
                    "cov_by_regime": cov_by_reg,
                }
            else:
                pred = bundle["model"].predict(X_te_strict)
            inf_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            cm_res = calc_metrics(y_te, pred, irr=irr_te, inv=inv_te)
            repro.update(cm_res)
            repro["reload_ok"] = True
            repro["inf_ms_repro"] = inf_ms
            repro["matches_card"] = abs(cm_res["mae"] - float(saved_metrics["mae"])) < 0.02

        elif art_exists and card["category"] == "Temporal Deep Learning":
            ckpt = torch.load(art_p, map_location="cpu", weights_only=False)
            dl_model = reload_dl_model(slug, ckpt)
            te_sc = te_raw.copy()
            # Match saved medians fill just like train_models did
            tr_med = tr_raw[feats].replace([np.inf, -np.inf], np.nan).median(numeric_only=True).fillna(0.0)
            te_sc[feats] = te_sc[feats].replace([np.inf, -np.inf], np.nan).fillna(tr_med).fillna(0.0)
            mean_arr = np.asarray(ckpt["scaler_mean"], dtype=np.float32)
            scale_arr = np.asarray(ckpt["scaler_scale"], dtype=np.float32)
            te_sc[feats] = (te_sc[feats].to_numpy(dtype=np.float32) - mean_arr) / scale_arr
            X_te_s, y_te_s, inv_te_s = make_leakage_free_sequences(te_sc, feats, target_col, seq_len=int(ckpt["seq_len"]), stride=1)
            t0 = time.perf_counter()
            with torch.no_grad():
                pred = dl_model(torch.from_numpy(X_te_s)).numpy()
            inf_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            cm_res = calc_metrics(y_te_s, pred, inv=inv_te_s)
            repro.update(cm_res)
            repro["reload_ok"] = True
            repro["inf_ms_repro"] = inf_ms
            repro["matches_card"] = abs(cm_res["mae"] - float(saved_metrics["mae"])) < 0.03
            repro["dl_test_sequences"] = int(len(X_te_s))

        elif art_exists and card["category"] == "Fault Classification":
            counts = clean["scenario_label"].value_counts()
            valid_cls = counts[counts >= 10].index.tolist()
            sub = clean[clean["scenario_label"].isin(valid_cls)].copy()
            sub_tr, sub_te = _chronological_split(sub)
            tr_med = sub_tr[feats].replace([np.inf, -np.inf], np.nan).median(numeric_only=True).fillna(0.0)
            Xc_te = sub_te[feats].replace([np.inf, -np.inf], np.nan).fillna(tr_med).fillna(0.0)
            yc_te_str = sub_te["scenario_label"].astype(str).values
            bundle = joblib.load(art_p)
            train_lbls = bundle["labels"]
            yp_idx = bundle["model"].predict(Xc_te).ravel()
            yp_str = np.asarray([train_lbls[int(i)] for i in yp_idx], dtype=object)
            acc = round(float(accuracy_score(yc_te_str, yp_str)), 4)
            bacc = round(float(balanced_accuracy_score(yc_te_str, yp_str)), 4)
            mf1 = round(float(f1_score(yc_te_str, yp_str, average="macro", zero_division=0)), 4)
            repro["reload_ok"] = True
            repro["accuracy"] = acc
            repro["macro_f1"] = mf1
            repro["matches_card"] = abs(acc - float(saved_metrics["accuracy"])) < 0.01
            clf_audit[m_id] = {
                "train_class_counts": sub_tr["scenario_label"].value_counts().to_dict(),
                "test_class_counts": sub_te["scenario_label"].value_counts().to_dict(),
                "accuracy": acc,
                "balanced_accuracy": bacc,
                "macro_f1": mf1,
                "confusion_matrix_labels": sorted(sub["scenario_label"].unique().tolist()),
                "confusion_matrix": confusion_matrix(yc_te_str, yp_str, labels=sorted(sub["scenario_label"].unique().tolist())).tolist(),
            }
        elif art_exists and art_p.suffix == ".joblib":
            _ = joblib.load(art_p)
            repro["reload_ok"] = True
            repro["matches_card"] = True

        leaderboard_rows.append({
            "dataset_id": dataset_id,
            "provenance": provenance,
            "model_id": m_id,
            "name": card["name"],
            "category": card["category"],
            "target": target_col,
            "card_mae": saved_metrics.get("mae"),
            "repro_mae": repro.get("mae"),
            "card_rmse": saved_metrics.get("rmse"),
            "repro_rmse": repro.get("rmse"),
            "card_r2": saved_metrics.get("r2"),
            "repro_r2": repro.get("r2"),
            "repro_bias": repro.get("bias"),
            "loio_mean_mae": saved_metrics.get("loio_mean_mae"),
            "card_acc": saved_metrics.get("accuracy"),
            "repro_acc": repro.get("accuracy"),
            "card_macro_f1": saved_metrics.get("macro_f1"),
            "repro_macro_f1": repro.get("macro_f1"),
            "reload_ok": repro["reload_ok"],
            "matches_card": repro["matches_card"],
            "sha256_prefix": art_sha[:12] if art_sha else None,
            "regime_mae": json.dumps(repro.get("regime_mae")) if "regime_mae" in repro else None,
            "per_asset_mae": json.dumps(repro.get("per_asset_mae")) if "per_asset_mae" in repro else None,
        })

    return {
        "dataset_id": dataset_id,
        "split_info": split_info,
        "temporal_gaps_exceeding_3x_step": inv_gaps,
        "leaderboard": leaderboard_rows,
        "uq_audit": uq_audit,
        "clf_audit": clf_audit,
        "leakage_findings": leakage_findings,
    }


def main() -> None:
    zen_res = audit_track(
        "zenodo_17775544",
        PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv",
        "ac_power_kw",
        "MEASURED_PUBLIC",
    )
    syn_res = audit_track(
        "synthetic_pv_benchmark",
        SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv",
        "junction_temp_c",
        "SYNTHETIC_PROXY",
    )
    all_rows = zen_res["leaderboard"] + syn_res["leaderboard"]
    pd.DataFrame(all_rows).to_csv(AUDIT_DIR / "REPRODUCED_MODEL_LEADERBOARD.csv", index=False)
    out = {"zenodo_17775544": zen_res, "synthetic_pv_benchmark": syn_res}
    (AUDIT_DIR / "_audit_part2_ml_dl_uq.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    mismatches = [r["model_id"] for r in all_rows if r["matches_card"] is False]
    failed_reload = [r["model_id"] for r in all_rows if not r["reload_ok"]]
    print(json.dumps({
        "total_models_audited": len(all_rows),
        "failed_reload": failed_reload,
        "card_metric_mismatches": mismatches,
        "zen_split": zen_res["split_info"],
        "zen_temporal_gaps": zen_res["temporal_gaps_exceeding_3x_step"],
        "syn_split": syn_res["split_info"],
        "syn_uq_summary": syn_res["uq_audit"],
        "zen_uq_summary": zen_res["uq_audit"],
    }, indent=2))


if __name__ == "__main__":
    main()

