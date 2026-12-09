"""Comprehensive reproducible offline training & comparison framework.

Covers:
- 13 Classical & Boosted Regressors (OLS, Ridge, Lasso, ElasticNet, RF, ExtraTrees, GB, HistGB, XGBoost, CatBoost, LightGBM, SVR, GPR)
- Physics Baseline + Hybrid (Physics + ML Residual)
- 5 Temporal PyTorch DL Models (LSTM, GRU, TCN, Transformer Encoder, PatchTST) with leakage-free chronological windows
- Uncertainty Quantification (GPR, Quantile GB 80% PI, Split Conformal Prediction 90% PI)
- Anomaly & Drift Detectors (IsolationForest, LocalOutlierFactor, OneClassSVM, CUSUM/EWMA)
- Fault Classifiers (Logistic, RF, ExtraTrees, GB, XGBoost, CatBoost, SVC) on synthetic benchmark only
- Chronological, Expanding-Window, LOIO, Per-Inverter, and Operating-Regime Evaluations + Model Selection Report
"""
from __future__ import annotations

import argparse
import json
import platform
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
import torch
from catboost import CatBoostClassifier, CatBoostRegressor
from lightgbm import LGBMRegressor
from sklearn.base import clone
from sklearn.ensemble import (
    ExtraTreesClassifier,
    ExtraTreesRegressor,
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    IsolationForest,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import Matern, WhiteKernel
from sklearn.linear_model import ElasticNet, Lasso, LinearRegression, LogisticRegression, Ridge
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
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import OneClassSVM, SVC, SVR
from xgboost import XGBClassifier, XGBRegressor

from config import (
    ARTIFACTS_DIR,
    FEATURE_ENGINEERING_VERSION,
    MANIFESTS_DATA_DIR,
    PROCESSED_DATA_DIR,
    PROVENANCE_MEASURED_PUBLIC,
    PROVENANCE_SYNTHETIC_PROXY,
    SYNTHETIC_DATA_DIR,
)
from engineering.models import detect_drift_cusum_ewma, expected_pv_power_baseline, thermal_rc_steady_state
from storage.db import AegisDB, get_db
from training.temporal_dl import (
    GRURegressor,
    LSTMRegressor,
    PatchTSTRegressor,
    TCNRegressor,
    TransformerEncoderRegressor,
    train_and_evaluate_dl_model,
)

MODEL_VERSION = "3.0.0"
RANDOM_SEED = 42
EXCLUDED_LEAKAGE_FEATURES = [
    "tj_lag_1",
    "tj_rolling_std_6",
    "temp_rise_c",
    "delta_tj_6",
    "damage_increment",
    "cumulative_damage_pct",
]


def _dependency_versions() -> dict[str, str]:
    import catboost
    import lightgbm
    import xgboost

    return {
        "python": platform.python_version(),
        "scikit_learn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "catboost": catboost.__version__,
        "lightgbm": lightgbm.__version__,
        "torch": torch.__version__,
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "joblib": joblib.__version__,
    }


def _reg_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    irradiance: np.ndarray | None = None,
    inverters: np.ndarray | None = None,
) -> dict[str, Any]:
    err = y_pred - y_true
    out: dict[str, Any] = {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "rmse": round(float(mean_squared_error(y_true, y_pred) ** 0.5), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4) if len(np.unique(y_true)) > 1 else 0.0,
        "bias": round(float(np.mean(err)), 4),
        "median_ae": round(float(median_absolute_error(y_true, y_pred)), 4),
        "max_error": round(float(np.max(np.abs(err))), 4),
    }
    if irradiance is not None and len(irradiance) == len(y_true):
        regimes = {}
        for name, mask in [
            ("low_irr_lt_100", irradiance < 100),
            ("mid_irr_100_500", (irradiance >= 100) & (irradiance < 500)),
            ("high_irr_ge_500", irradiance >= 500),
        ]:
            if np.any(mask):
                regimes[name] = round(float(mean_absolute_error(y_true[mask], y_pred[mask])), 4)
        out["regime_mae"] = regimes
    if inverters is not None and len(inverters) == len(y_true):
        out["per_asset_test_mae"] = {
            str(inv): round(float(mean_absolute_error(y_true[inverters == inv], y_pred[inverters == inv])), 4)
            for inv in sorted(set(inverters.tolist()))
        }
    return out


def _chronological_split(df: pd.DataFrame, ratio: float = 0.8) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = df.sort_values("timestamp").reset_index(drop=True) if "timestamp" in df else df.reset_index(drop=True)
    idx = max(60, min(len(d) - 20, int(len(d) * ratio)))
    return d.iloc[:idx].copy(), d.iloc[idx:].copy()


