"""Versioned REST & SSE endpoints (/api/v1/...) for AEGIS Asset Intelligence v3.1."""
from __future__ import annotations

import asyncio
import io
import json
import queue
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from agents.orchestrator import WORKFLOW_STATES, InvestigationOrchestrator
from asset_modules.registry import get_asset_module
from backend.app.core.cache import BACKEND_CACHE
from backend.app.core.security import (
    authenticate_user,
    get_current_user,
    issue_access_token,
    require_min_role,
)
from backend.app.schemas.api import (
    AlertAckRequest,
    ApprovalCreateRequest,
    InvestigationCreateRequest,
    LoginRequest,
    ModelLifecycleUpdateRequest,
    ModelPredictRequest,
    ReportGenerateRequest,
    SystemSettingsUpdateRequest,
    ThresholdPolicyUpdateRequest,
    TokenResponse,
)
from backend.app.services import engineering_service as esvc
from backend.app.services import platform_service as svc
from backend.app.services import v4_service as v4svc
from engineering.alerts import acknowledge_alert
from engineering.eol_registry import COMPONENT_EOL_REGISTRY, EOL_REGISTRY_VERSION, WARRANTY_VS_EOL_POLICY
from engineering.knowledge_graph import ENGINEERING_RELATIONSHIP_GRAPH, summarize_knowledge_graph
from engineering.registry import PARAMETER_REGISTRY_VERSION, VERSIONED_PARAMETER_REGISTRY, get_threshold_policy, save_threshold_policy
from config import DEFAULT_SAFETY_LIMITS, MANIFESTS_DATA_DIR, MAX_UPLOAD_MB, PROCESSED_DATA_DIR, REPORTS_DIR, ZENODO_CATALOG
from data.pipeline import run_canonical_pipeline
from data.prepare_public_data import acquire_zenodo_record
from reports.generator import REPORT_TYPES, build_investigation_report_payload
from storage.db import (
    AgentEvent,
    ApprovalRecord,
    AuditLog,
    Dataset,
    EvidenceRecord,
    HealthAssessment,
    Investigation,
    ModelExecution,
    ModelRecord,
    ModelVersion,
    ReportRecord,
    ToolExecution,
    get_db,
)

router = APIRouter(prefix="/api/v1")

_RUNTIME_SETTINGS: dict[str, Any] = dict(DEFAULT_SAFETY_LIMITS)


def _strip_paths(obj: Any) -> Any:
    """Redact local filesystem paths before returning records to external clients (Section 21)."""
    if isinstance(obj, dict):
        clean: dict[str, Any] = {}
        for k, v in obj.items():
            if k in ("processed_path", "manifest_path", "artifact_path", "file_path") and isinstance(v, str):
                clean[k] = Path(v).name
            else:
                clean[k] = _strip_paths(v)
        return clean
    if isinstance(obj, list):
        return [_strip_paths(x) for x in obj]
    return obj


# -------------------- Authentication, Health & Settings --------------------

@router.get("/health", tags=["Health"])
def api_v1_health():
    counts = get_db().count_rows()
    return {"status": "ok", "version": "3.1.0", "streamlit_removed": True, "database_entities": len(counts), "models_registered": counts.get("models", 0)}


