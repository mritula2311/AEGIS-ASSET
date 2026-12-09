"""Comprehensive automated test suite for AEGIS (Data, Engineering, ML/DL, LangGraph, AEGMO, Multi-Asset, Lifecycle, UI)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from agents.orchestrator import InvestigationOrchestrator
from asset_modules.registry import get_asset_module
from config import ARTIFACTS_DIR, EVIDENCE_STATUSES, MANIFESTS_DATA_DIR, PROCESSED_DATA_DIR, RAW_DATA_DIR, SYNTHETIC_DATA_DIR
from data.prepare_public_data import classify_inventory_files
from engineering.models import (
    check_model_applicability,
    compute_ac_power_from_vi,
    compute_dc_power,
    compute_efficiency_and_losses,
    compute_igbt_fatigue,
    detect_drift_cusum_ewma,
    extract_thermal_cycles_rainflow,
    rank_value_of_information,
    thermal_rc_steady_state,
    uncertainty_and_sensitivity_analysis,
)
from reports.generator import (
    REPORT_TYPES,
    build_investigation_report_payload,
    export_report_csv_bytes,
    export_report_excel_bytes,
    export_report_pdf_bytes,
)
from research.ablation_b0_b8 import run_aegmo_ablation_study, run_public_data_ablation_b0_b8
from storage.db import AegisDB
from training.temporal_dl import make_leakage_free_sequences
from training.train_models import EXCLUDED_LEAKAGE_FEATURES


def test_dynamic_inventory_classification_handles_singular_and_plural():
    mock_files = [
        {"key": "inverter_01.csv", "size": 100},
        {"key": "inverters_02.csv", "size": 200},
        {"key": "weather_data_2024.csv", "size": 300},
        {"key": "math_model_all.csv", "size": 50},
    ]
    out = classify_inventory_files(mock_files, "17775544")
    assert [f["key"] for f in out["inverters"]] == ["inverter_01.csv", "inverters_02.csv"]
    assert [f["key"] for f in out["weather"]] == ["weather_data_2024.csv"]
    assert [f["key"] for f in out["math_models"]] == ["math_model_all.csv"]


def test_zenodo_raw_checksums_and_processed_alignment():
    raw_manifest_path = RAW_DATA_DIR / "17775544" / "raw_manifest.json"
    assert raw_manifest_path.exists()
    raw_m = json.loads(raw_manifest_path.read_text(encoding="utf-8"))
    assert len(raw_m["downloaded_files"]) >= 7
    assert all(f["checksum_verified"] for f in raw_m["downloaded_files"])

    proc_csv = PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv"
    assert proc_csv.exists()
    df = pd.read_csv(proc_csv, parse_dates=["timestamp"])
    june = df[df["month_utc"] == 6]
    assert not june.empty
    assert june["irradiance_wm2"].corr(june["ac_power_kw"]) > 0.85


def test_engineering_calculations_cusum_ewma_and_safety_blocks():
    p_dc = compute_dc_power(np.array([600.0]), np.array([10.0]))
    assert np.isclose(p_dc[0], 6.0)

    p_ac = compute_ac_power_from_vi(np.array([400.0]), np.array([8.0]), 1.0, three_phase=True)
    assert np.isclose(p_ac[0], np.sqrt(3) * 3.2)

    eff = compute_efficiency_and_losses(np.array([10.0]), np.array([9.6]))
    assert eff["igbt_losses_kw"] is None
    assert np.isclose(eff["total_conversion_losses_kw"][0], 0.4)

    blocked_rc = thermal_rc_steady_state(np.array([0.4]), heatsink_temp_c=np.array([45.0]), allow_uncalibrated_demo=False)
    assert blocked_rc["status"] == "BLOCKED_MISSING_PARAMETERS"
    assert blocked_rc["tj_c"] is None

    cycles = extract_thermal_cycles_rainflow(np.array([0.0, 10.0, 2.0, 10.0, 0.0]))
    assert not cycles.empty
    assert np.isclose(cycles["range_c"].max(), 10.0)

    fatigue_blocked = compute_igbt_fatigue(cycles, fatigue_curve_params=None)
    assert fatigue_blocked["status"] == "BLOCKED_MISSING_FATIGUE_CURVE"

    drift = detect_drift_cusum_ewma(np.concatenate([np.zeros(40), np.full(40, 4.0)]))
    assert drift["cusum_flagged_count"] > 0 and drift["ewma_flagged_count"] > 0

    unc = uncertainty_and_sensitivity_analysis(
        lambda x: 2.0 * x["a"] + x["b"], {"a": 10.0, "b": 5.0}, {"a": 1.0, "b": 0.5}, n_mc=100
    )
    assert unc["ci_95_high"] > unc["ci_95_low"]


def test_multi_asset_module_isolation():
    pv = get_asset_module("PV_INVERTER")
    tx = get_asset_module("POWER_TRANSFORMER")
    bess = get_asset_module("BESS")
    assert pv.get_module_status() == "ACTIVE_VALIDATED"
    assert tx.get_module_status() == "DEVELOPMENT_UNCONFIGURED"
    assert bess.get_module_status() == "DEVELOPMENT_UNCONFIGURED"
    assert tx.validate_evidence(pd.DataFrame(), {}, {}, [], 1.0)["evidence_status"] == "MODEL_NOT_APPLICABLE"
    assert bess.validate_evidence(pd.DataFrame(), {}, {}, [], 1.0)["evidence_status"] == "MODEL_NOT_APPLICABLE"


def test_aegmo_applicability_and_voi():
    df_zen = pd.DataFrame({"ac_power_kw": [5.0], "irradiance_wm2": [600.0], "ambient_temp_c": [25.0]})
    res = check_model_applicability(df_zen, asset_config={"rack_area_m2": 100.0, "fatigue_curve_available": False})
    status_map = {r["model_family"]: r["applicability_status"] for r in res}
    assert status_map["pv_power_physics_baseline"] == "SUPPORTED"
    assert status_map["thermal_ml_hybrid_suite"] == "MODEL_NOT_APPLICABLE"
    assert status_map["rainflow_igbt_fatigue"] == "MODEL_NOT_APPLICABLE"
    voi = rank_value_of_information(res)
    assert len(voi) >= 3 and voi[0]["voi_score"] >= voi[-1]["voi_score"]


def test_leakage_audit_dl_sequences_and_model_cards():
    # Verify leakage-free sequence builder respects inverter boundaries
    df_seq = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=30, freq="5min", tz="UTC"),
            "inverter_id": ["A"] * 15 + ["B"] * 15,
            "f1": np.arange(30, dtype=float),
            "target": np.arange(30, dtype=float),
        }
    )
    X_s, y_s, inv_s = make_leakage_free_sequences(df_seq, ["f1"], "target", seq_len=10)
    # 15 rows per inverter -> 6 windows per inverter = 12 total; no cross-inverter window
    assert len(X_s) == 12
    assert np.all(X_s[5, :, 0] <= 14.0) and np.all(X_s[6, :, 0] >= 15.0)

    # Check all Track A & Track B trained artifacts (classical, boosted, DL, uncertainty)
    for slug in [
        "physics_baseline",
        "ols_regressor",
        "linear_regressor",
        "lasso_regressor",
        "elasticnet_regressor",
        "rf_regressor",
        "et_regressor",
        "gb_regressor",
        "histgb_regressor",
        "xgb_regressor",
        "catboost_regressor",
        "lightgbm_regressor",
        "svr_regressor",
        "gpr_regressor",
        "hybrid_residual",
        "quantile_gb",
        "conformal_histgb",
        "lstm_dl",
        "gru_dl",
        "tcn_dl",
        "transformer_dl",
        "patchtst_dl",
    ]:
        cpath = ARTIFACTS_DIR / "zenodo_17775544" / f"zenodo_17775544__{slug}.card.json"
        assert cpath.exists(), f"Missing model card: {cpath}"
        card = json.loads(cpath.read_text(encoding="utf-8"))
        for leaked in EXCLUDED_LEAKAGE_FEATURES:
            assert leaked not in card["features"]


def test_track_c_ablation_b0_to_b8():
    pub = run_public_data_ablation_b0_b8(save_manifest=True)
    syn = run_aegmo_ablation_study(save_manifest=True)
    assert len(pub) == 9 and len(syn) == 9
    pub_m = {r["variant"]: r for r in pub}
    syn_m = {r["variant"]: r for r in syn}
    assert pub_m["B8"]["unsupported_conclusions"] == 0
    assert pub_m["B8"]["invalid_model_executions"] == 0
    # Non-oracle Track C: B8 avoids ground-truth cheating while strictly reducing unsupported & false conclusions vs B3
    assert syn_m["B8"]["invalid_model_executions"] == 0
    assert syn_m["B8"]["unsupported_conclusions"] < syn_m["B3"]["unsupported_conclusions"]
    assert syn_m["B8"]["correct_abstentions"] > syn_m["B3"]["correct_abstentions"]


def test_langgraph_supervisor_retry_lifecycle_and_reports(tmp_path):
    test_db = AegisDB(db_url=f"sqlite:///{tmp_path / 'test_aegis.db'}")
    synth_df = pd.read_csv(SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv", parse_dates=["timestamp"]).head(300).copy()
    # Corrupt sensor values (all NaN irradiance & heatsink) to force INSUFFICIENT_EVIDENCE & LangGraph retry gate!
    synth_df["irradiance_wm2"] = np.nan
    synth_df["heatsink_temp_c"] = np.nan

    test_db.register_dataset_and_assets(
        dataset_meta={
            "id": "synthetic_pv_benchmark",
            "name": "Synthetic Benchmark",
            "source_type": "SYNTHETIC_PROXY",
            "doi": None,
            "license": "Synthetic",
            "retrieved_utc": "2026-12-08T00:00:00Z",
            "raw_checksums_json": "{}",
            "processed_path": str(SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv"),
            "manifest_path": None,
            "row_count": len(synth_df),
            "start_timestamp": str(synth_df["timestamp"].min()),
            "end_timestamp": str(synth_df["timestamp"].max()),
            "provenance_summary_json": "{}",
        },
        signals_meta=[],
        quality_events=[],
        assets_meta=[{"id": "INV-01", "name": "INV-01"}],
    )
    for card_path in (ARTIFACTS_DIR / "synthetic_pv_benchmark").glob("*.card.json"):
        card = json.loads(card_path.read_text(encoding="utf-8"))
        test_db.register_model(
            {
                "id": card["id"],
                "name": card["name"],
                "version": card["version"],
                "category": card["category"],
                "dataset_id": card["dataset_id"],
                "target_name": card["target_name"],
                "target_provenance": card["target_provenance"],
                "features_json": json.dumps(card["features"]),
                "metrics_json": json.dumps(card["metrics"]),
                "validation_protocol": card["validation_protocol"],
                "artifact_path": card["artifact_path"],
                "limitations": card["limitations"],
                "trained_at": card["trained_at"],
            }
        )

    orch = InvestigationOrchestrator(db=test_db)
    assert "agent_5_evidence_gate" in orch.get_langgraph_mermaid()
    res = orch.run_investigation(synth_df, asset_id="INV-01", dataset_id="synthetic_pv_benchmark")
    assert res["evidence_record"]["evidence_status"] == "INSUFFICIENT_EVIDENCE"
    assert any("Retry" in ev["agent_name"] for ev in res["agent_events"])

    # RBAC check on model lifecycle promotion
    with pytest.raises(PermissionError):
        test_db.update_model_lifecycle("synthetic_pv_benchmark__rf_regressor", "APPROVED", "Eng", "Reliability Engineer")
    test_db.update_model_lifecycle("synthetic_pv_benchmark__rf_regressor", "APPROVED", "Lead", "Lead Reviewer")

    test_db.save_approval(res["investigation_id"], "INV-01", "Lead", "Lead Reviewer", "APPROVED", "Verified abstention")
    counts = test_db.count_rows()
    assert len(counts) == 20
    assert counts["investigations"] == 1 and counts["tool_executions"] >= 2

    for rep_type in REPORT_TYPES:
        payload = build_investigation_report_payload(res["investigation_id"], report_type=rep_type, db=test_db)
        assert export_report_pdf_bytes(payload).startswith(b"%PDF-")
    assert export_report_excel_bytes(payload)[:2] == b"PK"
    assert b"investigation_id" in export_report_csv_bytes(payload)


def test_fastapi_enterprise_endpoints_and_no_streamlit():
    import importlib
    from fastapi.testclient import TestClient
    from backend.app.main import app

    assert not (APP_ROOT / "app.py").exists(), "Legacy Streamlit app.py must be removed"
    assert not (APP_ROOT / "ui").exists(), "Legacy Streamlit ui/ directory must be removed"
    req_txt = (APP_ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "streamlit" not in req_txt.lower()

    client = TestClient(app)
    assert client.get("/health").json()["streamlit_removed"] is True
    assert client.get("/api/v1/overview").status_code == 200
    assert client.get("/api/v1/assets").status_code == 200
    assert client.get("/api/v1/analytics/performance?dataset_id=zenodo_17775544").status_code == 200
    assert client.get("/api/v1/analytics/thermal?dataset_id=zenodo_17775544").json()["junction_temp_supported"] is False
    assert client.get("/api/v1/aegmo?dataset_id=zenodo_17775544").status_code == 200
    assert client.get("/api/v1/models").json()["total"] == 59
    assert client.get("/api/v1/engineering/library").status_code == 200
    assert client.get("/api/v1/agents/management").status_code == 200
    assert client.get("/api/v1/audit").status_code == 200

    # Ensure mutating lifecycle endpoint blocks unauthenticated/Viewer roles
    assert client.post("/api/v1/model-lifecycle", json={"model_id": "zenodo_17775544__rf_regressor", "new_status": "APPROVED"}).status_code == 403
    assert importlib.util.find_spec("backend.app.main") is not None


def test_derating_efficiency_thermal_discrimination_and_approval_scope(tmp_path):
    from engineering.derating import (
        STATUS_NOT_AVAILABLE,
        analyze_inverter_derating,
        compute_efficiency_analysis,
        compute_parameter_health_table,
    )

    # 1. Exact reference case: Expected=10 kW, Actual=8 kW -> 20% derating, 2 kW loss
    ts = pd.date_range("2026-06-01 10:00", periods=10, freq="5min", tz="UTC")
    df_ref = pd.DataFrame({
        "timestamp": ts,
        "inverter_id": ["INV-T1"] * 10,
        "ac_power_kw": [8.0] * 10,
        "pred_power_hybrid": [10.0] * 10,
        "irradiance_wm2": [750.0] * 10,
        "ambient_temp_c": [28.0] * 10,
    })
    der = analyze_inverter_derating(df_ref, dataset_id="zenodo_17775544")
    assert der["supported"] is True
    assert np.isclose(der["latest_derating_pct"], 20.0)
    assert np.isclose(der["latest_power_loss_kw"], 2.0)
    assert der["event_count"] == 1
    # Missing thermal/DC/grid signals must yield FURTHER_INVESTIGATION_REQUIRED (NEVER auto-label thermal!)
    assert der["events"][0]["mechanism"] == "FURTHER_INVESTIGATION_REQUIRED"

    # 2. Missing DC power -> efficiency strictly NOT AVAILABLE
    eff_missing = compute_efficiency_analysis(df_ref, derating_frame=der["frame"], dataset_id="zenodo_17775544")
    assert eff_missing["supported"] is False
    assert eff_missing["status"] == STATUS_NOT_AVAILABLE

    # 3. Sensor quality gate low -> SENSOR_OR_DATA_QUALITY_PROBLEM
    df_bad_q = df_ref.copy()
    df_bad_q["cpdu_quality_q"] = 0.4
    der_q = analyze_inverter_derating(df_bad_q, dataset_id="zenodo_17775544")
    assert der_q["events"][0]["mechanism"] == "SENSOR_OR_DATA_QUALITY_PROBLEM"

    # 4. Zero / nighttime expected power (< 2 kW) -> NOT comparable (never division amplification)
    df_night = df_ref.copy()
    df_night["pred_power_hybrid"] = 0.0
    df_night["ac_power_kw"] = 0.0
    der_night = analyze_inverter_derating(df_night, dataset_id="zenodo_17775544")
    assert der_night["latest_derating_pct"] is None
    assert der_night["operating_status"] == "Insufficient Evidence"

    # 5. Parameter health classification marks missing telemetry honestly
    ph = compute_parameter_health_table(df_ref, dataset_id="zenodo_17775544")
    pmap = {p["parameter"]: p for p in ph["parameters"]}
    assert pmap["junction_temp_c"]["measurement_classification"] == STATUS_NOT_AVAILABLE
    assert pmap["dc_power_kw"]["measurement_classification"] == STATUS_NOT_AVAILABLE

    # 6. Approval scope enforcement: ENGINEERING_CONCLUSION blocked when evidence is unverified
    test_db = AegisDB(db_url=f"sqlite:///{tmp_path / 'scope_test.db'}")
    inv_row = {
        "id": "INVST-SCOPE-TEST",
        "asset_id": "INV-1",
        "asset_type": "PV_INVERTER",
        "dataset_id": "zenodo_17775544",
        "operating_mode": "Public Historical Data",
        "objective": "Scope test",
        "status": "COMPLETED",
        "evidence_status": "FURTHER_INVESTIGATION_REQUIRED",
        "supervisor_plan_json": "[]",
        "summary_json": "{}",
        "initiated_by": "Lead",
    }
    test_db.save_investigation_bundle(
        investigation=inv_row,
        agent_events=[],
        model_executions=[],
        evidence_record={"asset_id": "INV-1", "evidence_status": "FURTHER_INVESTIGATION_REQUIRED", "provenance_verified": True, "applicability_verified": True, "consistency_verified": True, "disagreement_score": 1.0, "checks_json": "[]", "missing_evidence_json": "[]", "rationale": "Test"},
        health_assessment={"asset_id": "INV-1", "risk_tier": "MODERATE", "risk_score": 50.0, "cpdu_gate_open": True, "evidence_status": "FURTHER_INVESTIGATION_REQUIRED", "findings_json": "[]", "limitations_json": "[]", "recommendations_json": "[]"},
    )
    with pytest.raises(ValueError):
        test_db.save_approval("INVST-SCOPE-TEST", "INV-1", "Lead", "Lead Reviewer", "APPROVED", "Bad conclusion", approval_scope="ENGINEERING_CONCLUSION")
    test_db.save_approval("INVST-SCOPE-TEST", "INV-1", "Lead", "Lead Reviewer", "APPROVED", "Approve follow-up inspection", approval_scope="INSPECTION_RECOMMENDATION")
    test_db.engine.dispose()