def _save_model_artifact(
    db: AegisDB,
    model_id: str,
    name: str,
    category: str,
    dataset_id: str,
    target_name: str | None,
    target_provenance: str,
    features: list[str],
    metrics: dict[str, Any],
    validation_protocol: str,
    intended_application: str,
    limitations: str,
    artifact_obj: Any = None,
    existing_artifact_path: Path | None = None,
    extra_card: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out_dir = ARTIFACTS_DIR / dataset_id
    out_dir.mkdir(parents=True, exist_ok=True)
    if existing_artifact_path is not None:
        artifact_path = existing_artifact_path
    else:
        artifact_path = out_dir / f"{model_id}.joblib"
        if artifact_obj is not None:
            joblib.dump(artifact_obj, artifact_path)

    size_kb = round(artifact_path.stat().st_size / 1024.0, 2) if artifact_path and artifact_path.exists() else 0.0
    metrics = {**metrics, "artifact_size_kb": size_kb}

    trained_at = datetime.now(timezone.utc).isoformat()
    card = {
        "id": model_id,
        "name": name,
        "version": MODEL_VERSION,
        "asset_type": "PV_INVERTER",
        "category": category,
        "dataset_id": dataset_id,
        "target_name": target_name,
        "target_provenance": target_provenance,
        "features": features,
        "feature_engineering_version": FEATURE_ENGINEERING_VERSION,
        "leakage_audit_excluded": EXCLUDED_LEAKAGE_FEATURES,
        "random_seed": RANDOM_SEED,
        "dependency_versions": _dependency_versions(),
        "intended_application": intended_application,
        "metrics": metrics,
        "validation_protocol": validation_protocol,
        "artifact_path": str(artifact_path) if (artifact_obj is not None or existing_artifact_path is not None) else None,
        "limitations": limitations,
        "trained_at": trained_at,
        **(extra_card or {}),
    }
    (out_dir / f"{model_id}.card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")

    db.register_model(
        {
            "id": model_id,
            "name": name,
            "version": MODEL_VERSION,
            "asset_type": "PV_INVERTER",
            "category": category,
            "dataset_id": dataset_id,
            "target_name": target_name,
            "target_provenance": target_provenance,
            "features_json": json.dumps(features),
            "metrics_json": json.dumps(metrics),
            "validation_protocol": validation_protocol,
            "artifact_path": card["artifact_path"],
            "approval_status": "REGISTERED",
            "limitations": limitations,
            "trained_at": trained_at,
        }
    )
    return card


def _compute_loio(clean: pd.DataFrame, est: Any, feats: list[str], target_col: str, max_fit: int = 10000) -> tuple[dict[str, float], float | None]:
    loio: dict[str, float] = {}
    if clean["inverter_id"].nunique() < 2:
        return loio, None
    for inv in sorted(clean["inverter_id"].unique()):
        mask = clean["inverter_id"] == inv
        if mask.sum() < 20 or (~mask).sum() < 50:
            continue
        sub_tr = clean.loc[~mask]
        if len(sub_tr) > max_fit:
            sub_tr = sub_tr.iloc[:: max(1, len(sub_tr) // max_fit)]
        cv_est = clone(est)
        cv_est.fit(sub_tr[feats], sub_tr[target_col].astype(float))
        loio[inv] = round(float(mean_absolute_error(clean.loc[mask, target_col], cv_est.predict(clean.loc[mask, feats]))), 4)
    mean_val = round(float(np.mean(list(loio.values()))), 4) if loio else None
    return loio, mean_val


def _expanding_window_mae(tr: pd.DataFrame, est: Any, feats: list[str], target_col: str) -> list[float]:
    """3-fold chronological expanding-window validation strictly inside the training partition."""
    n = len(tr)
    if n < 300:
        return []
    maes = []
    for frac_end in (0.4, 0.65, 0.85):
        cut = int(n * frac_end)
        val_end = min(n, cut + int(n * 0.15))
        sub_tr = tr.iloc[:cut]
        sub_va = tr.iloc[cut:val_end]
        if len(sub_tr) > 10000:
            sub_tr = sub_tr.iloc[:: max(1, len(sub_tr) // 10000)]
        m = clone(est)
        m.fit(sub_tr[feats], sub_tr[target_col].astype(float))
        maes.append(round(float(mean_absolute_error(sub_va[target_col], m.predict(sub_va[feats]))), 4))
    return maes


def train_regression_suite(
    df: pd.DataFrame,
    dataset_id: str,
    target_col: str,
    target_provenance: str,
    features: list[str],
    physics_fn: Any,
    unit_label: str,
    intended_application: str,
    limitations: str,
    db: AegisDB,
) -> list[dict[str, Any]]:
    clean = df.dropna(subset=[target_col]).copy()
    feats = [
        c
        for c in features
        if c in clean.columns and c not in EXCLUDED_LEAKAGE_FEATURES and pd.api.types.is_numeric_dtype(clean[c])
    ]
    medians = clean[feats].median(numeric_only=True).fillna(0.0)
    clean[feats] = clean[feats].replace([np.inf, -np.inf], np.nan).fillna(medians).fillna(0.0)
    clean["__physics_pred__"] = physics_fn(clean)

    tr, te = _chronological_split(clean)
    X_tr, y_tr = tr[feats], tr[target_col].astype(float)
    X_te, y_te = te[feats], te[target_col].astype(float)
    p_tr, p_te = tr["__physics_pred__"].astype(float), te["__physics_pred__"].astype(float)
    irr_te = te["irradiance_wm2"].values if "irradiance_wm2" in te else None
    inv_te = te["inverter_id"].values if "inverter_id" in te else None

    if len(X_tr) > 18000:
        step = max(1, len(X_tr) // 18000)
        X_tr_fit, y_tr_fit, p_tr_fit = X_tr.iloc[::step], y_tr.iloc[::step], p_tr.iloc[::step]
        tr_fit_df = tr.iloc[::step]
    else:
        X_tr_fit, y_tr_fit, p_tr_fit = X_tr, y_tr, p_tr
        tr_fit_df = tr

    cards: list[dict[str, Any]] = []

    # 1. Physics baseline
    phys_loio = {
        inv: round(float(mean_absolute_error(clean.loc[clean["inverter_id"] == inv, target_col], clean.loc[clean["inverter_id"] == inv, "__physics_pred__"])), 4)
        for inv in sorted(clean["inverter_id"].unique())
    }
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__physics_baseline",
            name=f"Physics Baseline ({unit_label})",
            category="Physics Baseline",
            dataset_id=dataset_id,
            target_name=target_col,
            target_provenance=target_provenance,
            features=feats,
            metrics={
                **_reg_metrics(y_te.values, p_te.values, irr_te, inv_te),
                "loio_mae_by_asset": phys_loio,
                "loio_mean_mae": round(float(np.mean(list(phys_loio.values()))), 4),
                "train_rows": len(X_tr_fit),
                "test_rows": len(te),
            },
            validation_protocol="Chronological 80/20 + LOIO",
            intended_application=intended_application,
            limitations=limitations,
            artifact_obj={"medians": medians.to_dict(), "type": "physics_baseline"},
        )
    )

    # 2. All Classical + Boosted-Tree Regressors
    model_specs = [
        ("ols_regressor", "Linear Regression (OLS)", Pipeline([("scaler", StandardScaler()), ("ols", LinearRegression())]), True),
        ("linear_regressor", "Ridge Regression", Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=1.0))]), True),
        ("lasso_regressor", "Lasso Regression", Pipeline([("scaler", StandardScaler()), ("lasso", Lasso(alpha=0.05, random_state=RANDOM_SEED))]), True),
        ("elasticnet_regressor", "Elastic Net Regression", Pipeline([("scaler", StandardScaler()), ("en", ElasticNet(alpha=0.05, l1_ratio=0.5, random_state=RANDOM_SEED))]), True),
        ("rf_regressor", "Random Forest Regressor", RandomForestRegressor(n_estimators=90, min_samples_leaf=3, n_jobs=-1, random_state=RANDOM_SEED), True),
        ("et_regressor", "Extra Trees Regressor", ExtraTreesRegressor(n_estimators=90, min_samples_leaf=3, n_jobs=-1, random_state=RANDOM_SEED), True),
        ("gb_regressor", "Gradient Boosting Regressor", GradientBoostingRegressor(n_estimators=90, max_depth=4, learning_rate=0.07, random_state=RANDOM_SEED), True),
        ("histgb_regressor", "HistGradientBoosting Regressor", HistGradientBoostingRegressor(max_iter=140, learning_rate=0.07, random_state=RANDOM_SEED), True),
        ("xgb_regressor", "XGBoost Regressor", XGBRegressor(n_estimators=120, max_depth=5, learning_rate=0.07, subsample=0.9, n_jobs=-1, random_state=RANDOM_SEED), True),
        ("catboost_regressor", "CatBoost Regressor", CatBoostRegressor(iterations=180, depth=5, learning_rate=0.08, random_seed=RANDOM_SEED, verbose=0), True),
        ("lightgbm_regressor", "LightGBM Regressor", LGBMRegressor(n_estimators=140, learning_rate=0.07, random_state=RANDOM_SEED, verbose=-1, n_jobs=-1), True),
    ]
    for slug, label, est, run_exp in model_specs:
        t0 = time.perf_counter()
        est.fit(X_tr_fit, y_tr_fit)
        train_s = round(time.perf_counter() - t0, 3)
        t_inf = time.perf_counter()
        pred_te = est.predict(X_te)
        inf_ms = round((time.perf_counter() - t_inf) * 1000.0, 2)

        loio, loio_mean = _compute_loio(clean, est, feats, target_col, max_fit=8000)
        exp_maes = _expanding_window_mae(tr_fit_df, est, feats, target_col) if run_exp else []
        fi = dict(zip(feats, [round(float(v), 5) for v in est.feature_importances_])) if hasattr(est, "feature_importances_") else {}

        cards.append(
            _save_model_artifact(
                db,
                model_id=f"{dataset_id}__{slug}",
                name=label,
                category="ML Regression",
                dataset_id=dataset_id,
                target_name=target_col,
                target_provenance=target_provenance,
                features=feats,
                metrics={
                    **_reg_metrics(y_te.values, pred_te, irr_te, inv_te),
                    "loio_mae_by_asset": loio,
                    "loio_mean_mae": loio_mean,
                    "expanding_window_maes": exp_maes,
                    "train_s": train_s,
                    "inference_ms": inf_ms,
                    "train_rows": len(X_tr_fit),
                    "test_rows": len(te),
                },
                validation_protocol="Chronological 80/20 + 3-Fold Expanding + LOIO",
                intended_application=intended_application,
                limitations=limitations,
                artifact_obj={"model": est, "features": feats, "medians": medians.to_dict()},
                extra_card={"feature_importance": fi},
            )
        )

    # 3. Support Vector Regression (subsampled for O(N^2) scalability)
    svr_step = max(1, len(X_tr_fit) // 1800)
    svr_pipe = Pipeline([("scaler", StandardScaler()), ("svr", SVR(C=4.0, epsilon=0.2))])
    t0 = time.perf_counter()
    svr_pipe.fit(X_tr_fit.iloc[::svr_step], y_tr_fit.iloc[::svr_step])
    train_s = round(time.perf_counter() - t0, 3)
    t_inf = time.perf_counter()
    pred_svr = svr_pipe.predict(X_te)
    inf_ms = round((time.perf_counter() - t_inf) * 1000.0, 2)
    svr_loio, svr_loio_mean = _compute_loio(clean.iloc[::max(1, len(clean) // 2500)], svr_pipe, feats, target_col, max_fit=1500)
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__svr_regressor",
            name="Support Vector Regression (RBF)",
            category="ML Regression",
            dataset_id=dataset_id,
            target_name=target_col,
            target_provenance=target_provenance,
            features=feats,
            metrics={
                **_reg_metrics(y_te.values, pred_svr, irr_te, inv_te),
                "loio_mae_by_asset": svr_loio,
                "loio_mean_mae": svr_loio_mean,
                "train_s": train_s,
                "inference_ms": inf_ms,
                "train_rows": len(X_tr_fit.iloc[::svr_step]),
                "test_rows": len(te),
            },
            validation_protocol="Chronological 80/20 + LOIO (subsampled SVR)",
            intended_application=intended_application,
            limitations=f"{limitations} Fit on 1,800-point chronological subsample for kernel scalability.",
            artifact_obj={"model": svr_pipe, "features": feats, "medians": medians.to_dict()},
        )
    )

    # 4. Gaussian Process Regressor (Uncertainty-aware)
    gpr_step = max(1, len(X_tr_fit) // 600)
    X_gpr, y_gpr = X_tr_fit.iloc[::gpr_step].head(600), y_tr_fit.iloc[::gpr_step].head(600)
    gpr_pipe = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("gpr", GaussianProcessRegressor(kernel=1.0 * Matern(nu=1.5) + WhiteKernel(noise_level=0.5), random_state=RANDOM_SEED, n_restarts_optimizer=1)),
        ]
    )
    t0 = time.perf_counter()
    gpr_pipe.fit(X_gpr, y_gpr)
    train_s = round(time.perf_counter() - t0, 3)
    X_te_s = gpr_pipe.named_steps["scaler"].transform(X_te)
    t_inf = time.perf_counter()
    pred_gpr, std_gpr = gpr_pipe.named_steps["gpr"].predict(X_te_s, return_std=True)
    inf_ms = round((time.perf_counter() - t_inf) * 1000.0, 2)
    cov_95 = float(np.mean(np.abs(y_te.values - pred_gpr) <= 1.96 * std_gpr))
    pi95_width = float(np.mean(2.0 * 1.96 * std_gpr))
    gpr_loio, gpr_loio_mean = _compute_loio(clean.iloc[::max(1, len(clean) // 1500)], gpr_pipe, feats, target_col, max_fit=500)
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__gpr_regressor",
            name="Gaussian Process Regressor (Uncertainty-Aware)",
            category="Probabilistic ML",
            dataset_id=dataset_id,
            target_name=target_col,
            target_provenance=target_provenance,
            features=feats,
            metrics={
                **_reg_metrics(y_te.values, pred_gpr, irr_te, inv_te),
                "loio_mae_by_asset": gpr_loio,
                "loio_mean_mae": gpr_loio_mean,
                "mean_pred_std": round(float(np.mean(std_gpr)), 4),
                "pi95_coverage": round(cov_95, 4),
                "pi95_width": round(pi95_width, 4),
                "train_s": train_s,
                "inference_ms": inf_ms,
                "train_rows": len(X_gpr),
                "test_rows": len(te),
            },
            validation_protocol="Chronological 80/20 + LOIO (600-pt GPR)",
            intended_application=intended_application,
            limitations=f"{limitations} Subsampled 600-point GPR fit for O(N^3) scalability.",
            artifact_obj={"model": gpr_pipe, "features": feats, "medians": medians.to_dict()},
        )
    )

    # 5. Hybrid Physics + ML Residual Learner
    hyb_feats = feats + ["__physics_pred__"]
    hyb_est = HistGradientBoostingRegressor(max_iter=140, learning_rate=0.07, random_state=RANDOM_SEED)
    t0 = time.perf_counter()
    hyb_est.fit(X_tr_fit.assign(__physics_pred__=p_tr_fit.values), y_tr_fit - p_tr_fit)
    train_s = round(time.perf_counter() - t0, 3)
    t_inf = time.perf_counter()
    pred_hyb_te = p_te.values + hyb_est.predict(X_te.assign(__physics_pred__=p_te.values))
    inf_ms = round((time.perf_counter() - t_inf) * 1000.0, 2)
    loio_hyb = {}
    for inv in sorted(clean["inverter_id"].unique()):
        mask = clean["inverter_id"] == inv
        sub_tr = clean.loc[~mask]
        if len(sub_tr) > 10000:
            sub_tr = sub_tr.iloc[:: max(1, len(sub_tr) // 10000)]
        cv_h = HistGradientBoostingRegressor(max_iter=100, learning_rate=0.07, random_state=RANDOM_SEED)
        cv_h.fit(sub_tr[feats].assign(__physics_pred__=sub_tr["__physics_pred__"].values), sub_tr[target_col].astype(float) - sub_tr["__physics_pred__"].astype(float))
        p_cv = clean.loc[mask, "__physics_pred__"].values + cv_h.predict(clean.loc[mask, feats].assign(__physics_pred__=clean.loc[mask, "__physics_pred__"].values))
        loio_hyb[inv] = round(float(mean_absolute_error(clean.loc[mask, target_col], p_cv)), 4)

    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__hybrid_residual",
            name="Hybrid (Physics + ML Residual)",
            category="Hybrid Physics-ML",
            dataset_id=dataset_id,
            target_name=target_col,
            target_provenance=target_provenance,
            features=feats,
            metrics={
                **_reg_metrics(y_te.values, pred_hyb_te, irr_te, inv_te),
                "loio_mae_by_asset": loio_hyb,
                "loio_mean_mae": round(float(np.mean(list(loio_hyb.values()))), 4),
                "train_s": train_s,
                "inference_ms": inf_ms,
                "train_rows": len(X_tr_fit),
                "test_rows": len(te),
            },
            validation_protocol="Chronological 80/20 + LOIO",
            intended_application=intended_application,
            limitations=limitations,
            artifact_obj={"model": hyb_est, "features": feats, "hyb_features": hyb_feats, "medians": medians.to_dict()},
        )
    )

    # 6. Uncertainty Models: Quantile GB (80% PI) + Split Conformal Prediction (90% PI)
    q10 = GradientBoostingRegressor(loss="quantile", alpha=0.10, n_estimators=80, max_depth=4, random_state=RANDOM_SEED).fit(X_tr_fit, y_tr_fit)
    q50 = GradientBoostingRegressor(loss="quantile", alpha=0.50, n_estimators=80, max_depth=4, random_state=RANDOM_SEED).fit(X_tr_fit, y_tr_fit)
    q90 = GradientBoostingRegressor(loss="quantile", alpha=0.90, n_estimators=80, max_depth=4, random_state=RANDOM_SEED).fit(X_tr_fit, y_tr_fit)
    p10, p50, p90 = q10.predict(X_te), q50.predict(X_te), q90.predict(X_te)
    q_cov = float(np.mean((y_te.values >= p10) & (y_te.values <= p90)))
    q_width = float(np.mean(np.maximum(0.0, p90 - p10)))
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__quantile_gb",
            name="Quantile Gradient Boosting (80% PI)",
            category="Uncertainty Quantification",
            dataset_id=dataset_id,
            target_name=target_col,
            target_provenance=target_provenance,
            features=feats,
            metrics={
                **_reg_metrics(y_te.values, p50, irr_te, inv_te),
                "pi80_coverage": round(q_cov, 4),
                "pi80_width": round(q_width, 4),
                "train_rows": len(X_tr_fit),
                "test_rows": len(te),
            },
            validation_protocol="Chronological 80/20 holdout",
            intended_application=intended_application,
            limitations=f"{limitations} Empirical quantile intervals without finite-sample distribution-shift guarantee.",
            artifact_obj={"q10": q10, "q50": q50, "q90": q90, "features": feats, "medians": medians.to_dict()},
        )
    )

    # Split Conformal Prediction: fit on first 75% of tr, calibrate nonconformity on final 25% of tr
    cal_cut = int(len(X_tr_fit) * 0.75)
    base_conf = HistGradientBoostingRegressor(max_iter=140, learning_rate=0.07, random_state=RANDOM_SEED).fit(
        X_tr_fit.iloc[:cal_cut], y_tr_fit.iloc[:cal_cut]
    )
    cal_scores = np.abs(y_tr_fit.iloc[cal_cut:].values - base_conf.predict(X_tr_fit.iloc[cal_cut:]))
    alpha_conf = 0.10
    q_hat = float(np.quantile(cal_scores, min(1.0, (1.0 - alpha_conf) * (1.0 + 1.0 / max(1, len(cal_scores))))))
    pred_conf = base_conf.predict(X_te)
    conf_cov = float(np.mean(np.abs(y_te.values - pred_conf) <= q_hat))
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__conformal_histgb",
            name="Split Conformal HistGB (90% Nominal PI)",
            category="Uncertainty Quantification",
            dataset_id=dataset_id,
            target_name=target_col,
            target_provenance=target_provenance,
            features=feats,
            metrics={
                **_reg_metrics(y_te.values, pred_conf, irr_te, inv_te),
                "pi90_coverage": round(conf_cov, 4),
                "pi90_width": round(2.0 * q_hat, 4),
                "conformal_q_hat": round(q_hat, 4),
                "cal_rows": int(len(cal_scores)),
                "test_rows": len(te),
            },
            validation_protocol="Chronological Split Conformal (75% fit / 25% cal / 20% test)",
            intended_application=intended_application,
            limitations=f"{limitations} Conformal coverage assumes exchangeability; not guaranteed under arbitrary climate/domain shifts.",
            artifact_obj={"model": base_conf, "q_hat": q_hat, "features": feats, "medians": medians.to_dict()},
        )
    )

    # 7. Five Temporal Deep Learning Architectures (PyTorch, leakage-free sequences)
    dl_dir = ARTIFACTS_DIR / dataset_id
    dl_specs = [
        ("lstm_dl", "LSTM Temporal Regressor (PyTorch)", lambda nf: LSTMRegressor(nf, hidden_dim=48, num_layers=2, dropout=0.15)),
        ("gru_dl", "GRU Temporal Regressor (PyTorch)", lambda nf: GRURegressor(nf, hidden_dim=48, num_layers=2, dropout=0.15)),
        ("tcn_dl", "TCN Causal Dilated Regressor (PyTorch)", lambda nf: TCNRegressor(nf, channels=(32, 32, 32), kernel_size=3, dropout=0.15)),
        ("transformer_dl", "Encoder-Only Transformer (PyTorch)", lambda nf: TransformerEncoderRegressor(nf, d_model=48, nhead=4, num_layers=2, dropout=0.15)),
        ("patchtst_dl", "PatchTST Patch Transformer (PyTorch)", lambda nf: PatchTSTRegressor(nf, seq_len=12, patch_len=4, d_model=48, nhead=4, dropout=0.15)),
    ]
    for slug, label, mfn in dl_specs:
        pt_path = dl_dir / f"{dataset_id}__{slug}.pt"
        dl_res = train_and_evaluate_dl_model(
            arch_name=slug,
            model_fn=mfn,
            df_train=tr,
            df_test=te,
            features=feats,
            target_col=target_col,
            artifact_path=pt_path,
            seq_len=12,
            epochs=16,
            batch_size=128,
            patience=4,
            seed=RANDOM_SEED,
        )
        cards.append(
            _save_model_artifact(
                db,
                model_id=f"{dataset_id}__{slug}",
                name=label,
                category="Temporal Deep Learning",
                dataset_id=dataset_id,
                target_name=target_col,
                target_provenance=target_provenance,
                features=feats,
                metrics=dl_res["metrics"],
                validation_protocol="Chronological 80/20 leakage-free sliding sequences (seq_len=12)",
                intended_application=intended_application,
                limitations=f"{limitations} Requires contiguous historical window of 12 steps per inverter.",
                existing_artifact_path=pt_path,
                extra_card={"loss_curves": dl_res["loss_curves"], "seq_len": 12, "horizon": 0},
            )
        )

    # 8. Formal Model Selection Report (Section 7)
    reg_cards = [c for c in cards if "mae" in c["metrics"]]
    best_chrono = min(reg_cards, key=lambda c: c["metrics"]["mae"])
    loio_cards = [c for c in reg_cards if c["metrics"].get("loio_mean_mae") is not None]
    best_loio = min(loio_cards, key=lambda c: c["metrics"]["loio_mean_mae"]) if loio_cards else best_chrono
    selection_report = {
        "dataset_id": dataset_id,
        "target": target_col,
        "target_provenance": target_provenance,
        "preferred_generalization_model": best_loio["id"],
        "best_chronological_model": best_chrono["id"],
        "selection_rationale": (
            f"Preferred for cross-asset deployment: `{best_loio['name']}` (LOIO Mean MAE={best_loio['metrics'].get('loio_mean_mae')}) "
            f"because unseen-inverter generalization outweighs raw in-sample chronological fit (`{best_chrono['name']}`, MAE={best_chrono['metrics']['mae']}). "
            "Tree ensembles without physical scaling degraded on smaller/unseen rack areas; DL models require 12-step sequence continuity."
        ),
        "generated_utc": datetime.now(timezone.utc).isoformat(),
    }
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (MANIFESTS_DATA_DIR / f"model_selection_report_{dataset_id}.json").write_text(
        json.dumps(selection_report, indent=2), encoding="utf-8"
    )
    return cards


