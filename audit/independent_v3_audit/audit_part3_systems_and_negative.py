"""Independent Systems, LangGraph, AEGMO, Multi-Asset, Security, Scalability & 15-Case Negative Audit (Part 3).

Runs strictly on isolated DB copies inside audit/independent_v3_audit/ so original DB & artifacts remain untouched.
"""
from __future__ import annotations

import json
import platform
import shutil
import sqlite3
import sys
import tempfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

APP_DIR = Path(__file__).resolve().parents[2]
AUDIT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

from agents.orchestrator import (
    InvestigationOrchestrator,
    tool_evaluate_cusum_ewma_drift,
    tool_inspect_dataset_schema,
    tool_rank_voi_recommendations,
)
from asset_modules.registry import get_asset_module
from config import ARTIFACTS_DIR, DB_PATH, PROCESSED_DATA_DIR, SYNTHETIC_DATA_DIR
from data.pipeline import _process_dataframe_source
from engineering.models import (
    check_model_applicability,
    compute_ac_power_from_vi,
    compute_dc_power,
    compute_efficiency_and_losses,
    compute_igbt_fatigue,
    detect_drift_cusum_ewma,
    expected_pv_power_baseline,
    extract_thermal_cycles_rainflow,
    rank_value_of_information,
    thermal_rc_dynamic,
    thermal_rc_steady_state,
)
from reports.generator import (
    REPORT_TYPES,
    build_investigation_report_payload,
    export_report_csv_bytes,
    export_report_excel_bytes,
    export_report_pdf_bytes,
)
from storage.db import AegisDB, AssetConfiguration, Dataset, ModelRecord


def make_isolated_db(name: str = "_tmp_audit.db") -> tuple[Path, AegisDB]:
    dst = AUDIT_DIR / name
    if dst.exists():
        dst.unlink()
    shutil.copy2(DB_PATH, dst)
    return dst, AegisDB(db_url=f"sqlite:///{dst}")


def audit_engineering_models() -> dict[str, Any]:
    res = {}
    res["dc_power_600v_10a"] = float(compute_dc_power([600.0], [10.0])[0])
    try:
        compute_dc_power([-50.0], [10.0])
        res["negative_dc_voltage_blocked"] = False
    except ValueError as e:
        res["negative_dc_voltage_blocked"] = str(e)

    res["ac_power_3ph_400v_8a_095pf"] = round(float(compute_ac_power_from_vi([400.0], [8.0], 0.95, three_phase=True)[0]), 4)
    eff = compute_efficiency_and_losses([10.0, 0.1], [9.6, 0.05])
    res["eff_low_power_nan"] = bool(np.isnan(eff["efficiency_pct"][1]))
    res["eff_igbt_loss_none"] = eff["igbt_losses_kw"] is None

    rc_blk = thermal_rc_steady_state([0.4], heatsink_temp_c=[45.0], allow_uncalibrated_demo=False)
    res["rc_blocked_without_rth"] = rc_blk["status"]
    rc_dyn = thermal_rc_dynamic(np.full(10, 0.5), np.full(10, 30.0), dt_seconds=300.0, rth_ja_c_per_kw=5.0, cth_kj_per_c=60.0)
    res["rc_dynamic_monotonic_rise"] = bool(rc_dyn[-1] > rc_dyn[0])

    cyc = extract_thermal_cycles_rainflow(np.array([25.0, 75.0, 35.0, 75.0, 25.0]))
    res["rainflow_cycle_count"] = int(len(cyc))
    res["rainflow_max_range"] = float(cyc["range_c"].max()) if not cyc.empty else 0.0
    fat_blk = compute_igbt_fatigue(cyc, fatigue_curve_params=None)
    res["fatigue_blocked"] = fat_blk["status"]
    return res