@router.post("/auth/login", response_model=TokenResponse, tags=["Auth"])
def login(req: LoginRequest):
    user = authenticate_user(req.username, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    token = issue_access_token(user)
    get_db().log_audit(user["display_name"], user["role"], "USER_LOGIN", "auth", user["username"], {})
    return TokenResponse(access_token=token, username=user["username"], display_name=user["display_name"], role=user["role"])


@router.get("/auth/me", tags=["Auth"])
def whoami(user: dict[str, Any] = Depends(get_current_user)):
    return user


@router.get("/settings", tags=["System"])
def get_settings():
    return {
        "safety_limits": {
            **_RUNTIME_SETTINGS,
            "allow_plc_scada_write": False,
            "allow_autonomous_maintenance": False,
            "require_human_approval": True,
        },
        "database_tables": get_db().count_rows(),
    }


@router.put("/settings", tags=["System"])
def update_settings(req: SystemSettingsUpdateRequest, user: dict[str, Any] = Depends(require_min_role("Lead Reviewer"))):
    _RUNTIME_SETTINGS["max_agent_steps"] = req.max_agent_steps
    _RUNTIME_SETTINGS["cpdu_window"] = req.cpdu_window
    _RUNTIME_SETTINGS["cpdu_z"] = req.cpdu_z
    _RUNTIME_SETTINGS["cpdu_pmin"] = req.cpdu_pmin
    _RUNTIME_SETTINGS["cpdu_qmin"] = req.cpdu_qmin
    get_db().log_audit(user["display_name"], user["role"], "SYSTEM_SETTINGS_UPDATED", "settings", "global", req.model_dump())
    return {"status": "updated", "safety_limits": _RUNTIME_SETTINGS}


# -------------------- Overview & Assets --------------------

@router.get("/overview", tags=["Overview"])
def executive_overview(
    dataset_id: str = Query("zenodo_17775544"),
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
):
    return esvc.get_inverter_executive_overview(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)


@router.get("/overview/platform-summary", tags=["Overview"])
def platform_overview_summary(dataset_id: str = Query("zenodo_17775544")):
    return svc.get_executive_overview(dataset_id=dataset_id)


@router.get("/assets", tags=["Assets"])
def get_assets(asset_type: str | None = None, dataset_id: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    bundle = svc.list_assets_enriched()
    rows = bundle["assets"]
    if asset_type and asset_type != "ALL":
        rows = [r for r in rows if r["asset_type"] == asset_type]
    if dataset_id and dataset_id != "ALL":
        rows = [r for r in rows if r["dataset_id"] == dataset_id]
    start = (page - 1) * page_size
    return {
        "total": len(rows),
        "page": page,
        "page_size": page_size,
        "assets": rows[start : start + page_size],
        "coordinates_available": bundle["coordinates_available"],
        "location_notice": bundle["location_notice"],
        "module_summaries": bundle["module_summaries"],
    }


@router.get("/assets/{asset_id}", tags=["Assets"])
def get_asset_detail(asset_id: str):
    try:
        return _strip_paths(svc.get_asset_detail_bundle(asset_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/assets/{asset_id}/signals", tags=["Assets"])
def get_asset_signals(asset_id: str):
    try:
        bundle = svc.get_asset_detail_bundle(asset_id)
        return {"asset_id": asset_id, "signals": bundle["signals"]}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/assets/{asset_id}/models", tags=["Assets"])
def get_asset_models(asset_id: str):
    try:
        bundle = svc.get_asset_detail_bundle(asset_id)
        return {"asset_id": asset_id, "applicability": bundle["applicability"], "executions": bundle["model_executions"]}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# -------------------- Datasets --------------------

@router.get("/datasets", tags=["Datasets"])
def list_datasets():
    ds = _strip_paths(get_db().fetch_table(Dataset, limit=100))
    return {"datasets": ds, "optional_zenodo_catalog": [v for v in ZENODO_CATALOG.values() if not v["primary"]]}


@router.get("/datasets/{dataset_id}", tags=["Datasets"])
def get_dataset_detail(dataset_id: str):
    db = get_db()
    ds = db.fetch_table(Dataset, limit=1, filters={"id": dataset_id})
    if not ds:
        raise HTTPException(status_code=404, detail=f"Dataset `{dataset_id}` not found.")
    reg_p = MANIFESTS_DATA_DIR / f"parameter_registry_{dataset_id}.json"
    align_p = MANIFESTS_DATA_DIR / "weather_alignment_17775544.json"
    ext_p = MANIFESTS_DATA_DIR / "independent_validation_report.json"
    return {
        "dataset": _strip_paths(ds[0]),
        "parameter_registry": json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else [],
        "weather_alignment": json.loads(align_p.read_text(encoding="utf-8")) if (dataset_id == "zenodo_17775544" and align_p.exists()) else None,
        "external_validation": json.loads(ext_p.read_text(encoding="utf-8")) if ext_p.exists() else None,
    }


@router.get("/datasets/{dataset_id}/quality", tags=["Datasets"])
def get_dataset_quality(dataset_id: str, asset_id: str | None = None, signal_name: str | None = None):
    try:
        return _strip_paths(svc.get_data_quality_centre(dataset_id=dataset_id, asset_id=asset_id, signal_name=signal_name))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/datasets/upload", tags=["Datasets"])
async def upload_dataset(
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(require_min_role("Reliability Engineer")),
):
    fname = Path(file.filename or "upload.csv").name
    ext = Path(fname).suffix.lower()
    if ext not in (".csv", ".xlsx"):
        raise HTTPException(status_code=400, detail="Only .csv and .xlsx files are accepted.")
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_UPLOAD_MB:.0f} MB upload limit.")
    try:
        df = pd.read_excel(io.BytesIO(raw_bytes)) if ext == ".xlsx" else pd.read_csv(io.BytesIO(raw_bytes))
        res = run_canonical_pipeline(source_type="upload", upload_df=df, upload_name=fname, db=get_db())
        BACKEND_CACHE.invalidate()
        get_db().log_audit(user["display_name"], user["role"], "DATASET_UPLOADED", "datasets", res["manifest"]["dataset_id"], {"filename": fname, "rows": len(res["df"])})
        return {"dataset_id": res["manifest"]["dataset_id"], "summary": _strip_paths(res["manifest_summary"])}
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to normalize uploaded file: {exc}") from exc


@router.post("/datasets/optional/{record_id}", tags=["Datasets"])
def acquire_optional_zenodo(record_id: str, user: dict[str, Any] = Depends(require_min_role("Reliability Engineer"))):
    if record_id not in ZENODO_CATALOG or ZENODO_CATALOG[record_id].get("primary"):
        raise HTTPException(status_code=400, detail=f"Record `{record_id}` is not a configured optional benchmark.")
    try:
        res = acquire_zenodo_record(record_id=record_id, max_file_mb=25.0)
        return _strip_paths(res)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Optional acquisition failed cleanly: {exc}") from exc


# -------------------- Models & Prediction --------------------

@router.get("/models", tags=["Models"])
def list_models(dataset_id: str | None = None, category: str | None = None, lifecycle: str | None = None, search: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=200)):
    comp = svc.get_model_comparison(dataset_id=dataset_id)
    rows = comp["models"]
    if category and category != "ALL":
        rows = [r for r in rows if r["category"] == category]
    if lifecycle and lifecycle != "ALL":
        rows = [r for r in rows if r["lifecycle"] == lifecycle]
    if search:
        s = search.lower()
        rows = [r for r in rows if s in r["model_id"].lower() or s in r["name"].lower() or s in r["category"].lower()]
    start = (page - 1) * page_size
    return {"total": len(rows), "page": page, "page_size": page_size, "models": _strip_paths(rows[start : start + page_size])}


@router.get("/models/{model_id}", tags=["Models"])
def get_model_detail(model_id: str):
    comp = svc.get_model_comparison()
    match = next((m for m in comp["models"] if m["model_id"] == model_id), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"Model `{model_id}` not found.")
    versions = _strip_paths(get_db().fetch_table(ModelVersion, limit=30, filters={"model_id": model_id}))
    curves = [c for c in comp["dl_learning_curves"] if c["model_id"] == model_id]
    return {"model": _strip_paths(match), "versions": versions, "learning_curves": curves}


@router.get("/models/{model_id}/metrics", tags=["Models"])
def get_model_metrics(model_id: str):
    rows = get_db().fetch_table(ModelRecord, limit=1, filters={"id": model_id})
    if not rows:
        raise HTTPException(status_code=404, detail=f"Model `{model_id}` not found.")
    return {"model_id": model_id, "metrics": json.loads(rows[0]["metrics_json"]), "validation_protocol": rows[0]["validation_protocol"]}


@router.post("/models/{model_id}/predict", tags=["Models"])
def run_model_predict(model_id: str, req: ModelPredictRequest, user: dict[str, Any] = Depends(require_min_role("Reliability Engineer"))):
    try:
        res = svc.predict_with_model(
            model_id=model_id,
            dataset_id=req.dataset_id,
            asset_id=req.asset_id,
            features_input=req.features_input,
            limit_rows=req.limit_rows,
        )
        get_db().log_audit(user["display_name"], user["role"], "MODEL_INFERENCE_EXECUTED", "models", model_id, {"count": res["count"]})
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# -------------------- Investigations (+ SSE) --------------------

@router.post("/investigations", tags=["Investigations"])
def create_investigation(req: InvestigationCreateRequest, user: dict[str, Any] = Depends(require_min_role("Reliability Engineer"))):
    try:
        res = svc.run_live_investigation(req.model_dump(), initiated_by=user["display_name"])
        return _strip_paths(res)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/investigations/stream", tags=["Investigations"])
async def stream_investigation(
    asset_id: str,
    dataset_id: str,
    asset_type: str = "PV_INVERTER",
    objective: str = "Assess operational health, AEGMO model agreement, and evidence status.",
    operating_mode: str = "Public Historical Data",
    user: dict[str, Any] = Depends(require_min_role("Reliability Engineer")),
):
    q_events: queue.Queue[dict[str, Any] | None] = queue.Queue()
    final_holder: dict[str, Any] = {}

    def _run_bg() -> None:
        try:
            res = svc.run_live_investigation(
                {
                    "asset_id": asset_id,
                    "dataset_id": dataset_id,
                    "asset_type": asset_type,
                    "objective": objective,
                    "operating_mode": operating_mode,
                },
                initiated_by=user["display_name"],
                on_step=lambda ev: q_events.put({"type": "step", "event": ev}),
            )
            final_holder["result"] = _strip_paths(res)
        except Exception as exc:
            q_events.put({"type": "error", "detail": str(exc)})
        finally:
            q_events.put(None)

    threading.Thread(target=_run_bg, daemon=True).start()

    async def _gen():
        while True:
            try:
                item = q_events.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.05)
                continue
            if item is None:
                if "result" in final_holder:
                    yield f"data: {json.dumps({'type': 'completed', 'investigation_id': final_holder['result']['investigation_id'], 'evidence_status': final_holder['result']['evidence_record']['evidence_status']}, default=str)}\n\n"
                break
            yield f"data: {json.dumps(item, default=str)}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.get("/investigations", tags=["Investigations"])
def list_investigations(dataset_id: str | None = None, evidence_status: str | None = None, limit: int = Query(50, ge=1, le=200)):
    invs = get_db().fetch_table(Investigation, limit=limit, filters={"dataset_id": dataset_id} if dataset_id and dataset_id != "ALL" else None)
    if evidence_status and evidence_status != "ALL":
        invs = [i for i in invs if i["evidence_status"] == evidence_status]
    return {"investigations": invs}


@router.get("/investigations/{investigation_id}", tags=["Investigations"])
def get_investigation_detail(investigation_id: str):
    db = get_db()
    invs = db.fetch_table(Investigation, limit=1, filters={"id": investigation_id})
    if not invs:
        raise HTTPException(status_code=404, detail=f"Investigation `{investigation_id}` not found.")
    events = sorted(db.fetch_table(AgentEvent, limit=50, filters={"investigation_id": investigation_id}), key=lambda x: x["step_index"])
    tools = db.fetch_table(ToolExecution, limit=50, filters={"investigation_id": investigation_id})
    execs = db.fetch_table(ModelExecution, limit=100, filters={"investigation_id": investigation_id})
    ev_recs = db.fetch_table(EvidenceRecord, limit=5, filters={"investigation_id": investigation_id})
    ha_recs = db.fetch_table(HealthAssessment, limit=5, filters={"investigation_id": investigation_id})
    approvals = db.fetch_table(ApprovalRecord, limit=20, filters={"investigation_id": investigation_id})
    return {
        "investigation": invs[0],
        "agent_events": events,
        "tool_executions": tools,
        "model_executions": execs,
        "evidence_record": ev_recs[0] if ev_recs else None,
        "health_assessment": ha_recs[0] if ha_recs else None,
        "approvals": approvals,
        "langgraph_mermaid": InvestigationOrchestrator(db=db).get_langgraph_mermaid(),
    }


@router.get("/investigations/{investigation_id}/events", tags=["Investigations"])
def get_investigation_events(investigation_id: str):
    events = sorted(get_db().fetch_table(AgentEvent, limit=50, filters={"investigation_id": investigation_id}), key=lambda x: x["step_index"])
    tools = get_db().fetch_table(ToolExecution, limit=50, filters={"investigation_id": investigation_id})
    return {"investigation_id": investigation_id, "agent_events": events, "tool_executions": tools}


@router.get("/investigations/{investigation_id}/evidence", tags=["Investigations"])
def get_investigation_evidence(investigation_id: str):
    recs = get_db().fetch_table(EvidenceRecord, limit=5, filters={"investigation_id": investigation_id})
    if not recs:
        raise HTTPException(status_code=404, detail=f"Evidence record for `{investigation_id}` not found.")
    return recs[0]


@router.post("/investigations/{investigation_id}/approve", tags=["Investigations"])
def approve_investigation(investigation_id: str, req: ApprovalCreateRequest, user: dict[str, Any] = Depends(require_min_role("Reliability Engineer"))):
    db = get_db()
    if not db.fetch_table(Investigation, limit=1, filters={"id": investigation_id}):
        raise HTTPException(status_code=404, detail=f"Investigation `{investigation_id}` not found.")
    try:
        db.save_approval(
            investigation_id,
            req.asset_id,
            user["display_name"],
            user["role"],
            req.decision,
            req.comments,
            approval_scope=req.approval_scope,
        )
        BACKEND_CACHE.invalidate("eng_bundle::")
        return {
            "status": "recorded",
            "investigation_id": investigation_id,
            "decision": req.decision,
            "approval_scope": req.approval_scope,
            "actor": user["display_name"],
        }
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# -------------------- Analytics, AEGMO, Agents, Engineering Library --------------------

@router.get("/analytics/performance", tags=["Analytics"])
def analytics_performance(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None, date_start: str | None = None, date_end: str | None = None):
    try:
        return svc.get_performance_analytics(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/analytics/thermal", tags=["Analytics"])
def analytics_thermal(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None, date_start: str | None = None, date_end: str | None = None):
    return esvc.get_thermal_workspace_enriched(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)


@router.get("/analytics/derating", tags=["Analytics"])
def analytics_derating(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None, date_start: str | None = None, date_end: str | None = None):
    return _strip_paths(esvc.get_derating_workspace(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end))


@router.get("/analytics/efficiency", tags=["Analytics"])
def analytics_efficiency(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None, date_start: str | None = None, date_end: str | None = None):
    return esvc.get_efficiency_workspace(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)


@router.get("/analytics/parameters", tags=["Analytics"])
def analytics_parameters(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None, date_start: str | None = None, date_end: str | None = None):
    return esvc.get_parameter_monitoring_workspace(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)


@router.get("/alerts", tags=["Alerts"])
def get_engineering_alerts(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None, date_start: str | None = None, date_end: str | None = None):
    return esvc.get_alerts_workspace(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)


@router.post("/alerts/{alert_id}/acknowledge", tags=["Alerts"])
def acknowledge_engineering_alert(alert_id: str, req: AlertAckRequest, user: dict[str, Any] = Depends(require_min_role("Reliability Engineer"))):
    try:
        rec = acknowledge_alert(alert_id, req.decision, user["display_name"], user["role"], req.notes)
        BACKEND_CACHE.invalidate("eng_bundle::")
        return {"status": "updated", "record": rec}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/thresholds", tags=["System"])
def get_governed_thresholds():
    return get_threshold_policy()


@router.put("/thresholds", tags=["System"])
def update_governed_thresholds(req: ThresholdPolicyUpdateRequest, user: dict[str, Any] = Depends(require_min_role("Lead Reviewer"))):
    updated = save_threshold_policy(req.model_dump())
    BACKEND_CACHE.invalidate("eng_bundle::")
    get_db().log_audit(user["display_name"], user["role"], "THRESHOLD_POLICY_UPDATED", "thresholds", updated.get("policy_version", "1.0.0"), req.model_dump())
    return {"status": "updated", "threshold_policy": updated}


@router.get("/analytics/model-comparison", tags=["Analytics"])
def analytics_model_comparison(dataset_id: str | None = None):
    return _strip_paths(svc.get_model_comparison(dataset_id=dataset_id))


@router.get("/analytics/data-quality", tags=["Analytics"])
def analytics_data_quality(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None, signal_name: str | None = None):
    return _strip_paths(svc.get_data_quality_centre(dataset_id=dataset_id, asset_id=asset_id, signal_name=signal_name))


@router.get("/analytics/reliability", tags=["Analytics"])
def analytics_reliability(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None):
    return svc.get_reliability_dashboard(dataset_id=dataset_id, asset_id=asset_id)


@router.get("/analytics/inspection", tags=["Analytics"])
def analytics_inspection(dataset_id: str | None = None):
    db = get_db()
    ha = db.fetch_table(HealthAssessment, limit=200)
    invs = {i["id"]: i for i in db.fetch_table(Investigation, limit=200)}
    approvals = db.fetch_table(ApprovalRecord, limit=200)
    app_by_inv = {a["investigation_id"]: a for a in approvals}
    rows = []
    for h in ha:
        inv = invs.get(h["investigation_id"], {})
        if dataset_id and dataset_id != "ALL" and inv.get("dataset_id") != dataset_id:
            continue
        risk = float(h["risk_score"])
        prob_score = round(min(5.0, max(1.0, risk / 20.0)), 2)
        conseq_score = 4.0 if h["cpdu_gate_open"] else 2.5
        ap = app_by_inv.get(h["investigation_id"])
        rows.append({
            "investigation_id": h["investigation_id"],
            "asset_id": h["asset_id"],
            "dataset_id": inv.get("dataset_id"),
            "risk_score": risk,
            "risk_tier": h["risk_tier"],
            "probability_score": prob_score,
            "consequence_score": conseq_score,
            "cpdu_gate_open": h["cpdu_gate_open"],
            "evidence_status": h["evidence_status"],
            "recommendations": json.loads(h.get("recommendations_json") or "[]"),
            "approval_status": ap["decision"] if ap else "PENDING_HUMAN_REVIEW",
            "approval_scope": ap.get("approval_scope", "INSPECTION_RECOMMENDATION") if ap else "UNREVIEWED",
            "conclusion_approvable": h["evidence_status"] in ("SUPPORTED", "SUPPORTED_WITH_LIMITATIONS"),
        })
    rows.sort(key=lambda r: -r["risk_score"])
    return {
        "scoring_formula": "advisory_probability = clip(risk_score / 20, 1..5); advisory_consequence = 4.0 if cpdu_gate_open else 2.5 (NOT a calibrated PoF).",
        "queue": rows,
    }


@router.get("/aegmo", tags=["AEGMO"])
def aegmo_engine(dataset_id: str = Query("zenodo_17775544"), asset_id: str | None = None):
    return svc.get_aegmo_overview(dataset_id=dataset_id, asset_id=asset_id)


@router.get("/engineering/library", tags=["Engineering"])
def engineering_library():
    return svc.get_engineering_library()


@router.get("/agents/management", tags=["Agents"])
def agent_management():
    db = get_db()
    orch = InvestigationOrchestrator(db=db)
    tools = db.fetch_table(ToolExecution, limit=100)
    events = db.fetch_table(AgentEvent, limit=100)
    specs = [
        {"agent_id": "Agent 0", "name": "Supervisor / Orchestrator", "responsibility": "Dependency-aware plan orchestration, step budget, retry escalation & 16-state checkpointing"},
        {"agent_id": "Agent 1", "name": "Data Intelligence Agent", "responsibility": "Dynamic signal discovery, units, timestamps, provenance lookup & quality event count"},
        {"agent_id": "Agent 2", "name": "Sensor Reliability Agent", "responsibility": "MAD spike detection, stuck-sensor checks, CUSUM/EWMA drift & Q_t quality score"},
        {"agent_id": "Agent 3", "name": "Operating Context Agent", "responsibility": "Loading, irradiance, ambient temperature, SOC & operating regime comparability"},
        {"agent_id": "Agent 4a", "name": "Asset Identification & Model Applicability Agent", "responsibility": "Signals/params gating, chemistry/module isolation & EOL eligibility before execution"},
        {"agent_id": "Agent 4b", "name": "Engineering Investigation Agent", "responsibility": "Deterministic PV/Transformer/BESS physics, capability derating P_available & VOI ranking"},
        {"agent_id": "Agent 4c", "name": "Model Selection & Forecasting Agent", "responsibility": "Experiment-report-driven model selection, uncertainty extraction & CPDU trace"},
        {"agent_id": "Agent 5", "name": "Evidence Verification & CPDU Gate Agent", "responsibility": "Non-bypassable 6-gate CPDU state filter, disagreement check & formal abstention gate"},
        {"agent_id": "Agent 6a", "name": "Health, Ageing & RUL Assessment Agent", "responsibility": "Component ageing aggregation, gated RUL / NOT_ESTIMABLE handling & risk scoring"},
        {"agent_id": "Agent 6b", "name": "Report Generation & Human Review Agent", "responsibility": "Traceable findings synthesis & routing recommendations to engineer review (zero OT actuation)"},
    ]
    return {
        "agent_specs": specs,
        "workflow_states": list(WORKFLOW_STATES),
        "langchain_tools": ["tool_inspect_dataset_schema", "tool_evaluate_cusum_ewma_drift", "tool_rank_voi_recommendations", "tool_evaluate_eol_gate"],
        "langgraph_mermaid": orch.get_langgraph_mermaid(),
        "recent_tool_executions": tools[:50],
        "recent_agent_events": events[:50],
        "safety_limits": _RUNTIME_SETTINGS,
    }


@router.get("/multi-asset/eol-warranty", tags=["Multi-Asset Engineering"])
def get_multi_asset_eol_warranty():
    return {
        "version": EOL_REGISTRY_VERSION,
        "criteria": COMPONENT_EOL_REGISTRY,
        "warranty_policy": WARRANTY_VS_EOL_POLICY,
    }


@router.get("/multi-asset/parameter-registry", tags=["Multi-Asset Engineering"])
def get_multi_asset_parameter_registry():
    return {
        "version": PARAMETER_REGISTRY_VERSION,
        "parameters": VERSIONED_PARAMETER_REGISTRY,
    }


@router.get("/multi-asset/experiments", tags=["Multi-Asset Engineering"])
def get_multi_asset_experiments():
    p = MANIFESTS_DATA_DIR / "multi_asset_experiments_report.json"
    if not p.exists():
        return {"status": "NOT_RUN", "message": "Run `python -m training.experiments` to generate experiment outputs."}
    return json.loads(p.read_text(encoding="utf-8"))


@router.get("/multi-asset/capability-summary", tags=["Multi-Asset Engineering"])
def get_multi_asset_capability_summary():
    out: dict[str, Any] = {}
    # 1. Transformer on ETTh2 public telemetry (unconfigured nameplate -> honest UNAVAILABLE/QUALIFIED state)
    etth2_p = PROCESSED_DATA_DIR / "transformer_etth2" / "canonical_hourly.csv"
    if etth2_p.exists():
        tdf = pd.read_csv(etth2_p).tail(200)
        out["POWER_TRANSFORMER"] = get_asset_module("POWER_TRANSFORMER").run_engineering_analysis(tdf, asset_config={})
    # 2. BESS on NASA PCoE public cycling telemetry
    bess_p = PROCESSED_DATA_DIR / "bess_nasa_22964185" / "canonical_cycles.csv"
    if bess_p.exists():
        bdf = pd.read_csv(bess_p)
        b05 = bdf[bdf["cell_id"] == "B0005"].copy()
        b05["timestamp"] = pd.date_range("2020-01-01", periods=len(b05), freq="D")
        out["BESS_B0005"] = get_asset_module("BESS").run_engineering_analysis(
            b05, asset_config={"chemistry": "NASA_LCO_18650", "nominal_capacity_ah": 2.0, "soh_eol_threshold_pct": 70.0}
        )
    return out


@router.get("/multi-asset/knowledge-graph", tags=["Multi-Asset Engineering"])
def get_multi_asset_knowledge_graph():
    return {
        "version": ENGINEERING_RELATIONSHIP_GRAPH["version"],
        "summary": summarize_knowledge_graph(),
        "graph": ENGINEERING_RELATIONSHIP_GRAPH,
    }


@router.get("/multi-asset/transformer-intelligence", tags=["Multi-Asset Engineering"])
def get_multi_asset_transformer_intelligence():
    from engineering.transformer import iec60076_7_dynamic_thermal, iec60076_7_insulation_ageing
    from engineering.capability import compute_transformer_loading_capability

    tx_mod = get_asset_module("POWER_TRANSFORMER")
    etth2_p = PROCESSED_DATA_DIR / "transformer_etth2" / "canonical_hourly.csv"
    exp_p = MANIFESTS_DATA_DIR / "multi_asset_experiments_report.json"
    exp_data = json.loads(exp_p.read_text(encoding="utf-8")).get("power_transformer", {}) if exp_p.exists() else {}

    if not etth2_p.exists():
        return {"status": "DATASET_MISSING", "experiments": exp_data}

    df = pd.read_csv(etth2_p)
    tail_df = df.tail(240).copy()
    step = max(1, len(df) // 240)
    sampled = df.iloc[::step].head(240).copy()

    # 1. Honest unconfigured audit (no invented nameplate / heat-run parameters)
    unconfigured = tx_mod.run_engineering_analysis(tail_df, asset_config={})

    # 2. Published Sierra Brava 1100 kVA KNAN scenario demonstration (explicitly labeled PUBLISHED_REFERENCE, NOT ETTh2 nameplate)
    hufl = pd.to_numeric(tail_df["hufl_high_useful_load"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
    q99 = float(np.percentile(np.maximum(hufl, 0.0), 99)) or 1.0
    k_load_proxy = np.clip(np.maximum(hufl, 0.0) / q99, 0.05, 1.35)
    # Use ETTh2 top_oil_temp_c minus illustrative 20 K gradient proxy only as boundary if ambient absent -> strictly labeled SCENARIO_PROXY
    amb_proxy = np.clip(pd.to_numeric(tail_df["top_oil_temp_c"], errors="coerce").to_numpy(dtype=float) - 18.0, -5.0, 45.0)
    sierra_cfg = {
        "rated_kva": 1100.0,
        "delta_theta_or_c": 45.0,
        "delta_theta_hr_c": 15.1,
        "k21": 2.32,
        "k22": 2.05,
        "tau_o_min": 266.8,
        "tau_w_min": 9.75,
        "y_winding_exp": 1.3,
        "cooling_mode": "KNAN",
        "insulation_type": "THERMALLY_UPGRADED",
        "top_oil_max_c": 105.0,
        "hotspot_max_c": 120.0,
    }
    th_scn = iec60076_7_dynamic_thermal(amb_proxy, k_load_proxy, dt_min=60.0, transformer_params=sierra_cfg)
    hs_arr = np.asarray(th_scn.get("hotspot_temp_c", []), dtype=float)
    age_scn = iec60076_7_insulation_ageing(hs_arr, dt_hours=1.0, insulation_type="THERMALLY_UPGRADED") if len(hs_arr) else {}
    cap_scn = compute_transformer_loading_capability(
        pd.DataFrame({"top_oil_temp_c": tail_df["top_oil_temp_c"], "winding_hotspot_temp_c": hs_arr if len(hs_arr) == len(tail_df) else tail_df["top_oil_temp_c"] + 15.0}),
        sierra_cfg,
    )

    series = []
    for _, row in sampled.iterrows():
        series.append({
            "timestamp": str(row["timestamp"]),
            "top_oil_temp_c": round(float(row["top_oil_temp_c"]), 3),
            "hufl_high_useful_load": round(float(row["hufl_high_useful_load"]), 3),
            "mufl_mid_useful_load": round(float(row["mufl_mid_useful_load"]), 3),
            "lufl_low_useful_load": round(float(row["lufl_low_useful_load"]), 3),
            "hull_high_useless_load": round(float(row["hull_high_useless_load"]), 3),
        })

    return {
        "asset_type": "POWER_TRANSFORMER",
        "dataset_id": "transformer_etth2",
        "provenance": "MEASURED_PUBLIC",
        "module_status": tx_mod.get_module_status(),
        "engine_readiness": tx_mod.get_engine_readiness(),
        "total_rows": int(len(df)),
        "time_range": {"start": str(df["timestamp"].iloc[0]), "end": str(df["timestamp"].iloc[-1])},
        "summary": {
            "latest_top_oil_temp_c": round(float(df["top_oil_temp_c"].iloc[-1]), 2),
            "max_top_oil_temp_c": round(float(df["top_oil_temp_c"].max()), 2),
            "min_top_oil_temp_c": round(float(df["top_oil_temp_c"].min()), 2),
            "mean_top_oil_temp_c": round(float(df["top_oil_temp_c"].mean()), 2),
            "latest_hufl_load": round(float(df["hufl_high_useful_load"].iloc[-1]), 2),
        },
        "supported_signals": tx_mod.get_supported_signals(),
        "required_parameters": tx_mod.get_required_parameters(),
        "unconfigured_analysis": unconfigured,
        "published_reference_scenario": {
            "provenance": "PUBLISHED_REFERENCE_SCENARIO_DO_NOT_CONFUSE_WITH_ETTH2_NAMEPLATE",
            "reference_source": "Sierra Brava 1100 kVA ONAN/KNAN Table 1 (IEC 60076-7) + ETTh2 tail-240h boundary proxy",
            "max_simulated_hotspot_c": th_scn.get("max_hotspot_c"),
            "mean_ageing_rate": age_scn.get("mean_ageing_rate"),
            "equivalent_ageing_hours": age_scn.get("equivalent_ageing_hours"),
            "loading_capability": cap_scn,
            "scenario_series": [
                {
                    "timestamp": str(tail_df["timestamp"].iloc[i]),
                    "measured_top_oil_c": round(float(tail_df["top_oil_temp_c"].iloc[i]), 2),
                    "scenario_top_oil_c": round(float(th_scn["top_oil_temp_c"][i]), 2),
                    "scenario_hotspot_c": round(float(th_scn["hotspot_temp_c"][i]), 2),
                }
                for i in range(0, len(tail_df), 4)
            ] if th_scn.get("status") == "OK" else [],
        },
        "telemetry_series": series,
        "experiments": exp_data,
    }


@router.get("/multi-asset/bess-intelligence", tags=["Multi-Asset Engineering"])
def get_multi_asset_bess_intelligence(
    cell_id: str = Query("B0005"),
    soh_eol: float = Query(70.0, ge=50.0, le=95.0),
):
    bess_mod = get_asset_module("BESS")
    bess_p = PROCESSED_DATA_DIR / "bess_nasa_22964185" / "canonical_cycles.csv"
    exp_p = MANIFESTS_DATA_DIR / "multi_asset_experiments_report.json"
    exp_data = json.loads(exp_p.read_text(encoding="utf-8")).get("bess", {}) if exp_p.exists() else {}

    if not bess_p.exists():
        return {"status": "DATASET_MISSING", "experiments": exp_data}

    df = pd.read_csv(bess_p)
    cells = sorted(df["cell_id"].unique().tolist())
    active_cell = cell_id if cell_id in cells else cells[0]

    cell_summaries = []
    for cid in cells:
        sub = df[df["cell_id"] == cid].sort_values("cycle_index")
        below = sub[sub["soh_pct"] <= soh_eol]
        eol_cyc = int(below["cycle_index"].iloc[0]) if not below.empty else None
        cell_summaries.append({
            "cell_id": cid,
            "cycles": int(len(sub)),
            "initial_soh_pct": round(float(sub["soh_pct"].iloc[0]), 2),
            "final_soh_pct": round(float(sub["soh_pct"].iloc[-1]), 2),
            "max_cell_temp_c": round(float(sub["cell_temp_max_c"].max()), 2),
            "eol_crossing_cycle": eol_cyc,
            "status": "EOL_CROSSED" if eol_cyc is not None else "ABOVE_EOL_CUTOFF",
        })

    cdf = df[df["cell_id"] == active_cell].sort_values("cycle_index").copy()
    cdf["timestamp"] = pd.date_range("2020-01-01", periods=len(cdf), freq="D")
    cdf["soc_pct"] = np.linspace(85.0, 25.0, len(cdf))
    latest_soh_frac = float(cdf["soh_pct"].iloc[-1]) / 100.0
    eng_res = bess_mod.run_engineering_analysis(
        cdf,
        asset_config={
            "chemistry": "NASA_LCO_18650",
            "nominal_capacity_ah": 2.0,
            "soh_eol_threshold_pct": float(soh_eol),
            "rated_power_kw": 0.008,
            "derating_k_t_per_c": 0.01,
            "derating_t0_c": 25.0,
            "derating_k_r": 0.5,
            "current_soh_q_frac": latest_soh_frac,
        },
    )

    cycles = []
    for _, row in cdf.iterrows():
        cycles.append({
            "cycle_index": int(row["cycle_index"]),
            "measured_capacity_ah": round(float(row["measured_capacity_ah"]), 4),
            "soh_pct": round(float(row["soh_pct"]), 2),
            "cell_temp_mean_c": round(float(row["cell_temp_mean_c"]), 2),
            "cell_temp_max_c": round(float(row["cell_temp_max_c"]), 2),
            "cell_voltage_min_v": round(float(row["cell_voltage_min_v"]), 3),
            "cell_voltage_mean_v": round(float(row["cell_voltage_mean_v"]), 3),
            "electrolyte_re_ohm": None if pd.isna(row["electrolyte_re_ohm"]) else round(float(row["electrolyte_re_ohm"]), 5),
            "charge_transfer_rct_ohm": None if pd.isna(row["charge_transfer_rct_ohm"]) else round(float(row["charge_transfer_rct_ohm"]), 5),
        })

    return {
        "asset_type": "BESS",
        "dataset_id": "bess_nasa_22964185",
        "provenance": "MEASURED_PUBLIC",
        "module_status": bess_mod.get_module_status(),
        "engine_readiness": bess_mod.get_engine_readiness(),
        "chemistry": "NASA PCoE 18650 LCO (2.0 Ah nominal, RT 24 C)",
        "cells": cells,
        "selected_cell": active_cell,
        "soh_eol_pct": float(soh_eol),
        "cell_summaries": cell_summaries,
        "engineering_analysis": eng_res,
        "cycle_series": cycles,
        "supported_signals": bess_mod.get_supported_signals(),
        "required_parameters": bess_mod.get_required_parameters(),
        "experiments": exp_data,
    }


@router.get("/multi-asset/behaviour-discovery", tags=["Multi-Asset Engineering"])
def get_multi_asset_behaviour_discovery(dataset_id: str = Query("zenodo_17775544")):
    from sklearn.cluster import KMeans
    from sklearn.preprocessing import StandardScaler

    z_csv = PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv"
    if not z_csv.exists():
        return {"status": "DATASET_MISSING"}

    df = pd.read_csv(z_csv, parse_dates=["timestamp"])
    day = df[df["irradiance_wm2"].fillna(0) >= 50.0].copy()
    feats = ["irradiance_wm2", "ambient_temp_c", "ac_power_kw", "wind_speed_ms"]
    sub = day.dropna(subset=feats).copy()

    # Deterministic 4-regime KMeans clustering in standardized daytime operating space
    scaler = StandardScaler()
    Xs = scaler.fit_transform(sub[feats].to_numpy(dtype=float))
    km = KMeans(n_clusters=4, random_state=42, n_init=10)
    sub["cluster"] = km.fit_predict(Xs)

    # Order clusters by mean irradiance so labels are deterministic & physically meaningful
    order = sub.groupby("cluster")["irradiance_wm2"].mean().sort_values().index.tolist()
    names = ["Low Irradiance / Ramp", "Moderate Cloudy Regime", "High Irradiance Nominal", "Peak Thermal Stress"]
    cmap = {cid: names[i] for i, cid in enumerate(order)}
    sub["regime_name"] = sub["cluster"].map(cmap)

    regime_summary = []
    for rname in names:
        g = sub[sub["regime_name"] == rname]
        if g.empty:
            continue
        p_norm = g["ac_power_kw"] / np.maximum(g["irradiance_wm2"], 50.0) * 1000.0
        regime_summary.append({
            "regime": rname,
            "samples": int(len(g)),
            "share_pct": round(100.0 * len(g) / max(1, len(sub)), 2),
            "mean_irradiance_wm2": round(float(g["irradiance_wm2"].mean()), 1),
            "mean_ambient_c": round(float(g["ambient_temp_c"].mean()), 2),
            "mean_ac_power_kw": round(float(g["ac_power_kw"].mean()), 2),
            "specific_ac_kw_per_kwm2": round(float(p_norm.mean()), 2),
        })

    # Inverter-to-inverter comparative yield & peer residual
    inv_comp = []
    fleet_med = sub["ac_power_kw"].median()
    for inv_id, g in sub.groupby("inverter_id"):
        inv_comp.append({
            "inverter_id": str(inv_id),
            "daytime_rows": int(len(g)),
            "mean_ac_power_kw": round(float(g["ac_power_kw"].mean()), 3),
            "p95_ac_power_kw": round(float(np.percentile(g["ac_power_kw"], 95)), 3),
            "median_delta_vs_fleet_kw": round(float(g["ac_power_kw"].median() - fleet_med), 3),
            "mean_ambient_c": round(float(g["ambient_temp_c"].mean()), 2),
        })

    # Sample scatter points for interactive irradiance-vs-power regime visualization (max 350 points)
    step = max(1, len(sub) // 350)
    scatter = [
        {
            "irradiance_wm2": round(float(r["irradiance_wm2"]), 1),
            "ac_power_kw": round(float(r["ac_power_kw"]), 3),
            "ambient_temp_c": round(float(r["ambient_temp_c"]), 2),
            "inverter_id": str(r["inverter_id"]),
            "regime": str(r["regime_name"]),
        }
        for _, r in sub.iloc[::step].head(350).iterrows()
    ]

    # Ambient temperature thermal sensitivity bins
    sub["temp_bin"] = pd.cut(sub["ambient_temp_c"], bins=[-10, 20, 26, 32, 60], labels=["<20 C", "20-26 C", "26-32 C", ">32 C"])
    temp_bins = []
    for tb, g in sub.groupby("temp_bin", observed=False):
        if len(g) == 0:
            continue
        hi_g = g[g["irradiance_wm2"] >= 600.0]
        temp_bins.append({
            "temp_bin": str(tb),
            "rows": int(len(g)),
            "mean_ac_kw_all": round(float(g["ac_power_kw"].mean()), 3),
            "mean_ac_kw_high_irr": round(float(hi_g["ac_power_kw"].mean()), 3) if not hi_g.empty else None,
        })

    return {
        "dataset_id": dataset_id,
        "provenance": "MEASURED_PUBLIC",
        "daytime_samples": int(len(sub)),
        "method": "Standardized KMeans (k=4, random_state=42) on measured [irradiance_wm2, ambient_temp_c, ac_power_kw, wind_speed_ms]",
        "regimes": regime_summary,
        "inverter_comparison": inv_comp,
        "thermal_sensitivity_bins": temp_bins,
        "scatter_points": scatter,
    }


# -------------------- Reports & Exports --------------------

@router.get("/reports", tags=["Reports"])
def list_reports():
    reps = _strip_paths(get_db().fetch_table(ReportRecord, limit=100))
    return {"report_types": REPORT_TYPES + ["AEGMO Evidence Report", "Executive Summary"], "reports": reps}


@router.post("/reports/generate", tags=["Reports"])
def generate_report(req: ReportGenerateRequest, user: dict[str, Any] = Depends(require_min_role("Reliability Engineer"))):
    try:
        out = svc.generate_and_persist_report(req.investigation_id, req.report_type, req.format, user["display_name"])
        return {
            "report_id": out["report_id"],
            "file_name": out["file_name"],
            "format": out["format"],
            "size_bytes": out["size_bytes"],
            "download_url": f"/api/v1/reports/{out['report_id']}/download",
            "preview": _strip_paths(out["payload"]),
        }
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/reports/{report_id}", tags=["Reports"])
def get_report_meta(report_id: str):
    rows = get_db().fetch_table(ReportRecord, limit=1, filters={"id": report_id})
    if not rows:
        raise HTTPException(status_code=404, detail=f"Report `{report_id}` not found.")
    preview = build_investigation_report_payload(rows[0]["investigation_id"], report_type=rows[0]["report_type"], db=get_db())
    return {"report": _strip_paths(rows[0]), "preview": _strip_paths(preview)}


@router.get("/reports/{report_id}/download", tags=["Reports"])
def download_report(report_id: str):
    rows = get_db().fetch_table(ReportRecord, limit=1, filters={"id": report_id})
    if not rows:
        raise HTTPException(status_code=404, detail=f"Report `{report_id}` not found.")
    fp = Path(rows[0]["file_path"])
    if not fp.exists() or fp.resolve().parent != REPORTS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Report file unavailable on server.")
    return FileResponse(path=str(fp), filename=fp.name, media_type="application/octet-stream")


# -------------------- Governance & Lifecycle --------------------

@router.get("/audit", tags=["Governance"])
def get_audit_log(actor: str | None = None, action: str | None = None, entity_id: str | None = None, limit: int = Query(150, ge=1, le=500)):
    logs = get_db().fetch_table(AuditLog, limit=limit)
    if actor:
        logs = [l for l in logs if actor.lower() in l["actor"].lower()]
    if action and action != "ALL":
        logs = [l for l in logs if l["action"] == action]
    if entity_id:
        logs = [l for l in logs if entity_id.lower() in l["entity_id"].lower()]
    return {"audit_log": logs}


@router.get("/approvals", tags=["Governance"])
def get_approvals(limit: int = Query(100, ge=1, le=300)):
    return {"approvals": get_db().fetch_table(ApprovalRecord, limit=limit)}


@router.get("/model-lifecycle", tags=["Governance"])
def get_model_lifecycle(limit: int = Query(150, ge=1, le=500)):
    return {"versions": _strip_paths(get_db().fetch_table(ModelVersion, limit=limit))}


@router.post("/model-lifecycle", tags=["Governance"])
def update_model_lifecycle(req: ModelLifecycleUpdateRequest, user: dict[str, Any] = Depends(require_min_role("Reliability Engineer"))):
    try:
        get_db().update_model_lifecycle(
            req.model_id,
            req.new_status,
            actor=user["display_name"],
            role=user["role"],
            notes=req.notes,
        )
        BACKEND_CACHE.invalidate("enriched::")
        return {"status": "updated", "model_id": req.model_id, "new_status": req.new_status, "actor": user["display_name"]}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# -------------------- v4 Redesign Multi-Asset Portfolio, Forecast NOW-Split & Impacting Parameters --------------------

@router.get("/v4/portfolio-context", tags=["AEGIS v4 UI"])
def v4_portfolio_context():
    return _strip_paths(v4svc.get_portfolio_context())


@router.get("/v4/asset-health-overview", tags=["AEGIS v4 UI"])
def v4_asset_health_overview(
    dataset_id: str = Query("zenodo_17775544"),
    asset_category: str = Query("ALL"),
    asset_id: str | None = None,
    site: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
    provenance_filter: str = Query("ALL"),
):
    return _strip_paths(
        v4svc.get_v4_asset_health_overview(
            dataset_id=dataset_id,
            asset_category=asset_category,
            asset_id=asset_id,
            site=site,
            date_start=date_start,
            date_end=date_end,
            provenance_filter=provenance_filter,
        )
    )


@router.get("/v4/derating-forecast-series", tags=["AEGIS v4 UI"])
def v4_derating_forecast_series(
    dataset_id: str = Query("zenodo_17775544"),
    asset_category: str = Query("PV_INVERTER"),
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
):
    return _strip_paths(
        v4svc.get_v4_derating_forecast_series(
            dataset_id=dataset_id,
            asset_category=asset_category,
            asset_id=asset_id,
            date_start=date_start,
            date_end=date_end,
        )
    )


@router.get("/v4/impacting-parameters", tags=["AEGIS v4 UI"])
def v4_impacting_parameters(
    dataset_id: str = Query("zenodo_17775544"),
    asset_category: str = Query("PV_INVERTER"),
    asset_id: str | None = None,
    target_metric: str = Query("derating"),
):
    return _strip_paths(
        v4svc.get_v4_impacting_parameters(
            dataset_id=dataset_id,
            asset_category=asset_category,
            asset_id=asset_id,
            target_metric=target_metric,
        )
    )


@router.get("/v4/analytics-hub", tags=["AEGIS v4 UI"])
def v4_analytics_hub(
    dataset_id: str = Query("zenodo_17775544"),
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
    resolution: str = Query("daily"),
    parameter: str = Query("ac_power_kw"),
    heatmap_metric: str = Query("ac_power_kw"),
    corr_method: str = Query("pearson"),
):
    return _strip_paths(
        v4svc.get_analytics_hub(
            dataset_id=dataset_id,
            asset_id=asset_id,
            date_start=date_start,
            date_end=date_end,
            resolution=resolution,
            parameter=parameter,
            heatmap_metric=heatmap_metric,
            corr_method=corr_method,
        )
    )


@router.get("/v4/fleet-intelligence", tags=["AEGIS v4 UI"])
def v4_fleet_intelligence(
    dataset_id: str = Query("zenodo_17775544"),
    asset_category: str = Query("PV_INVERTER"),
    date_start: str | None = None,
    date_end: str | None = None,
    resolution: str = Query("daily"),
):
    return _strip_paths(
        v4svc.get_v4_fleet_intelligence(
            dataset_id=dataset_id,
            asset_category=asset_category,
            date_start=date_start,
            date_end=date_end,
            resolution=resolution,
        )
    )


@router.get("/v4/shap-explainability", tags=["AEGIS v4 UI"])
def v4_shap_explainability(
    dataset_id: str = Query("zenodo_17775544"),
    model_id: str | None = None,
    asset_id: str | None = None,
    sample_index: int | None = None,
):
    return _strip_paths(
        v4svc.get_v4_shap_explainability(
            dataset_id=dataset_id,
            model_id=model_id,
            asset_id=asset_id,
            sample_index=sample_index,
        )
    )