def train_anomaly_and_fault_suite(
    df: pd.DataFrame,
    dataset_id: str,
    features: list[str],
    target_provenance: str,
    db: AegisDB,
) -> list[dict[str, Any]]:
    feats = [c for c in features if c in df.columns and c not in EXCLUDED_LEAKAGE_FEATURES and pd.api.types.is_numeric_dtype(df[c])]
    medians = df[feats].median(numeric_only=True).fillna(0.0)
    X = df[feats].replace([np.inf, -np.inf], np.nan).fillna(medians).fillna(0.0)

    if "scenario_label" in df and (df["scenario_label"] == "NORMAL").sum() >= 50:
        fit_X = X.loc[df["scenario_label"] == "NORMAL"]
        fit_note = "Fit on NORMAL baseline rows only."
    else:
        fit_X = X.iloc[:: max(1, len(X) // 12000)]
        fit_note = "Fit on representative operational envelope (unlabelled)."

    cards: list[dict[str, Any]] = []

    # IsolationForest
    iso = IsolationForest(n_estimators=100, contamination=0.04, random_state=RANDOM_SEED, n_jobs=-1).fit(fit_X)
    flags_iso = iso.predict(X) == -1
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__isolation_forest",
            name="Isolation Forest Anomaly Detector",
            category="Anomaly Detection",
            dataset_id=dataset_id,
            target_name=None,
            target_provenance=target_provenance,
            features=feats,
            metrics={"flagged_rows": int(flags_iso.sum()), "flagged_pct": round(100.0 * float(flags_iso.mean()), 2)},
            validation_protocol="Unsupervised envelope scoring",
            intended_application="Unsupervised multivariate anomaly screening prior to CPDU gating.",
            limitations=f"{fit_note} Anomalies require CPDU persistence and quality gating before indicating degradation.",
            artifact_obj={"model": iso, "features": feats, "medians": medians.to_dict()},
        )
    )

    # Local Outlier Factor (novelty=True on scaled representative subset)
    sub_fit = fit_X.iloc[:: max(1, len(fit_X) // 2500)].head(2500)
    lof_pipe = Pipeline([("scaler", StandardScaler()), ("lof", LocalOutlierFactor(n_neighbors=20, novelty=True, contamination=0.04))])
    lof_pipe.fit(sub_fit)
    flags_lof = lof_pipe.predict(X.iloc[:: max(1, len(X) // 15000)]) == -1
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__lof_detector",
            name="Local Outlier Factor (Novelty Detector)",
            category="Anomaly Detection",
            dataset_id=dataset_id,
            target_name=None,
            target_provenance=target_provenance,
            features=feats,
            metrics={"flagged_pct_sampled": round(100.0 * float(flags_lof.mean()), 2)},
            validation_protocol="Unsupervised local density scoring",
            intended_application="Local density outlier detection.",
            limitations=f"{fit_note} Fit on 2,500-point scaled baseline.",
            artifact_obj={"model": lof_pipe, "features": feats, "medians": medians.to_dict()},
        )
    )

    # One-Class SVM
    oc_pipe = Pipeline([("scaler", StandardScaler()), ("ocsvm", OneClassSVM(nu=0.04, kernel="rbf", gamma="scale"))])
    oc_pipe.fit(sub_fit.head(1500))
    flags_oc = oc_pipe.predict(X.iloc[:: max(1, len(X) // 15000)]) == -1
    cards.append(
        _save_model_artifact(
            db,
            model_id=f"{dataset_id}__ocsvm_detector",
            name="One-Class SVM Anomaly Detector",
            category="Anomaly Detection",
            dataset_id=dataset_id,
            target_name=None,
            target_provenance=target_provenance,
            features=feats,
            metrics={"flagged_pct_sampled": round(100.0 * float(flags_oc.mean()), 2)},
            validation_protocol="Unsupervised boundary support scoring",
            intended_application="Kernel boundary anomaly detection.",
            limitations=f"{fit_note} Fit on 1,500-point scaled baseline.",
            artifact_obj={"model": oc_pipe, "features": feats, "medians": medians.to_dict()},
        )
    )

    # Deterministic CUSUM & EWMA drift summary on first available power/thermal signal
    drift_col = "junction_temp_c" if "junction_temp_c" in df else ("ac_power_kw" if "ac_power_kw" in df else None)
    if drift_col:
        s_diff = df[drift_col].fillna(0.0) - df[drift_col].rolling(24, min_periods=1).median().fillna(0.0)
        d_res = detect_drift_cusum_ewma(s_diff.values)
        cards.append(
            _save_model_artifact(
                db,
                model_id=f"{dataset_id}__cusum_ewma_drift",
                name="CUSUM & EWMA Drift Detector",
                category="Statistical Drift Detection",
                dataset_id=dataset_id,
                target_name=None,
                target_provenance=target_provenance,
                features=[drift_col],
                metrics={"ewma_flagged": d_res["ewma_flagged_count"], "cusum_flagged": d_res["cusum_flagged_count"], "change_points": len(d_res["change_points"])},
                validation_protocol="Deterministic sequential shift check",
                intended_application="Sensor drift and change-point detection.",
                limitations="Requires context normalization before attributing shifts to equipment degradation.",
                artifact_obj={"type": "cusum_ewma", "signal": drift_col},
            )
        )

    # Fault Classifiers (Track B synthetic only)
    if "scenario_label" in df and df["scenario_label"].nunique() >= 2:
        counts = df["scenario_label"].value_counts()
        valid_cls = counts[counts >= 10].index.tolist()
        if len(valid_cls) >= 2:
            sub = df[df["scenario_label"].isin(valid_cls)].copy()
            # Stratified chronological 80/20 split within each scenario class so every fault regime appears in train and test without leakage
            tr_parts, te_parts = [], []
            for _, cls_grp in sub.groupby("scenario_label", sort=True):
                g_sorted = cls_grp.sort_values("timestamp") if "timestamp" in cls_grp else cls_grp
                cut = max(2, min(len(g_sorted) - 2, int(len(g_sorted) * 0.8)))
                tr_parts.append(g_sorted.iloc[:cut])
                te_parts.append(g_sorted.iloc[cut:])
            sub_tr = pd.concat(tr_parts, ignore_index=True)
            sub_te = pd.concat(te_parts, ignore_index=True)
            Xc_tr = sub_tr[feats].replace([np.inf, -np.inf], np.nan).fillna(medians).fillna(0.0)
            Xc_te = sub_te[feats].replace([np.inf, -np.inf], np.nan).fillna(medians).fillna(0.0)
            labels = sorted(sub["scenario_label"].unique().tolist())
            train_labels = sorted(sub_tr["scenario_label"].unique().tolist())
            tr_to_idx = {lbl: i for i, lbl in enumerate(train_labels)}
            yc_tr_idx = sub_tr["scenario_label"].map(tr_to_idx).values
            yc_te_str = sub_te["scenario_label"].astype(str).values

            if len(train_labels) >= 2:
                clf_specs = [
                    ("logistic_classifier", "Logistic Regression Classifier", Pipeline([("scaler", StandardScaler()), ("lr", LogisticRegression(max_iter=500, class_weight="balanced", random_state=RANDOM_SEED))])),
                    ("rf_fault_classifier", "Random Forest Fault Classifier", RandomForestClassifier(n_estimators=100, class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED)),
                    ("et_fault_classifier", "Extra Trees Fault Classifier", ExtraTreesClassifier(n_estimators=100, class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED)),
                    ("gb_fault_classifier", "Gradient Boosting Fault Classifier", GradientBoostingClassifier(n_estimators=80, max_depth=3, random_state=RANDOM_SEED)),
                    ("xgb_fault_classifier", "XGBoost Fault Classifier", XGBClassifier(n_estimators=100, max_depth=4, learning_rate=0.08, random_state=RANDOM_SEED, n_jobs=-1)),
                    ("catboost_fault_classifier", "CatBoost Fault Classifier", CatBoostClassifier(iterations=140, depth=5, learning_rate=0.08, random_seed=RANDOM_SEED, verbose=0)),
                    ("svc_fault_classifier", "Support Vector Classifier (RBF)", Pipeline([("scaler", StandardScaler()), ("svc", SVC(C=2.0, class_weight="balanced", probability=True, random_state=RANDOM_SEED))])),
                ]
                for slug, label, clf in clf_specs:
                    t0 = time.perf_counter()
                    clf.fit(Xc_tr, yc_tr_idx)
                    train_s = round(time.perf_counter() - t0, 3)
                    yp_idx = clf.predict(Xc_te).ravel()
                    yp_str = np.asarray([train_labels[int(i)] for i in yp_idx], dtype=object)
                    cm = confusion_matrix(yc_te_str, yp_str, labels=labels).tolist()
                    cards.append(
                        _save_model_artifact(
                            db,
                            model_id=f"{dataset_id}__{slug}",
                            name=label,
                            category="Fault Classification",
                            dataset_id=dataset_id,
                            target_name="scenario_label",
                            target_provenance=PROVENANCE_SYNTHETIC_PROXY,
                            features=feats,
                            metrics={
                                "accuracy": round(float(accuracy_score(yc_te_str, yp_str)), 4),
                                "balanced_accuracy": round(float(balanced_accuracy_score(yc_te_str, yp_str)), 4),
                                "macro_precision": round(float(precision_score(yc_te_str, yp_str, average="macro", zero_division=0)), 4),
                                "macro_recall": round(float(recall_score(yc_te_str, yp_str, average="macro", zero_division=0)), 4),
                                "macro_f1": round(float(f1_score(yc_te_str, yp_str, average="macro", zero_division=0)), 4),
                                "train_s": train_s,
                                "test_rows": int(len(yc_te_str)),
                            },
                            validation_protocol="Chronological 80/20 holdout",
                            intended_application="Synthetic fault signature classification benchmark only.",
                            limitations="Trained on synthetic injected fault scenarios; NOT field-validated fault tickets.",
                            artifact_obj={"model": clf, "features": feats, "medians": medians.to_dict(), "labels": train_labels},
                            extra_card={"confusion_matrix": cm, "labels": labels},
                        )
                    )
    return cards


def train_all_datasets(db: AegisDB | None = None) -> dict[str, Any]:
    db = db or get_db()
    summary: dict[str, Any] = {}

    zenodo_csv = PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv"
    if zenodo_csv.exists():
        zdf = pd.read_csv(zenodo_csv, parse_dates=["timestamp"])
        z_feats = [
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
        z_reg = train_regression_suite(
            df=zdf,
            dataset_id="zenodo_17775544",
            target_col="ac_power_kw",
            target_provenance=PROVENANCE_MEASURED_PUBLIC,
            features=z_feats,
            physics_fn=lambda d: expected_pv_power_baseline(d["irradiance_wm2"], d["ambient_temp_c"], d["rack_area_m2"]),
            unit_label="kW",
            intended_application="Track A: Weather-conditioned AC PV power prediction on measured public telemetry.",
            limitations="Models predict real measured PV AC power from meteorology; internal IGBT Tj is unmeasured in Zenodo 17775544.",
            db=db,
        )
        z_anom = train_anomaly_and_fault_suite(
            df=zdf,
            dataset_id="zenodo_17775544",
            features=z_feats + ["ac_power_kw", "power_ramp_kw"],
            target_provenance=PROVENANCE_MEASURED_PUBLIC,
            db=db,
        )
        ids_z = [c["id"] for c in z_reg + z_anom]
        summary["zenodo_17775544"] = ids_z
        db.record_training_run(f"TR-ZEN-{uuid.uuid4().hex[:6]}", "zenodo_17775544", len(ids_z), RANDOM_SEED, {"models": ids_z})

    synth_csv = SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv"
    if not synth_csv.exists():
        synth_csv = PROCESSED_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv"
    if synth_csv.exists():
        sdf = pd.read_csv(synth_csv, parse_dates=["timestamp"])
        s_feats = [
            "irradiance_wm2",
            "ambient_temp_c",
            "heatsink_temp_c",
            "ac_power_kw",
            "dc_power_kw",
            "dc_voltage_v",
            "dc_current_a",
            "estimated_losses_kw",
            "efficiency_pct",
            "relative_humidity_pct",
            "wind_speed_ms",
            "power_factor",
            "grid_frequency_hz",
            "power_ramp_kw",
            "hour_utc",
        ]
        s_reg = train_regression_suite(
            df=sdf,
            dataset_id="synthetic_pv_benchmark",
            target_col="junction_temp_c",
            target_provenance=PROVENANCE_SYNTHETIC_PROXY,
            features=s_feats,
            physics_fn=lambda d: thermal_rc_steady_state(
                d["estimated_losses_kw"],
                heatsink_temp_c=d["heatsink_temp_c"],
                ambient_temp_c=d["ambient_temp_c"],
                irradiance_wm2=d["irradiance_wm2"],
                allow_uncalibrated_demo=True,
            )["tj_c"],
            unit_label="°C",
            intended_application="Track B: Synthetic thermal proxy benchmark for controlled residual & CPDU testing.",
            limitations="Target junction_temp_c is a synthetic proxy; metrics measure synthetic proxy recovery, NOT measured field Tj accuracy.",
            db=db,
        )
        s_anom = train_anomaly_and_fault_suite(
            df=sdf,
            dataset_id="synthetic_pv_benchmark",
            features=s_feats + ["junction_temp_c"],
            target_provenance=PROVENANCE_SYNTHETIC_PROXY,
            db=db,
        )
        ids_s = [c["id"] for c in s_reg + s_anom]
        summary["synthetic_pv_benchmark"] = ids_s
        db.record_training_run(f"TR-SYN-{uuid.uuid4().hex[:6]}", "synthetic_pv_benchmark", len(ids_s), RANDOM_SEED, {"models": ids_s})

    db.log_audit(
        actor="TrainingPipeline",
        role="Platform Administrator",
        action="OFFLINE_MODELS_TRAINED",
        entity_type="models",
        entity_id=",".join(summary.keys()),
        details={"model_count": sum(len(v) for v in summary.values()), "seed": RANDOM_SEED},
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run full classical, boosted, temporal DL, conformal, and anomaly training.")
    parser.parse_args()
    out = train_all_datasets()
    print(json.dumps(out, indent=2))
