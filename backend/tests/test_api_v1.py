"""Comprehensive FastAPI v1 API, RBAC, security, prediction & SSE regression tests."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

APP_ROOT = Path(__file__).resolve().parents[2]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend.app.main import app


client = TestClient(app)


def _login_headers(username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_api_all_read_endpoints_and_no_fabricated_coords():
    assert client.get("/health").json()["status"] == "ok"
    fleet = client.get("/api/v1/assets").json()
    assert fleet["coordinates_available"] is False
    assert "does not fabricate" in fleet["location_notice"].lower()

    assert client.get("/api/v1/assets/INV-1").status_code == 200
    assert client.get("/api/v1/assets/INV-1/signals").status_code == 200
    assert client.get("/api/v1/assets/INV-1/models").status_code == 200
    assert client.get("/api/v1/datasets").status_code == 200
    assert client.get("/api/v1/datasets/zenodo_17775544").status_code == 200
    assert client.get("/api/v1/datasets/zenodo_17775544/quality").status_code == 200
    assert client.get("/api/v1/analytics/performance?dataset_id=zenodo_17775544").status_code == 200
    assert client.get("/api/v1/analytics/model-comparison").status_code == 200
    assert client.get("/api/v1/analytics/data-quality?dataset_id=zenodo_17775544").status_code == 200
    assert client.get("/api/v1/analytics/reliability?dataset_id=zenodo_17775544").json()["weibull_survival_supported"] is False
    assert client.get("/api/v1/analytics/inspection").status_code == 200
    assert client.get("/api/v1/reports").status_code == 200
    assert client.get("/api/v1/approvals").status_code == 200
    assert client.get("/api/v1/model-lifecycle").status_code == 200

    # Engineering Realignment endpoints
    ov_z = client.get("/api/v1/overview?dataset_id=zenodo_17775544")
    assert ov_z.status_code == 200
    ov_j = ov_z.json()
    assert ov_j["kpis"]["conversion_efficiency"]["supported"] is False
    assert ov_j["kpis"]["igbt_thermal_condition"]["supported"] is False

    ov_s = client.get("/api/v1/overview?dataset_id=synthetic_pv_benchmark").json()
    assert ov_s["kpis"]["conversion_efficiency"]["supported"] is True
    assert "SYNTHETIC" in ov_s["kpis"]["igbt_thermal_condition"]["classification"]

    assert client.get("/api/v1/analytics/derating?dataset_id=zenodo_17775544").status_code == 200
    assert client.get("/api/v1/analytics/efficiency?dataset_id=synthetic_pv_benchmark").status_code == 200
    assert client.get("/api/v1/analytics/parameters?dataset_id=zenodo_17775544").status_code == 200
    assert client.get("/api/v1/alerts?dataset_id=zenodo_17775544").status_code == 200
    assert client.get("/api/v1/thresholds").status_code == 200

    tx_i = client.get("/api/v1/multi-asset/transformer-intelligence")
    assert tx_i.status_code == 200 and tx_i.json()["dataset_id"] == "transformer_etth2"
    bess_i = client.get("/api/v1/multi-asset/bess-intelligence?cell_id=B0005&soh_eol=70")
    assert bess_i.status_code == 200 and bess_i.json()["selected_cell"] == "B0005"
    beh_i = client.get("/api/v1/multi-asset/behaviour-discovery?dataset_id=zenodo_17775544")
    assert beh_i.status_code == 200 and len(beh_i.json()["regimes"]) == 4

    # v4 UI endpoints: zero simulated fallback leakage on MEASURED datasets, multi-asset parity, NOW-split forecast
    ov_pub = client.get("/api/v1/overview?dataset_id=zenodo_17775544").json()
    assert ov_pub["kpis"]["conversion_efficiency"]["simulated_preview"] is None
    assert ov_pub["kpis"]["igbt_thermal_condition"]["simulated_preview"] is None

    pctx = client.get("/api/v1/v4/portfolio-context").json()
    assert set(["PV_INVERTER", "POWER_TRANSFORMER", "BESS"]).issubset(set(pctx["asset_categories"]))
    assert pctx["provenance_taxonomy"] == ["MEASURED", "DERIVED", "PREDICTED", "SIMULATED", "UNKNOWN"]

    v4_pv = client.get("/api/v1/v4/asset-health-overview?dataset_id=zenodo_17775544&asset_category=PV_INVERTER").json()
    assert len(v4_pv["kpis"]) == 8
    th_card = next(c for c in v4_pv["kpis"] if c["key"] == "thermal_condition")
    assert th_card["available"] is False and th_card["provenance"] == "UNKNOWN"

    v4_tx = client.get("/api/v1/v4/asset-health-overview?asset_category=POWER_TRANSFORMER").json()
    rul_tx = next(c for c in v4_tx["kpis"] if c["key"] == "remaining_life_assessment")
    assert rul_tx["available"] is False and rul_tx["provenance"] == "UNKNOWN"

    v4_bess = client.get("/api/v1/v4/asset-health-overview?asset_category=BESS&asset_id=B0005").json()
    assert v4_bess["profile"]["asset_id"] == "B0005"

    fc = client.get("/api/v1/v4/derating-forecast-series?dataset_id=zenodo_17775544&asset_category=PV_INVERTER").json()
    assert fc["supported"] is True and len(fc["historical"]) > 0 and len(fc["forecast"]) == 6
    assert fc["forecast"][0]["timestamp"] > fc["now_timestamp"]

    imp = client.get("/api/v1/v4/impacting-parameters?dataset_id=zenodo_17775544&asset_category=PV_INVERTER").json()
    assert len(imp["parameters"]) > 0 and "why_this_prediction" in imp

    # Multi-resolution analytics hub: strict missing-input withholding on measured vs SIMULATED on synthetic
    hub_pub = client.get("/api/v1/v4/analytics-hub?dataset_id=zenodo_17775544&resolution=daily&corr_method=spearman").json()
    assert hub_pub["provenance"] == "MEASURED"
    assert hub_pub["thermal"]["thermal_supported"] is False
    assert hub_pub["efficiency"]["supported"] is False
    assert hub_pub["heatmaps"]["correlation"]["method"] == "spearman"
    assert len(hub_pub["rankings"]["severity_ranking"]) == 3

    hub_syn = client.get("/api/v1/v4/analytics-hub?dataset_id=synthetic_pv_benchmark&resolution=hourly").json()
    assert hub_syn["provenance"] == "SIMULATED"
    assert hub_syn["thermal"]["thermal_supported"] is True
    assert hub_syn["efficiency"]["supported"] is True
    assert len(hub_syn["persistent_anomalies"]["events"]) >= 1


def test_rbac_auth_prediction_and_isolated_module_rejection():
    eng_h = _login_headers("engineer", "aegis-engineer")
    lead_h = _login_headers("lead", "aegis-lead")
    viewer_h = _login_headers("viewer", "aegis-viewer")

    # Viewer cannot mutate lifecycle or run prediction
    assert client.post("/api/v1/model-lifecycle", json={"model_id": "zenodo_17775544__rf_regressor", "new_status": "DEPRECATED"}, headers=viewer_h).status_code == 403
    assert client.post("/api/v1/models/zenodo_17775544__rf_regressor/predict", json={}, headers=viewer_h).status_code == 403

    # Engineer cannot promote APPROVED or mark DEPRECATED
    assert client.post("/api/v1/model-lifecycle", json={"model_id": "zenodo_17775544__rf_regressor", "new_status": "APPROVED"}, headers=eng_h).status_code == 403
    assert client.post("/api/v1/model-lifecycle", json={"model_id": "zenodo_17775544__rf_regressor", "new_status": "DEPRECATED"}, headers=eng_h).status_code == 403

    # Engineer CAN execute tabular model prediction and inspect outputs
    pred_r = client.post("/api/v1/models/zenodo_17775544__rf_regressor/predict", json={"dataset_id": "zenodo_17775544", "asset_id": "INV-1", "limit_rows": 25}, headers=eng_h)
    assert pred_r.status_code == 200
    assert pred_r.json()["count"] == 25

    # Transformer & BESS modules reject investigation launch cleanly
    tx_r = client.post("/api/v1/investigations", json={"asset_id": "TX-1", "dataset_id": "zenodo_17775544", "asset_type": "POWER_TRANSFORMER"}, headers=eng_h)
    assert tx_r.status_code == 400
    assert "DEVELOPMENT_UNCONFIGURED" in tx_r.json()["detail"]

    # Lead Reviewer can authenticate settings update
    s_r = client.put("/api/v1/settings", json={"max_agent_steps": 12, "cpdu_window": 12, "cpdu_z": 2.5, "cpdu_pmin": 0.5, "cpdu_qmin": 0.7}, headers=lead_h)
    assert s_r.status_code == 200


def test_filesystem_path_redaction_in_api_responses():
    ds_txt = client.get("/api/v1/datasets").text
    assert "D:\\\\" not in ds_txt and "INTERNSHIP" not in ds_txt
    rep_txt = client.get("/api/v1/models").text
    assert "D:\\\\" not in rep_txt and "INTERNSHIP" not in rep_txt


def test_p0_hardening_corrupt_artifact_deprecated_block_and_fk_enforced(tmp_path):
    import json
    import shutil
    import sqlite3
    import pandas as pd
    from agents.orchestrator import InvestigationOrchestrator
    from config import ARTIFACTS_DIR, DB_PATH, PROCESSED_DATA_DIR
    from storage.db import AegisDB, ModelRecord

    tdb_p = tmp_path / "hardening.db"
    shutil.copy2(DB_PATH, tdb_p)
    tdb = AegisDB(db_url=f"sqlite:///{tdb_p}")

    # PRAGMA foreign_keys=ON verified
    with tdb.engine.connect() as conn:
        from sqlalchemy import text
        assert conn.execute(text("PRAGMA foreign_keys")).fetchone()[0] == 1

    # Corrupt artifact & DEPRECATED model handled cleanly without crashing
    bad_art = tmp_path / "bad.joblib"
    bad_art.write_bytes(b"INVALID_BYTES")
    tdb.update_model_lifecycle("zenodo_17775544__gb_regressor", "DEPRECATED", "Lead", "Lead Reviewer", "Deprecate")
    with tdb.Session() as s:
        m = s.get(ModelRecord, "zenodo_17775544__svr_regressor")
        m.artifact_path = str(bad_art)
        s.commit()

    df_z = pd.read_csv(PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv", parse_dates=["timestamp"]).head(150)
    res = InvestigationOrchestrator(db=tdb).run_investigation(df_z, asset_id="INV-1", dataset_id="zenodo_17775544")
    exec_map = {e["model_id"]: e for e in res["model_executions"]}
    assert exec_map["zenodo_17775544__gb_regressor"]["applicable"] is False
    assert "DEPRECATED" in exec_map["zenodo_17775544__gb_regressor"]["applicability_reason"]
    assert exec_map["zenodo_17775544__svr_regressor"]["applicable"] is False
    assert "checksum mismatch" in exec_map["zenodo_17775544__svr_regressor"]["applicability_reason"].lower() or "failed to load" in exec_map["zenodo_17775544__svr_regressor"]["applicability_reason"].lower()
    tdb.engine.dispose()