def audit_db_security_and_lifecycle() -> dict[str, Any]:
    dbp, db = make_isolated_db("_tmp_db_sec.db")
    out: dict[str, Any] = {}

    # 1. Check SQLite PRAGMA foreign_keys default state
    conn = sqlite3.connect(str(dbp))
    fk_on = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    conn.close()
    out["sqlite_pragma_foreign_keys_enabled"] = bool(fk_on)

    # 2. Check lifecycle states: EXPERIMENTAL vs APPROVED/DEPRECATED/REGISTERED
    try:
        db.update_model_lifecycle("zenodo_17775544__rf_regressor", "EXPERIMENTAL", "Auditor", "Lead Reviewer")
        out["experimental_lifecycle_supported"] = True
    except ValueError as e:
        out["experimental_lifecycle_supported"] = False
        out["experimental_lifecycle_error"] = str(e)

    # 3. Unauthorized RBAC promotion
    try:
        db.update_model_lifecycle("zenodo_17775544__rf_regressor", "APPROVED", "Eng", "Reliability Engineer")
        out["rbac_blocks_unpriv_promote"] = False
    except PermissionError:
        out["rbac_blocks_unpriv_promote"] = True

    # 4. Can an unprivileged user DEPRECATE or revert to REGISTERED? (Look at storage/db.py line 529!)
    try:
        db.update_model_lifecycle("zenodo_17775544__rf_regressor", "DEPRECATED", "Viewer", "Viewer")
        out["rbac_allows_viewer_to_deprecate"] = True
    except PermissionError:
        out["rbac_allows_viewer_to_deprecate"] = False

    # 5. Does orchestrator skip DEPRECATED models or verify SHA-256 artifact checksum?
    db.update_model_lifecycle("zenodo_17775544__gb_regressor", "DEPRECATED", "Auditor", "Lead Reviewer", "Audit deprecation check")
    df_zen = pd.read_csv(PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv", parse_dates=["timestamp"]).head(200)
    orch = InvestigationOrchestrator(db=db)
    inv_res = orch.run_investigation(df_zen, asset_id="INV-1", dataset_id="zenodo_17775544")
    exec_ids = {m["model_id"]: m for m in inv_res["model_executions"]}
    out["deprecated_model_executed_by_agent4"] = exec_ids.get("zenodo_17775544__gb_regressor", {}).get("applicable")

    db.engine.dispose()
    if dbp.exists():
        dbp.unlink()
    return out


def audit_10_evidence_gate_and_15_negatives() -> dict[str, Any]:
    dbp, db = make_isolated_db("_tmp_neg.db")
    df_zen = pd.read_csv(PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv", parse_dates=["timestamp"]).head(200)
    df_syn = pd.read_csv(SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv", parse_dates=["timestamp"]).head(200)

    results: dict[str, Any] = {}

    # Neg 1: Missing dataset / empty df
    try:
        orch = InvestigationOrchestrator(db=db)
        r = orch.run_investigation(pd.DataFrame(), asset_id="MISSING_ASSET", dataset_id="nonexistent_ds")
        results["neg_01_missing_dataset"] = {"handled": True, "evidence_status": r["evidence_record"]["evidence_status"]}
    except Exception as e:
        results["neg_01_missing_dataset"] = {"handled": False, "error": str(e)}

    # Neg 2: Corrupted CSV ingestion
    try:
        bad_df = pd.DataFrame({"foo": ["bad", None], "bar": ["x", "y"]})
        d_proc, _, _ = _process_dataframe_source(bad_df, "bad_ds", "Bad", "MEASURED_APPROVED_SITE_DATA", "MEASURED_APPROVED_SITE_DATA")
        results["neg_02_corrupt_csv"] = {"handled": True, "cols": list(d_proc.columns)}
    except Exception as e:
        results["neg_02_corrupt_csv"] = {"handled": False, "error": str(e)}

    # Neg 3: Invalid timestamps
    try:
        bad_ts = df_zen.copy()
        bad_ts["timestamp"] = "not-a-timestamp"
        d_ts, _, _ = _process_dataframe_source(bad_ts, "bad_ts", "BadTS", "MEASURED_APPROVED_SITE_DATA", "MEASURED_APPROVED_SITE_DATA")
        results["neg_03_invalid_timestamps"] = {"handled": True, "all_nat": bool(d_ts["timestamp"].isna().all())}
    except Exception as e:
        results["neg_03_invalid_timestamps"] = {"handled": False, "error": str(e)}

    # Neg 4: Wrong measurement units (W passed instead of kW)
    try:
        w_df = df_zen.copy()
        w_df["ac_power_kw"] = w_df["ac_power_kw"] * 1000.0  # W disguised as kW
        orch = InvestigationOrchestrator(db=db)
        r_w = orch.run_investigation(w_df, asset_id="INV-1", dataset_id="zenodo_17775544")
        results["neg_04_wrong_units_w_as_kw"] = {
            "evidence_status": r_w["evidence_record"]["evidence_status"],
            "disagreement_mean": r_w["a4_details"]["disagreement_mean"],
            "cpdu_gate_open_count": r_w["a4_details"]["cpdu_summary"].get("gate_open_count"),
        }
    except Exception as e:
        results["neg_04_wrong_units_w_as_kw"] = {"error": str(e)}

    # Neg 5: Missing critical signals (all irradiance NaN)
    try:
        ms_df = df_zen.copy()
        ms_df["irradiance_wm2"] = np.nan
        r_ms = InvestigationOrchestrator(db=db).run_investigation(ms_df, asset_id="INV-1", dataset_id="zenodo_17775544")
        results["neg_05_missing_irradiance"] = {
            "evidence_status": r_ms["evidence_record"]["evidence_status"],
            "applicable_models": r_ms["a4_details"]["applicable_models"],
        }
    except Exception as e:
        results["neg_05_missing_irradiance"] = {"error": str(e)}

    # Neg 6: Unsupported asset type / Transformer + BESS negative isolation
    for atype in ["UNKNOWN_ASSET", "POWER_TRANSFORMER", "BESS"]:
        try:
            mod = get_asset_module(atype)
            results[f"neg_06_asset_{atype}"] = {"status": mod.get_module_status(), "eng": mod.run_engineering_analysis(df_zen)}
        except Exception as e:
            results[f"neg_06_asset_{atype}"] = {"rejected_with": type(e).__name__, "msg": str(e)}

    # Neg 7: Missing engineering parameters (Thermal RC + Fatigue)
    results["neg_07_missing_eng_params"] = {
        "rc": thermal_rc_steady_state([0.5], heatsink_temp_c=[40.0], allow_uncalibrated_demo=False)["status"],
        "fatigue": compute_igbt_fatigue(pd.DataFrame({"range_c": [20.0], "mean_c": [60.0], "count": [1.0]}))["status"],
    }

    # Neg 8: Corrupted model artifact in isolated dir/DB
    try:
        corrupt_p = AUDIT_DIR / "_corrupt.joblib"
        corrupt_p.write_bytes(b"NOT_A_VALID_JOBLIB_PICKLE")
        with db.Session() as s:
            m = s.get(ModelRecord, "zenodo_17775544__svr_regressor")
            m.artifact_path = str(corrupt_p)
            s.commit()
        r_cor = InvestigationOrchestrator(db=db).run_investigation(df_zen, asset_id="INV-1", dataset_id="zenodo_17775544")
        results["neg_08_corrupt_artifact"] = {"handled": True, "status": r_cor["evidence_record"]["evidence_status"]}
    except Exception as e:
        results["neg_08_corrupt_artifact"] = {"handled": False, "crashed_with": type(e).__name__, "msg": str(e)}
    finally:
        # Restore artifact path in temp DB and remove corrupt file
        with db.Session() as s:
            m = s.get(ModelRecord, "zenodo_17775544__svr_regressor")
            m.artifact_path = str(ARTIFACTS_DIR / "zenodo_17775544" / "zenodo_17775544__svr_regressor.joblib")
            s.commit()
        (AUDIT_DIR / "_corrupt.joblib").unlink(missing_ok=True)

    # Neg 9: Missing LLM keys -> offline execution
    results["neg_09_offline_no_llm_key"] = {
        "ran_without_api_key": True,
        "evidence_status": InvestigationOrchestrator(db=db).run_investigation(df_zen.head(80), asset_id="INV-1", dataset_id="zenodo_17775544")["evidence_record"]["evidence_status"],
    }

    # Neg 10 & 11: LangGraph state inspection / checkpoint check & node error simulation
    orch_lg = InvestigationOrchestrator(db=db)
    r_lg = orch_lg.run_investigation(df_zen.head(80), asset_id="INV-1", dataset_id="zenodo_17775544")
    chk = orch_lg.graph.get_state({"configurable": {"thread_id": r_lg["investigation_id"]}})
    orch_fresh = InvestigationOrchestrator(db=db)
    chk_fresh = orch_fresh.graph.get_state({"configurable": {"thread_id": r_lg["investigation_id"]}})
    results["neg_10_langgraph_checkpoint"] = {
        "same_instance_state_exists": bool(chk and chk.values.get("investigation_id") == r_lg["investigation_id"]),
        "fresh_instance_state_exists_after_restart": bool(chk_fresh and chk_fresh.values),
    }

    # Neg 11 & 12: Shared InvestigationOrchestrator concurrency race condition test vs separate instances
    shared_orch = InvestigationOrchestrator(db=db)
    def _shared_worker(inv_target: str) -> dict[str, Any]:
        # Run INV-1 (Zenodo) and INV-01 (Synthetic) concurrently on SAME orchestrator instance!
        sub_df = df_zen if inv_target == "INV-1" else df_syn
        ds = "zenodo_17775544" if inv_target == "INV-1" else "synthetic_pv_benchmark"
        res = shared_orch.run_investigation(sub_df, asset_id=inv_target, dataset_id=ds)
        return {"requested_asset": inv_target, "a1_rows": res["agent_events"][1]["outputs_json"], "saved_asset": res["investigation"]["asset_id"]}

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_shared_worker, "INV-1")
        f2 = pool.submit(_shared_worker, "INV-01")
        try:
            res_c1, res_c2 = f1.result(), f2.result()
            results["neg_11_shared_orch_race_test"] = {
                "completed": True,
                "inv1_got_synthetic_or_empty": ("SYNTHETIC_PROXY" in res_c1["a1_rows"]) or ('"row_count": 0' in res_c1["a1_rows"]),
                "inv01_got_public_or_empty": ("MEASURED_PUBLIC" in res_c2["a1_rows"]) or ('"row_count": 0' in res_c2["a1_rows"]),
            }
        except Exception as e:
            results["neg_11_shared_orch_race_test"] = {"completed": False, "error": str(e)}

    # Neg 12: Invalid report ID / format
    try:
        build_investigation_report_payload("NONEXISTENT-INV", db=db)
        results["neg_12_invalid_report_id"] = {"handled": False}
    except ValueError as e:
        results["neg_12_invalid_report_id"] = {"handled": True, "error": str(e)}

    # Neg 13: Concurrent DB writes (separate orchestrators -> thread-safe SQLite test)
    def _conc_db_write(i: int) -> str:
        o = InvestigationOrchestrator(db=db)
        r = o.run_investigation(df_zen.head(100), asset_id="INV-1", dataset_id="zenodo_17775544", objective=f"Conc write {i}")
        return r["investigation_id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        try:
            ids = list(pool.map(_conc_db_write, range(6)))
            results["neg_13_concurrent_db_writes"] = {"success": len(set(ids)) == 6, "count": len(ids)}
        except Exception as e:
            results["neg_13_concurrent_db_writes"] = {"success": False, "error": str(e)}

    # Neg 14: Evidence gate on synthetic provenance vs public vs empty thermal
    r_syn_ev = InvestigationOrchestrator(db=db).run_investigation(df_syn, asset_id="INV-01", dataset_id="synthetic_pv_benchmark")
    results["neg_14_synthetic_provenance_gate"] = {
        "provenance_verified": r_syn_ev["evidence_record"]["provenance_verified"],
        "evidence_status": r_syn_ev["evidence_record"]["evidence_status"],
    }

    # Neg 15: LangChain @tool direct invocation schemas
    results["neg_15_langchain_tools"] = {
        "inspect_schema": tool_inspect_dataset_schema.invoke({"row_count": 100, "signal_count": 8, "quality_event_count": 2}),
        "cusum_ewma": tool_evaluate_cusum_ewma_drift.invoke({"ewma_flagged": 5, "cusum_flagged": 2, "change_points": 1}),
        "voi": tool_rank_voi_recommendations.invoke({"blocked_count": 3, "top_missing_item": "heatsink_temp_c", "top_voi_score": 0.92}),
    }

    db.engine.dispose()
    if dbp.exists():
        dbp.unlink()
    return results


def audit_scalability_multirep() -> dict[str, Any]:
    zpath = PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv"
    base_df = pd.read_csv(zpath, parse_dates=["timestamp"])
    rf_bundle = joblib.load(ARTIFACTS_DIR / "zenodo_17775544" / "zenodo_17775544__rf_regressor.joblib")
    hgb_bundle = joblib.load(ARTIFACTS_DIR / "zenodo_17775544" / "zenodo_17775544__histgb_regressor.joblib")
    feats = hgb_bundle["features"]
    med = pd.Series(hgb_bundle["medians"])

    # Warmup call so cold-start threadpool doesn't skew 10k metrics
    Xw = base_df.head(500).reindex(columns=feats).replace([np.inf, -np.inf], np.nan).fillna(med).fillna(0.0)
    _ = hgb_bundle["model"].predict(Xw)
    _ = rf_bundle["model"].predict(Xw)

    scaling = []
    for rows, n_assets in [(10_000, 5), (50_000, 20), (100_000, 50), (250_000, 100)]:
        reps = int(np.ceil(rows / len(base_df)))
        big = pd.concat([base_df] * reps, ignore_index=True).iloc[:rows].copy()
        big["inverter_id"] = [f"AUD-INV-{i % n_assets:03d}" for i in range(len(big))]
        hgb_times, rf_times, mems = [], [], []
        for _ in range(3):
            tracemalloc.start()
            t0 = time.perf_counter()
            X = big.reindex(columns=feats).replace([np.inf, -np.inf], np.nan).fillna(med).fillna(0.0)
            _ = hgb_bundle["model"].predict(X)
            hgb_times.append((time.perf_counter() - t0) * 1000.0)
            t1 = time.perf_counter()
            _ = rf_bundle["model"].predict(X)
            rf_times.append((time.perf_counter() - t1) * 1000.0)
            _, pk = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            mems.append(pk / (1024 * 1024))

        scaling.append({
            "rows": rows,
            "assets": n_assets,
            "histgb_mean_ms": round(float(np.mean(hgb_times)), 2),
            "histgb_median_ms": round(float(np.median(hgb_times)), 2),
            "histgb_std_ms": round(float(np.std(hgb_times)), 2),
            "histgb_min_ms": round(float(np.min(hgb_times)), 2),
            "histgb_max_ms": round(float(np.max(hgb_times)), 2),
            "histgb_p95_ms": round(float(np.percentile(hgb_times, 95)), 2),
            "rf_mean_ms": round(float(np.mean(rf_times)), 2),
            "rf_median_ms": round(float(np.median(rf_times)), 2),
            "rf_std_ms": round(float(np.std(rf_times)), 2),
            "peak_mem_mb_mean": round(float(np.mean(mems)), 2),
        })

    # Also measure FULL-MODEL investigation cost (all 26 Zenodo models vs 4-model subset)
    dbp, db = make_isolated_db("_tmp_scale.db")
    inv1_400 = base_df[base_df["inverter_id"] == "INV-1"].head(400).copy()
    t_full = time.perf_counter()
    r_full = InvestigationOrchestrator(db=db).run_investigation(inv1_400, asset_id="INV-1", dataset_id="zenodo_17775544")
    full_26_ms = round((time.perf_counter() - t_full) * 1000.0, 2)
    db.engine.dispose()
    if dbp.exists():
        dbp.unlink()

    return {
        "hardware": {"cpu_cores": platform.processor(), "machine": platform.machine()},
        "multi_rep_volume_scaling_3_reps_warm": scaling,
        "single_full_26_model_investigation_400_rows_ms": full_26_ms,
        "executed_model_count": len(r_full["model_executions"]),
    }


def main() -> None:
    out = {
        "engineering_models": audit_engineering_models(),
        "db_security_lifecycle": audit_db_security_and_lifecycle(),
        "evidence_gate_and_negatives": audit_10_evidence_gate_and_15_negatives(),
        "scalability_multirep": audit_scalability_multirep(),
    }
    (AUDIT_DIR / "_audit_part3_systems.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()

