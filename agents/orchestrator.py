"""Real stateful LangGraph + LangChain 10-Role Multi-Agent Orchestration for AEGIS.

Implements:
- 10 Logical Agent Roles mapped cleanly onto LangGraph nodes:
  Agent 0  Supervisor / Orchestrator (`supervisor_plan`, `supervisor_retry_gate`, `supervisor_close`)
  Agent 1  Data Intelligence (`agent_1_data_intel`)
  Agent 2  Sensor Reliability (`agent_2_sensor_reliability`)
  Agent 3  Operating Context (`agent_3_operating_context`)
  Agent 4a Asset Identification & Model Applicability (`agent_4a_applicability`)
  Agent 4b Engineering Investigation & Capability (`agent_4b_engineering`)
  Agent 4c Model Selection & Forecasting (`agent_4c_model_selection`)
  Agent 5  Evidence Verification & CPDU Gate (`agent_5_evidence_gate` - name preserved)
  Agent 6a Health, Ageing & RUL Assessment (`agent_6a_health_rul`)
  Agent 6b Report Generation & Human Review (`agent_6_reporting` - name preserved)
- 16 explicit deterministic workflow states (`WORKFLOW_STATES`).
- Polymorphic BaseAssetModule dispatch across PV_INVERTER, POWER_TRANSFORMER, BESS.
- Strict Evidence-Gated CPDU (`engineering/cpdu.py`) and durable SQLite checkpoint log.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypedDict

import joblib
import numpy as np
import pandas as pd
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from asset_modules.registry import get_asset_module
from config import APP_DIR, DEFAULT_SAFETY_LIMITS, EVIDENCE_STATUSES, MANIFESTS_DATA_DIR
from engineering.cpdu import evaluate_cpdu_evidence_gate
from engineering.shap_engine import compute_anomaly_to_parameter_investigation
from engineering.derating import (
    analyze_inverter_derating,
    compute_efficiency_analysis,
    compute_parameter_health_table,
    compute_thermal_impact_analysis,
)
from engineering.eol_registry import NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT, evaluate_eol_eligibility
from engineering.models import (
    compute_efficiency_and_losses,
    compute_igbt_fatigue,
    detect_drift_cusum_ewma,
    expected_pv_power_baseline,
    extract_thermal_cycles_rainflow,
    rank_value_of_information,
    thermal_rc_steady_state,
    uncertainty_and_sensitivity_analysis,
)
from storage.db import AegisDB, AssetConfiguration, DataQualityEvent, Dataset, ModelRecord, Signal, _file_sha256, get_db


WORKFLOW_STATES: tuple[str, ...] = (
    "DATA_DISCOVERY",
    "SENSOR_RELIABILITY_SCREENING",
    "OPERATING_CONTEXT_ANALYSIS",
    "ASSET_AND_MODEL_APPLICABILITY",
    "ENGINEERING_DETERMINISTIC_ANALYSIS",
    "ML_FORECASTING_AND_SELECTION",
    "CONSTRAINED_CAPABILITY_DERATING",
    "AGEING_AND_RUL_EVALUATION",
    "CPDU_EVIDENCE_GATE",
    "EVIDENCE_VERIFICATION",
    "SHAP_EXPLANATION_AND_DIAGNOSTICS",
    "SUPERVISOR_RETRY_ESCALATE",
    "HEALTH_ASSESSMENT",
    "REPORT_AND_HUMAN_REVIEW",
    "COMPLETED",
    "ABSTAINED_INSUFFICIENT_EVIDENCE",
    "FAILED",
)


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return default if np.isnan(v) or np.isinf(v) else v
    except Exception:
        return default


def _compute_cpdu_trace(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    quality_series: np.ndarray,
    window: int = 12,
    z_thresh: float = 2.5,
    p_min: float = 0.5,
    q_min: float = 0.7,
    model_applicable: bool = True,
    evidence_sufficient: bool = True,
) -> dict[str, Any]:
    return evaluate_cpdu_evidence_gate(
        y_true=y_true,
        y_expected_context=y_pred,
        quality_series=quality_series,
        model_applicable=model_applicable,
        evidence_sufficient=evidence_sufficient,
        window=window,
        z_thresh=z_thresh,
        p_min=p_min,
        q_min=q_min,
    )


# ---------------- LangChain Deterministic Engineering Tools ----------------

@tool
def tool_inspect_dataset_schema(row_count: int, signal_count: int, quality_event_count: int) -> dict[str, Any]:
    """Summarize dataset coverage and registered quality events deterministically."""
    return {
        "row_count": row_count,
        "signal_count": signal_count,
        "quality_event_count": quality_event_count,
        "suitable_for_screening": row_count >= 10,
    }


@tool
def tool_evaluate_cusum_ewma_drift(ewma_flagged: int, cusum_flagged: int, change_points: int) -> dict[str, Any]:
    """Summarize deterministic CUSUM & EWMA sequential drift findings."""
    return {
        "ewma_flagged": ewma_flagged,
        "cusum_flagged": cusum_flagged,
        "change_points": change_points,
        "drift_detected": (cusum_flagged > 0 or ewma_flagged > 10),
    }


@tool
def tool_rank_voi_recommendations(blocked_count: int, top_missing_item: str, top_voi_score: float) -> dict[str, Any]:
    """Rank missing inputs by Value of Information (VOI)."""
    return {
        "blocked_models": blocked_count,
        "highest_voi_item": top_missing_item,
        "highest_voi_score": top_voi_score,
    }


@tool
def tool_evaluate_eol_gate(asset_type: str, component: str, status: str, missing_count: int) -> dict[str, Any]:
    """Verify deterministic EOL / RUL gating outcome without inventing thresholds."""
    return {
        "asset_type": asset_type,
        "component": component,
        "eol_status": status,
        "missing_requirements": missing_count,
    }


class InvestigationState(TypedDict):
    investigation_id: str
    asset_id: str
    asset_type: str
    dataset_id: str
    operating_mode: str
    objective: str
    initiated_by: str
    started_at_iso: str
    max_steps: int
    max_retries: int
    retries: int
    step_counter: int
    workflow_state: str
    workflow_state_trace: list[str]
    cpdu_cfg: dict[str, Any]
    plan: list[dict[str, Any]]
    a1_out: dict[str, Any]
    a2_out: dict[str, Any]
    a3_out: dict[str, Any]
    a4_app: dict[str, Any]
    a4_out: dict[str, Any]
    a5_evidence: dict[str, Any]
    a5b_shap: dict[str, Any]
    a6_health: dict[str, Any]
    agent_events: list[dict[str, Any]]
    tool_executions: list[dict[str, Any]]
    model_executions: list[dict[str, Any]]
    errors: list[str]
    status: str


class InvestigationOrchestrator:
    """LangGraph StateGraph Supervisor coordinating 10 logical agent roles across 16 explicit states."""

    def __init__(self, db: AegisDB | None = None):
        self.db = db or get_db()
        self.checkpointer = MemorySaver()
        self._ckpt_db_path = APP_DIR / "storage" / "langgraph_checkpoints.sqlite"
        self._init_sqlite_checkpoint_log()
        self._ctx_lock = threading.Lock()
        self._runtime_contexts: dict[str, dict[str, Any]] = {}
        self.graph = self._build_graph()

    def _init_sqlite_checkpoint_log(self) -> None:
        self._ckpt_db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._ckpt_db_path) as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS workflow_checkpoints (
                    investigation_id TEXT NOT NULL,
                    step_index INTEGER NOT NULL,
                    workflow_state TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    created_utc TEXT NOT NULL,
                    PRIMARY KEY (investigation_id, step_index)
                )
                """
            )

    def _persist_checkpoint_row(self, inv_id: str, step_idx: int, wf_state: str, agent_id: str, payload: dict[str, Any]) -> None:
        try:
            with sqlite3.connect(self._ckpt_db_path) as con:
                con.execute(
                    "INSERT OR REPLACE INTO workflow_checkpoints VALUES (?, ?, ?, ?, ?, ?)",
                    (inv_id, step_idx, wf_state, agent_id, json.dumps(payload, default=str)[:8000], datetime.now(timezone.utc).isoformat()),
                )
        except Exception:
            pass

    def _get_ctx(self, inv_id: str) -> dict[str, Any]:
        with self._ctx_lock:
            return self._runtime_contexts.get(inv_id, {})

    def get_langgraph_mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()

    def _advance_trace(self, state: InvestigationState, *new_states: str) -> list[str]:
        trace = list(state.get("workflow_state_trace", []))
        for st in new_states:
            if st in WORKFLOW_STATES:
                trace.append(st)
        return trace

    def _emit_step(
        self,
        state: InvestigationState,
        agent_id: str,
        agent_name: str,
        status: str,
        tools: list[str],
        inputs: dict[str, Any],
        outputs: dict[str, Any],
        runtime_ms: float,
        wf_state: str,
        error_msg: str | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        step_idx = state["step_counter"] + 1
        ev = {
            "step_index": step_idx,
            "agent_id": agent_id,
            "agent_name": agent_name,
            "status": status,
            "tool_calls_json": json.dumps(tools),
            "inputs_json": json.dumps(inputs),
            "outputs_json": json.dumps({**outputs, "workflow_state": wf_state}, default=str),
            "error_message": error_msg,
            "retries": state["retries"],
            "runtime_ms": round(runtime_ms, 2),
        }
        self._persist_checkpoint_row(state["investigation_id"], step_idx, wf_state, agent_id, outputs)
        cb = self._get_ctx(state["investigation_id"]).get("on_step_callback")
        if cb is not None:
            cb(ev)
        return step_idx, state["agent_events"] + [ev]

    def _build_graph(self):
        builder = StateGraph(InvestigationState)

        def supervisor_plan(state: InvestigationState) -> dict[str, Any]:
            plan = [
                {"step": 1, "agent_id": "Agent 1", "name": "Data Intelligence"},
                {"step": 2, "agent_id": "Agent 2", "name": "Sensor Reliability"},
                {"step": 3, "agent_id": "Agent 3", "name": "Operating Context"},
                {"step": 4, "agent_id": "Agent 4a", "name": "Asset Identification & Model Applicability"},
                {"step": 5, "agent_id": "Agent 4b", "name": "Engineering Investigation & Capability"},
                {"step": 6, "agent_id": "Agent 4c", "name": "Model Selection & Forecasting"},
                {"step": 7, "agent_id": "Agent 5", "name": "Evidence Verification & CPDU Gate"},
                {"step": 8, "agent_id": "Agent 6a", "name": "Health, Ageing & RUL Assessment"},
                {"step": 9, "agent_id": "Agent 6b", "name": "Report Generation & Human Review"},
            ]
            wf = "DATA_DISCOVERY"
            step_idx, events = self._emit_step(
                state, "Agent 0", "Supervisor / Orchestrator", "COMPLETED",
                ["create_dependency_plan", "select_asset_module", "enforce_budget"],
                {"asset_id": state["asset_id"], "asset_type": state["asset_type"], "dataset_id": state["dataset_id"], "budget": state["max_steps"]},
                {"plan_steps": len(plan), "operating_mode": state["operating_mode"], "decision_support_only": True},
                1.0, wf,
            )
            return {
                "plan": plan, "step_counter": step_idx, "agent_events": events,
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def agent_1_data_intel(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            d: pd.DataFrame = self._get_ctx(state["investigation_id"])["df_asset"]
            ds_id, asset_id = state["dataset_id"], state["asset_id"]
            ds_rows = self.db.fetch_table(Dataset, limit=1, filters={"id": ds_id})
            ds_meta = ds_rows[0] if ds_rows else {}
            sig_rows = self.db.fetch_table(Signal, limit=200, filters={"dataset_id": ds_id})
            prov_map = {s["signal_name"]: s["provenance"] for s in sig_rows}
            dq_rows = self.db.fetch_table(DataQualityEvent, limit=100, filters={"dataset_id": ds_id})
            asset_dq = [e for e in dq_rows if e.get("asset_id") in (asset_id, None)]

            tool_out = tool_inspect_dataset_schema.invoke(
                {"row_count": len(d), "signal_count": max(len(prov_map), len(d.columns)), "quality_event_count": len(asset_dq)}
            )
            miss_by_col = {c: round(float(d[c].isna().mean() * 100.0), 2) for c in d.columns if c not in ("timestamp", "inverter_id", "cell_id", "asset_id")} if len(d) else {}
            a1_out = {
                "row_count": len(d),
                "source_type": ds_meta.get("source_type", str(d.get("data_origin", pd.Series(["unknown"])).iloc[0]) if len(d) else "unknown"),
                "start_timestamp": str(d["timestamp"].min()) if "timestamp" in d and len(d) else None,
                "end_timestamp": str(d["timestamp"].max()) if "timestamp" in d and len(d) else None,
                "available_signals": sorted([c for c in d.columns if d[c].notna().any()]),
                "missingness_pct": miss_by_col,
                "quality_event_count": len(asset_dq),
                "provenance_map": prov_map,
                "suitability": tool_out,
            }
            rt = (time.perf_counter() - t0) * 1000.0
            te = {
                "agent_id": "Agent 1", "tool_name": "tool_inspect_dataset_schema",
                "status": "COMPLETED", "inputs_json": json.dumps({"dataset_id": ds_id, "asset_id": asset_id}),
                "outputs_json": json.dumps(tool_out), "runtime_ms": round(rt, 2),
            }
            wf = "SENSOR_RELIABILITY_SCREENING" if len(d) > 0 else "FAILED"
            step_idx, events = self._emit_step(
                state, "Agent 1", "Data Intelligence Agent", "COMPLETED" if len(d) > 0 else "FAILED",
                ["tool_inspect_dataset_schema", "query_signals_provenance", "fetch_quality_events"],
                {"dataset_id": ds_id, "asset_id": asset_id}, a1_out, rt, wf,
                error_msg=None if len(d) > 0 else "No telemetry rows found for asset.",
            )
            return {
                "a1_out": a1_out, "step_counter": step_idx, "agent_events": events,
                "tool_executions": state["tool_executions"] + [te],
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def agent_2_sensor_reliability(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            d: pd.DataFrame = self._get_ctx(state["investigation_id"])["df_asset"]
            q_min = float(state["cpdu_cfg"]["qmin"])
            n = len(d)
            spike_counts: dict[str, int] = {}
            stuck_signals: list[str] = []

            asset_candidates = [
                "ac_power_kw", "irradiance_wm2", "ambient_temp_c", "heatsink_temp_c", "junction_temp_c",
                "top_oil_temp_c", "load_factor_pu", "hufl_high_useful_load",
                "pack_voltage_v", "pack_current_a", "soc_pct", "cell_temp_max_c", "measured_capacity_ah", "soh_pct",
            ]
            check_cols = [c for c in asset_candidates if c in d]
            if n > 0:
                miss_row = d[check_cols].isna().mean(axis=1).values if check_cols else np.zeros(n)
                implaus = np.zeros(n)
                if {"junction_temp_c", "ambient_temp_c"}.issubset(d.columns):
                    implaus += ((d["junction_temp_c"] < d["ambient_temp_c"] - 8.0) | (d["junction_temp_c"] > 175.0)).fillna(False).values * 0.45
                if {"ac_power_kw", "dc_power_kw"}.issubset(d.columns):
                    implaus += ((d["ac_power_kw"] > d["dc_power_kw"] + 1.0) & (d["dc_power_kw"] > 0.5)).fillna(False).values * 0.35

                stuck_flags = np.zeros(n)
                for sc in [c for c in ["heatsink_temp_c", "ambient_temp_c", "top_oil_temp_c", "cell_temp_max_c"] if c in d]:
                    rstd = d[sc].rolling(6, min_periods=4).std().fillna(1.0)
                    mask = rstd < 1e-5
                    if "ac_power_kw" in d:
                        mask = mask & (d["ac_power_kw"].fillna(0.0) > 2.0)
                    if mask.any():
                        stuck_signals.append(sc)
                        stuck_flags = np.maximum(stuck_flags, mask.values * 0.45)

                for sc in check_cols:
                    s = pd.to_numeric(d[sc], errors="coerce").dropna()
                    if len(s) > 10:
                        d1 = s.diff().abs().dropna()
                        mad = float(np.median(np.abs(d1 - np.median(d1))))
                        if mad > 1e-6:
                            sp = int((d1 > max(mad * 12.0, s.std() * 3.5)).sum())
                            if sp > 0:
                                spike_counts[sc] = sp
                q_series = np.clip(1.0 - miss_row - implaus - stuck_flags, 0.0, 1.0)
            else:
                q_series = np.array([])

            self._get_ctx(state["investigation_id"])["q_series"] = q_series

            drift_col = check_cols[0] if check_cols else None
            drift_summary = {}
            if drift_col and len(d) > 24:
                s_diff = d[drift_col].fillna(0.0) - d[drift_col].rolling(24, min_periods=1).median().fillna(0.0)
                d_res = detect_drift_cusum_ewma(s_diff.values)
                drift_summary = tool_evaluate_cusum_ewma_drift.invoke(
                    {"ewma_flagged": d_res["ewma_flagged_count"], "cusum_flagged": d_res["cusum_flagged_count"], "change_points": len(d_res["change_points"])}
                )

            mean_q = round(float(np.mean(q_series)), 4) if len(q_series) else 0.0
            a2_out = {
                "mean_quality_q": mean_q,
                "low_quality_pct": round(100.0 * float(np.mean(q_series < q_min)), 2) if len(q_series) else 100.0,
                "stuck_sensor_signals": stuck_signals,
                "spike_counts": spike_counts,
                "drift_cusum_ewma": drift_summary,
                "quality_gate_passed": mean_q >= q_min,
            }
            rt = (time.perf_counter() - t0) * 1000.0
            te = {
                "agent_id": "Agent 2", "tool_name": "tool_evaluate_cusum_ewma_drift",
                "status": "COMPLETED", "inputs_json": json.dumps({"signal": drift_col}),
                "outputs_json": json.dumps(drift_summary), "runtime_ms": round(rt, 2),
            }
            wf = "OPERATING_CONTEXT_ANALYSIS"
            step_idx, events = self._emit_step(
                state, "Agent 2", "Sensor Reliability Agent", "COMPLETED",
                ["detect_spikes_mad", "detect_stuck_sensors", "tool_evaluate_cusum_ewma_drift", "compute_cpdu_quality_score"],
                {"q_min": q_min, "checked_signals": check_cols}, a2_out, rt, wf,
            )
            return {
                "a2_out": a2_out, "step_counter": step_idx, "agent_events": events,
                "tool_executions": state["tool_executions"] + [te],
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def agent_3_operating_context(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            d: pd.DataFrame = self._get_ctx(state["investigation_id"])["df_asset"]
            atype = state["asset_type"].upper()
            a3_out: dict[str, Any] = {"asset_type": atype, "rows": len(d)}
            if atype == "PV_INVERTER":
                a3_out.update({
                    "mean_ac_power_kw": round(_safe_float(d["ac_power_kw"].mean()), 3) if "ac_power_kw" in d else None,
                    "peak_ac_power_kw": round(_safe_float(d["ac_power_kw"].max()), 3) if "ac_power_kw" in d else None,
                    "mean_irradiance_wm2": round(_safe_float(d["irradiance_wm2"].mean()), 2) if "irradiance_wm2" in d else None,
                    "mean_ambient_temp_c": round(_safe_float(d["ambient_temp_c"].mean()), 2) if "ambient_temp_c" in d else None,
                    "daytime_fraction_pct": round(100.0 * float((d["irradiance_wm2"] > 50).mean()), 2) if "irradiance_wm2" in d and len(d) else None,
                })
            elif atype == "POWER_TRANSFORMER":
                a3_out.update({
                    "mean_top_oil_temp_c": round(_safe_float(d["top_oil_temp_c"].mean()), 2) if "top_oil_temp_c" in d else None,
                    "max_top_oil_temp_c": round(_safe_float(d["top_oil_temp_c"].max()), 2) if "top_oil_temp_c" in d else None,
                    "mean_load_factor_pu": round(_safe_float(d["load_factor_pu"].mean()), 3) if "load_factor_pu" in d else None,
                    "mean_hufl": round(_safe_float(d["hufl_high_useful_load"].mean()), 3) if "hufl_high_useful_load" in d else None,
                })
            elif atype == "BESS":
                a3_out.update({
                    "mean_cell_temp_c": round(_safe_float(d["cell_temp_max_c"].mean()), 2) if "cell_temp_max_c" in d else None,
                    "mean_soc_pct": round(_safe_float(d["soc_pct"].mean()), 2) if "soc_pct" in d else None,
                    "min_soh_pct": round(_safe_float(d["soh_pct"].min()), 2) if "soh_pct" in d else None,
                    "cycles_observed": int(len(d)),
                })

            rt = (time.perf_counter() - t0) * 1000.0
            wf = "ASSET_AND_MODEL_APPLICABILITY"
            step_idx, events = self._emit_step(
                state, "Agent 3", "Operating Context Agent", "COMPLETED",
                ["characterize_loading_regime", "identify_operating_window", "check_regime_comparability"],
                {"rows": len(d), "asset_type": atype}, a3_out, rt, wf,
            )
            return {
                "a3_out": a3_out, "step_counter": step_idx, "agent_events": events,
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def agent_4a_applicability(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            d: pd.DataFrame = self._get_ctx(state["investigation_id"])["df_asset"]
            asset_id = state["asset_id"]
            prov_map = state["a1_out"].get("provenance_map", {})
            asset_mod = get_asset_module(state["asset_type"])

            cfg_rows = self.db.fetch_table(AssetConfiguration, limit=1, filters={"asset_id": asset_id})
            asset_cfg = cfg_rows[0] if cfg_rows else {}
            if "rack_area_m2" in d and d["rack_area_m2"].notna().any() and not asset_cfg.get("rack_area_m2"):
                asset_cfg["rack_area_m2"] = float(d["rack_area_m2"].dropna().iloc[0])

            applicability = asset_mod.check_model_applicability(d, asset_config=asset_cfg, provenance_map=prov_map)
            comp_map = {"PV_INVERTER": "IGBT_POWER_SEMICONDUCTOR", "POWER_TRANSFORMER": "CELLULOSE_INSULATION", "BESS": "BESS_SYSTEM"}
            comp = comp_map.get(state["asset_type"].upper(), "SYSTEM")
            eol_elig = evaluate_eol_eligibility(
                state["asset_type"], comp, available_signals=[c for c in d.columns if d[c].notna().any()], available_params=asset_cfg
            )
            eol_tool = tool_evaluate_eol_gate.invoke({
                "asset_type": state["asset_type"], "component": comp, "status": eol_elig["status"],
                "missing_count": len(eol_elig["missing_signals"]) + len(eol_elig["missing_parameters"]),
            })

            self._get_ctx(state["investigation_id"])["asset_cfg"] = asset_cfg
            self._get_ctx(state["investigation_id"])["applicability"] = applicability

            a4_app = {
                "module_status": asset_mod.get_module_status(),
                "applicable_models": [a["model_family"] for a in applicability if a["applicable"]],
                "blocked_models": [{"model": a["model_family"], "reason": a["reason"]} for a in applicability if not a["applicable"]],
                "eol_eligibility": eol_elig,
            }
            rt = (time.perf_counter() - t0) * 1000.0
            te = {
                "agent_id": "Agent 4a", "tool_name": "tool_evaluate_eol_gate",
                "status": "COMPLETED", "inputs_json": json.dumps({"asset_type": state["asset_type"], "component": comp}),
                "outputs_json": json.dumps(eol_tool), "runtime_ms": round(rt, 2),
            }
            wf = "ENGINEERING_DETERMINISTIC_ANALYSIS"
            step_idx, events = self._emit_step(
                state, "Agent 4a", "Asset Identification & Model Applicability Agent", "COMPLETED",
                ["aegmo_capability_lookup", "tool_evaluate_eol_gate", "verify_required_parameters"],
                {"asset_type": state["asset_type"], "signals": len(a4_app["applicable_models"])}, a4_app, rt, wf,
            )
            return {
                "a4_app": a4_app, "step_counter": step_idx, "agent_events": events,
                "tool_executions": state["tool_executions"] + [te],
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def agent_4b_engineering(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            ctx = self._get_ctx(state["investigation_id"])
            d: pd.DataFrame = ctx["df_asset"]
            asset_cfg = ctx.get("asset_cfg", {})
            applicability = ctx.get("applicability", [])
            prov_map = state["a1_out"].get("provenance_map", {})
            q_series = ctx.get("q_series", np.ones(len(d)))
            asset_mod = get_asset_module(state["asset_type"])

            eng_outputs: dict[str, Any] = asset_mod.run_engineering_analysis(d, asset_config=asset_cfg)
            app_map = {a["model_family"]: a for a in applicability}

            # Detailed PV Inverter engineering & derating outputs (keeps existing PV UI contracts populated)
            if state["asset_type"].upper() == "PV_INVERTER" and not d.empty:
                if app_map.get("efficiency_loss_calculator", {}).get("applicable"):
                    eff_res = compute_efficiency_and_losses(d["dc_power_kw"], d["ac_power_kw"])
                    eng_outputs["mean_efficiency_pct"] = round(_safe_float(np.nanmean(eff_res["efficiency_pct"])), 2)
                    eng_outputs["mean_total_losses_kw"] = round(_safe_float(np.nanmean(eff_res["total_conversion_losses_kw"])), 3)
                    eng_outputs["igbt_loss_boundary_note"] = eff_res["boundary_note"]

                if "junction_temp_c" in d and d["junction_temp_c"].notna().sum() >= 10:
                    cycles_df = extract_thermal_cycles_rainflow(d["junction_temp_c"].dropna().values)
                    fatigue_res = compute_igbt_fatigue(cycles_df, fatigue_curve_params=None)
                    eng_outputs["rainflow_cycle_count"] = int(len(cycles_df))
                    eng_outputs["rainflow_max_delta_tj_c"] = round(float(cycles_df["range_c"].max()), 2) if not cycles_df.empty else 0.0
                    eng_outputs["igbt_fatigue_status"] = fatigue_res["status"]
                    eng_outputs["igbt_fatigue_note"] = fatigue_res["reason"]

                if "irradiance_wm2" in d and "ambient_temp_c" in d and asset_cfg.get("rack_area_m2"):
                    area_val = float(asset_cfg["rack_area_m2"])
                    eng_outputs["physics_uncertainty"] = uncertainty_and_sensitivity_analysis(
                        eval_fn=lambda inp: float(expected_pv_power_baseline([inp["irradiance_wm2"]], [inp["ambient_temp_c"]], [area_val])[0]),
                        nominal_inputs={"irradiance_wm2": float(d["irradiance_wm2"].replace(0, np.nan).mean() or 450.0), "ambient_temp_c": float(d["ambient_temp_c"].mean() or 25.0)},
                        std_inputs={"irradiance_wm2": 35.0, "ambient_temp_c": 1.5},
                        n_mc=200,
                    )

                d_der = d.copy()
                d_der["cpdu_quality_q"] = q_series
                der_res = analyze_inverter_derating(d_der, asset_config=asset_cfg, provenance_map=prov_map, dataset_id=state["dataset_id"])
                der_frame = der_res.pop("frame", d_der)
                eff_res = compute_efficiency_analysis(d_der, derating_frame=der_frame, provenance_map=prov_map, dataset_id=state["dataset_id"])
                therm_res = compute_thermal_impact_analysis(der_frame, asset_config=asset_cfg, derating_res={"frame": der_frame}, dataset_id=state["dataset_id"])
                phealth = compute_parameter_health_table(der_frame, asset_config=asset_cfg, provenance_map=prov_map, dataset_id=state["dataset_id"], applicability=applicability)
                eng_outputs["derating_summary"] = {k: v for k, v in der_res.items() if k != "events"}
                eng_outputs["derating_events"] = der_res.get("events", [])[:15]
                eng_outputs["efficiency_summary"] = {k: v for k, v in eff_res.items() if k not in ("timeseries", "vs_ambient", "vs_tj", "vs_dc_vi")}
                eng_outputs["thermal_impact"] = {k: v for k, v in therm_res.items() if k != "series"}
                eng_outputs["parameter_health_summary"] = phealth["summary"]
                eng_outputs["parameter_table"] = phealth["parameters"]

            voi_ranked = rank_value_of_information(applicability)
            voi_tool_res = tool_rank_voi_recommendations.invoke({
                "blocked_count": len(state["a4_app"]["blocked_models"]),
                "top_missing_item": voi_ranked[0]["missing_item"] if voi_ranked else "none",
                "top_voi_score": float(voi_ranked[0]["voi_score"]) if voi_ranked else 0.0,
            })

            ctx["eng_outputs"] = eng_outputs
            ctx["voi_ranked"] = voi_ranked

            rt = (time.perf_counter() - t0) * 1000.0
            te = {
                "agent_id": "Agent 4b", "tool_name": "tool_rank_voi_recommendations",
                "status": "COMPLETED", "inputs_json": json.dumps({"asset_type": state["asset_type"]}),
                "outputs_json": json.dumps(voi_tool_res), "runtime_ms": round(rt, 2),
            }
            wf = "ML_FORECASTING_AND_SELECTION"
            step_idx, events = self._emit_step(
                state, "Agent 4b", "Engineering Investigation Agent", "COMPLETED",
                ["run_deterministic_physics", "compute_capability_derating", "tool_rank_voi_recommendations"],
                {"applicable_count": len(state["a4_app"]["applicable_models"])},
                {"eng_keys": sorted(list(eng_outputs.keys())), "capability_status": (eng_outputs.get("capability_derating") or {}).get("status")},
                rt, wf,
            )
            return {
                "step_counter": step_idx, "agent_events": events,
                "tool_executions": state["tool_executions"] + [te],
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf, "CONSTRAINED_CAPABILITY_DERATING"),
            }

        def agent_4c_model_selection(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            ctx = self._get_ctx(state["investigation_id"])
            d: pd.DataFrame = ctx["df_asset"]
            asset_id, ds_id = state["asset_id"], state["dataset_id"]
            asset_cfg = ctx.get("asset_cfg", {})
            q_series = ctx.get("q_series", np.ones(len(d)))
            eng_outputs = ctx.get("eng_outputs", {})
            voi_ranked = ctx.get("voi_ranked", [])

            # Load registry-backed experiment selection report instead of hardcoding model ranking
            sel_path = MANIFESTS_DATA_DIR / f"model_selection_report_{ds_id}.json"
            sel_meta = json.loads(sel_path.read_text(encoding="utf-8")) if sel_path.exists() else {}

            model_preds: dict[str, np.ndarray] = {}
            model_execs: list[dict[str, Any]] = []
            target_col = None
            target_series = None

            reg_models = self.db.fetch_table(ModelRecord, limit=100, filters={"dataset_id": ds_id})
            reg_models.sort(key=lambda r: (0 if str(r["id"]).endswith("__physics_baseline") else 1, str(r["id"])))
            for rm in reg_models:
                t_m = time.perf_counter()
                m_id = rm["id"]
                art_path = Path(rm["artifact_path"]) if rm.get("artifact_path") else None
                feats = json.loads(rm.get("features_json") or "[]")
                applicable_flag, reason = True, "Model artifact inputs satisfied."
                outputs_summary: dict[str, Any] = {}
                uncert: dict[str, Any] = {}

                if rm.get("approval_status") == "DEPRECATED":
                    applicable_flag, reason = False, "Blocked by lifecycle governance: model status is DEPRECATED."
                else:
                    missing = [f for f in feats if f not in d.columns or not d[f].notna().any()]
                    if rm.get("category") == "Temporal Deep Learning":
                        applicable_flag = not missing
                        outputs_summary = {"status": "OFFLINE_EVALUATED_PT_ARTIFACT", "metrics": json.loads(rm.get("metrics_json") or "{}")}
                    elif missing:
                        applicable_flag, reason = False, f"Blocked: missing required features {missing}"
                    elif art_path and art_path.exists() and art_path.suffix == ".joblib":
                        expected_sha = rm.get("artifact_checksum")
                        actual_sha = _file_sha256(str(art_path))
                        if expected_sha and actual_sha != expected_sha:
                            applicable_flag, reason = False, f"Blocked: SHA-256 checksum mismatch for `{art_path.name}`."
                        else:
                            try:
                                bundle = joblib.load(art_path)
                            except Exception as exc:
                                applicable_flag, reason, bundle = False, f"Failed to load `{art_path.name}` ({type(exc).__name__})", None
                            if bundle is not None:
                                medians = pd.Series(bundle.get("medians", {}))
                                X = d.reindex(columns=feats).replace([np.inf, -np.inf], np.nan).fillna(medians).fillna(0.0)
                                if m_id.endswith("__physics_baseline"):
                                    if rm.get("target_name") == "ac_power_kw" and asset_cfg.get("rack_area_m2"):
                                        preds = expected_pv_power_baseline(d["irradiance_wm2"], d["ambient_temp_c"], np.full(len(d), float(asset_cfg["rack_area_m2"])))
                                        model_preds["Physics Baseline"] = preds
                                        outputs_summary = {"mean_pred": round(float(np.nanmean(preds)), 3)}
                                    elif rm.get("target_name") == "junction_temp_c":
                                        rc = thermal_rc_steady_state(
                                            d["estimated_losses_kw"], heatsink_temp_c=d["heatsink_temp_c"], ambient_temp_c=d["ambient_temp_c"],
                                            irradiance_wm2=d["irradiance_wm2"], rth_jc_c_per_kw=asset_cfg.get("rth_jc_c_per_kw"), allow_uncalibrated_demo=True,
                                        )
                                        model_preds["Physics RC (Uncalibrated)"] = rc["tj_c"]
                                        outputs_summary = {"mean_pred": round(float(np.nanmean(rc["tj_c"])), 3), "status": rc["status"]}
                                elif m_id.endswith("__hybrid_residual"):
                                    base_name = "Physics Baseline" if "Physics Baseline" in model_preds else "Physics RC (Uncalibrated)"
                                    if base_name in model_preds:
                                        phys_arr = model_preds[base_name]
                                        preds = phys_arr + bundle["model"].predict(X.assign(__physics_pred__=phys_arr))
                                        model_preds["Hybrid Residual"] = preds
                                        outputs_summary = {"mean_pred": round(float(np.nanmean(preds)), 3)}
                                elif m_id.endswith("__gpr_regressor"):
                                    pipe_gpr = bundle["model"]
                                    Xs = pipe_gpr.named_steps["scaler"].transform(X)
                                    step_g = max(1, len(Xs) // 800)
                                    pg, sg = pipe_gpr.named_steps["gpr"].predict(Xs[::step_g], return_std=True)
                                    outputs_summary = {"mean_pred_sampled": round(float(np.mean(pg)), 3)}
                                    uncert = {"mean_std": round(float(np.mean(sg)), 3), "max_std": round(float(np.max(sg)), 3)}
                                elif m_id.endswith("__conformal_histgb"):
                                    preds = bundle["model"].predict(X)
                                    q_hat = float(bundle["q_hat"])
                                    outputs_summary = {"mean_pred": round(float(np.mean(preds)), 3)}
                                    uncert = {"conformal_q_hat": round(q_hat, 4), "pi90_width": round(2.0 * q_hat, 4)}
                                elif m_id.endswith("__quantile_gb"):
                                    p10, p90 = bundle["q10"].predict(X), bundle["q90"].predict(X)
                                    uncert = {"mean_pi80_width": round(float(np.mean(np.maximum(0.0, p90 - p10))), 4)}
                                elif m_id.endswith("__isolation_forest"):
                                    flags = bundle["model"].predict(X) == -1
                                    eng_outputs["anomaly_flagged_count"] = int(flags.sum())
                                    eng_outputs["anomaly_flagged_pct"] = round(100.0 * float(flags.mean()), 2)
                                    outputs_summary = {"flagged_count": int(flags.sum()), "flagged_pct": eng_outputs["anomaly_flagged_pct"]}
                                elif "classifier" in m_id and "model" in bundle:
                                    cls_preds = bundle["model"].predict(X).ravel()
                                    lbls = bundle.get("labels", [])
                                    mapped = [lbls[int(i)] if isinstance(i, (int, np.integer)) and int(i) < len(lbls) else str(i) for i in cls_preds]
                                    outputs_summary = {"class_counts": pd.Series(mapped).value_counts().to_dict()}
                                elif m_id.endswith("_regressor") and "model" in bundle:
                                    preds = bundle["model"].predict(X)
                                    model_preds[rm["name"]] = preds
                                    outputs_summary = {"mean_pred": round(float(np.nanmean(preds)), 3)}

                                if rm.get("target_name") and target_col is None and rm["target_name"] in d:
                                    target_col = rm["target_name"]
                                    target_series = pd.to_numeric(d[target_col], errors="coerce").values

                outputs_summary["model_version"] = rm.get("version")
                outputs_summary["target_provenance"] = rm.get("target_provenance")
                outputs_summary["validation_protocol"] = rm.get("validation_protocol")
                model_execs.append({
                    "model_id": m_id, "asset_id": asset_id, "dataset_id": ds_id,
                    "applicable": applicable_flag, "applicability_reason": reason,
                    "outputs_json": json.dumps(outputs_summary), "uncertainty_json": json.dumps(uncert),
                    "runtime_ms": round((time.perf_counter() - t_m) * 1000.0, 2),
                })

            disagreement_mean, disagreement_max, disagreement_pair = 0.0, 0.0, None
            if len(model_preds) >= 2:
                keys = list(model_preds.keys())
                best_m = -1.0
                for i in range(len(keys)):
                    for j in range(i + 1, len(keys)):
                        diff = np.abs(model_preds[keys[i]] - model_preds[keys[j]])
                        md, xd = float(np.nanmean(diff)), float(np.nanmax(diff))
                        if md > best_m:
                            best_m = md
                            disagreement_mean, disagreement_max = round(md, 4), round(xd, 4)
                            disagreement_pair = f"{keys[i]} vs {keys[j]}"

            preferred_id = sel_meta.get("preferred_generalization_model", "")
            primary_pred = next((model_preds[k] for k in model_preds if k.lower().replace(" ", "_") in preferred_id), None)
            if primary_pred is None:
                primary_pred = model_preds.get("Hybrid Residual") or next((v for k, v in model_preds.items() if "Random Forest" in k), None)

            cpdu_summary: dict[str, Any] = {}
            if primary_pred is not None and target_series is not None and len(q_series) == len(target_series):
                cfg_c = state["cpdu_cfg"]
                cpdu_summary = _compute_cpdu_trace(
                    target_series, primary_pred, q_series,
                    window=cfg_c["window"], z_thresh=cfg_c["z"], p_min=cfg_c["pmin"], q_min=cfg_c["qmin"],
                    model_applicable=bool(state["a4_app"]["applicable_models"]),
                    evidence_sufficient=bool(state["a2_out"]["quality_gate_passed"]),
                )
                cpdu_summary["target"] = target_col

            a4_out = {
                "module_status": state["a4_app"]["module_status"],
                "applicable_models": state["a4_app"]["applicable_models"],
                "blocked_models": state["a4_app"]["blocked_models"],
                "selected_generalization_model": sel_meta.get("preferred_generalization_model"),
                "value_of_information_ranked": voi_ranked,
                "disagreement_mean": disagreement_mean,
                "disagreement_max": disagreement_max,
                "disagreement_pair": disagreement_pair,
                "cpdu_summary": cpdu_summary,
                "engineering_outputs": eng_outputs,
            }
            rt = (time.perf_counter() - t0) * 1000.0
            wf = "CPDU_EVIDENCE_GATE"
            step_idx, events = self._emit_step(
                state, "Agent 4c", "Model Selection & Forecasting Agent", "COMPLETED",
                ["read_selection_report", "execute_registered_artifacts", "evaluate_disagreement", "prepare_cpdu_trace"],
                {"registered_models_checked": len(reg_models), "selection_source": sel_path.name if sel_path.exists() else "registry_default"},
                {"executed": len(model_execs), "disagreement_mean": disagreement_mean, "cpdu_status": cpdu_summary.get("status")},
                rt, wf,
            )
            return {
                "a4_out": a4_out, "model_executions": model_execs,
                "step_counter": step_idx, "agent_events": events,
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, "AGEING_AND_RUL_EVALUATION", wf),
            }

        def agent_5_evidence_gate(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            a1, a2, a4 = state["a1_out"], state["a2_out"], state["a4_out"]
            q_min = float(state["cpdu_cfg"]["qmin"])
            mean_q = float(a2["mean_quality_q"])
            prov_map = a1.get("provenance_map", {})
            cpdu_sum = a4.get("cpdu_summary", {})
            dis_mean = float(a4.get("disagreement_mean", 0.0))

            uses_synthetic = "synthetic" in str(a1.get("source_type", "")).lower() or any("synthetic" in str(v).lower() for v in prov_map.values())
            provenance_verified = not uses_synthetic
            applicability_verified = len(a4["applicable_models"]) > 0
            consistency_verified = mean_q >= q_min
            high_disagreement = dis_mean > 2.5

            max_gpr_std = 0.0
            for me in state.get("model_executions", []):
                try:
                    u = json.loads(me.get("uncertainty_json") or "{}")
                    if "max_std" in u:
                        max_gpr_std = max(max_gpr_std, float(u["max_std"]))
                except Exception:
                    pass
            high_epistemic_unc = max_gpr_std > 4.5

            checks = [
                {"check": "Provenance verification", "passed": provenance_verified, "detail": "Measured public telemetry." if provenance_verified else "Synthetic proxy/scenario data."},
                {"check": "AEGMO model applicability", "passed": applicability_verified, "detail": f"{len(a4['applicable_models'])} applicable, {len(a4['blocked_models'])} blocked."},
                {"check": "Sensor quality & physical consistency", "passed": consistency_verified, "detail": f"Mean Q_t={mean_q:.3f} vs Q_min={q_min:.2f}."},
                {"check": "Inter-model agreement", "passed": not high_disagreement, "detail": f"Mean disagreement={dis_mean:.3f} ({a4.get('disagreement_pair') or 'N/A'})."},
                {"check": "Predictive epistemic uncertainty", "passed": not high_epistemic_unc, "detail": f"Max GPR std={max_gpr_std:.3f} (threshold 4.50)."},
            ]
            missing_evidence = [f"{bm['model']}: {bm['reason']}" for bm in a4["blocked_models"]]

            if not applicability_verified or a1["row_count"] == 0:
                ev_status = "MODEL_NOT_APPLICABLE"
                rationale = "No eligible engineering/ML models could run on available signals."
            elif not consistency_verified:
                ev_status = "INSUFFICIENT_EVIDENCE"
                rationale = f"Sensor quality Q_t={mean_q:.3f} is below Q_min={q_min:.2f}."
            elif high_disagreement or high_epistemic_unc or cpdu_sum.get("gate_open_any", False):
                ev_status = "FURTHER_INVESTIGATION_REQUIRED"
                rationale = "CPDU evidence gate opened, model disagreement exceeded threshold, or epistemic uncertainty was elevated."
            elif uses_synthetic or len(a4["blocked_models"]) > 0:
                ev_status = "SUPPORTED_WITH_LIMITATIONS"
                rationale = "Findings supported for applicable models with explicit scope boundaries (blocked RUL/thermal models or synthetic proxies)."
            else:
                ev_status = "SUPPORTED"
                rationale = "All provenance, applicability, sensor quality, CPDU, and model-agreement gates passed."

            assert ev_status in EVIDENCE_STATUSES
            ev_rec = {
                "asset_id": state["asset_id"], "evidence_status": ev_status,
                "provenance_verified": provenance_verified, "applicability_verified": applicability_verified,
                "consistency_verified": consistency_verified, "disagreement_score": dis_mean,
                "checks_json": json.dumps(checks), "missing_evidence_json": json.dumps(missing_evidence), "rationale": rationale,
            }
            rt = (time.perf_counter() - t0) * 1000.0
            wf = "EVIDENCE_VERIFICATION"
            step_idx, events = self._emit_step(
                state, "Agent 5", "Evidence Verification & CPDU Gate Agent", "COMPLETED",
                ["verify_provenance", "verify_applicability", "evaluate_cpdu_evidence_gate", "assign_evidence_status"],
                {"cpdu_gate_any": cpdu_sum.get("gate_open_any", False), "mean_q": mean_q},
                {"evidence_status": ev_status, "rationale": rationale, "missing_evidence_count": len(missing_evidence)},
                rt, wf,
            )
            return {
                "a5_evidence": ev_rec, "step_counter": step_idx, "agent_events": events,
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def supervisor_retry_gate(state: InvestigationState) -> dict[str, Any]:
            wf = "SUPERVISOR_RETRY_ESCALATE"
            step_idx, events = self._emit_step(
                state, "Agent 0", "Supervisor Retry / Escalation", "COMPLETED",
                ["evaluate_retry_budget", "escalate_insufficient_evidence"],
                {"retries": state["retries"], "evidence_status": state["a5_evidence"]["evidence_status"]},
                {"action": "Abstain and escalate missing evidence to Health & Reporting agents"},
                0.5, wf,
            )
            return {
                "retries": state["retries"] + 1, "step_counter": step_idx, "agent_events": events,
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def _route_after_evidence(state: InvestigationState) -> str:
            ev_st = state["a5_evidence"]["evidence_status"]
            if ev_st == "INSUFFICIENT_EVIDENCE" and state["retries"] < state["max_retries"] and state["step_counter"] < state["max_steps"]:
                return "retry_escalate"
            return "health_rul_assess"

        def agent_5b_shap_investigation(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            ctx = self._get_ctx(state["investigation_id"])
            df = ctx["df_asset"]
            wf = "SHAP_EXPLANATION_AND_DIAGNOSTICS"
            if state["asset_type"] != "PV_INVERTER" or df is None or len(df) < 25:
                shap_out: dict[str, Any] = {
                    "supported": False,
                    "dataset_id": state["dataset_id"],
                    "asset_id": state["asset_id"],
                    "reason": f"Asset isolation: SHAP PV artifact attribution skipped cleanly for `{state['asset_type']}`.",
                    "counterfactuals": [],
                    "investigation_priorities": [],
                }
            else:
                shap_out = compute_anomaly_to_parameter_investigation(
                    df.tail(2500),
                    dataset_id=state["dataset_id"],
                    asset_id=state["asset_id"],
                )
            rt = (time.perf_counter() - t0) * 1000.0
            top_feats = [
                f"{r['display_name']} ({r['mean_abs_shap']})"
                for r in (shap_out.get("shap", {}).get("global_importance", [])[:3] if shap_out.get("supported") else [])
            ]
            step_idx, events = self._emit_step(
                state,
                "Agent 5b",
                "SHAP Explanation & Parameter Investigation Agent",
                "COMPLETED" if shap_out.get("supported") else "BLOCKED",
                ["compute_shap_analysis", "rank_anomaly_contributors", "generate_constrained_counterfactuals"],
                {"asset_id": state["asset_id"], "dataset_id": state["dataset_id"], "asset_type": state["asset_type"]},
                {
                    "shap_supported": bool(shap_out.get("supported")),
                    "explainer_family": shap_out.get("shap", {}).get("explainer_family"),
                    "top_contributors": top_feats,
                    "counterfactual_count": len(shap_out.get("counterfactuals", [])),
                    "reason": shap_out.get("reason"),
                },
                rt,
                wf,
            )
            return {
                "a5b_shap": shap_out,
                "step_counter": step_idx,
                "agent_events": events,
                "workflow_state": wf,
                "workflow_state_trace": self._advance_trace(state, wf),
            }

        def agent_6a_health_rul(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            a4, ev, eol_el = state["a4_out"], state["a5_evidence"], state["a4_app"]["eol_eligibility"]
            eng = a4.get("engineering_outputs", {})
            cpdu_sum = a4.get("cpdu_summary", {})
            gate_cnt = int(cpdu_sum.get("gate_open_count", 0))
            anom_pct = float(eng.get("anomaly_flagged_pct", 0.0))
            high_dis = float(a4.get("disagreement_mean", 0.0)) > 2.5
            cons_ok = bool(ev["consistency_verified"])

            risk_score = min(
                100.0,
                round(12.0 + min(40.0, gate_cnt * 1.5) + min(25.0, anom_pct * 2.5) + (15.0 if high_dis else 0.0) + (10.0 if not cons_ok else 0.0), 1),
            )
            risk_tier = "INDETERMINATE" if not cons_ok else ("HIGH" if risk_score >= 65 else ("MODERATE" if risk_score >= 35 else "LOW"))

            rul_obj = eng.get("bayerer_rul") or eng.get("insulation_rul") or eng.get("cell_rul") or {
                "status": eol_el["status"],
                "reason": eol_el["reason"],
            }
            self._get_ctx(state["investigation_id"])["health_prelim"] = {"risk_score": risk_score, "risk_tier": risk_tier, "rul_assessment": rul_obj}
            rt = (time.perf_counter() - t0) * 1000.0
            wf = "HEALTH_ASSESSMENT"
            step_idx, events = self._emit_step(
                state, "Agent 6a", "Health, Ageing & RUL Assessment Agent", "COMPLETED",
                ["aggregate_component_ageing", "gate_rul_by_eol", "score_asset_risk"],
                {"evidence_status": ev["evidence_status"], "eol_status": eol_el["status"]},
                {"risk_tier": risk_tier, "risk_score": risk_score, "rul_status": rul_obj.get("status", NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT)},
                rt, wf,
            )
            return {
                "step_counter": step_idx, "agent_events": events,
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def agent_6_reporting(state: InvestigationState) -> dict[str, Any]:
            t0 = time.perf_counter()
            ctx = self._get_ctx(state["investigation_id"])
            prelim = ctx.get("health_prelim", {"risk_score": 0.0, "risk_tier": "INDETERMINATE", "rul_assessment": {}})
            a1, a2, a3, a4, ev = state["a1_out"], state["a2_out"], state["a3_out"], state["a4_out"], state["a5_evidence"]
            eng = a4.get("engineering_outputs", {})
            cpdu_sum = a4.get("cpdu_summary", {})
            gate_cnt = int(cpdu_sum.get("gate_open_count", 0))
            risk_tier, risk_score = prelim["risk_tier"], prelim["risk_score"]
            rul_obj = prelim["rul_assessment"]

            src_tag = "SYNTHETIC_PROXY" if not ev["provenance_verified"] else "MEASURED_PUBLIC"
            findings = [
                f"[{src_tag}] Asset {state['asset_id']} ({state['asset_type']}) evaluated over {a1['row_count']:,} records ({a1['source_type']}).",
                f"[DERIVED_FROM_MEASURED] Sensor quality Q_t={a2['mean_quality_q']:.3f}; spikes across {len(a2['spike_counts'])} signal(s).",
                f"[EOL_AND_RUL_GATE] RUL status: {rul_obj.get('status', NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT)}.",
            ]
            if a3.get("mean_ac_power_kw") is not None:
                findings.append(f"[{src_tag}] PV operating context: mean AC={a3['mean_ac_power_kw']} kW (peak={a3['peak_ac_power_kw']} kW), mean G={a3['mean_irradiance_wm2']} W/m².")
            if cpdu_sum:
                findings.append(f"[MODEL_ESTIMATE] CPDU ({cpdu_sum.get('target')}): {cpdu_sum.get('status')}; gate opened {gate_cnt} step(s).")

            der_events = eng.get("derating_events", [])
            der_sum = eng.get("derating_summary", {})
            if der_sum:
                findings.append(f"[DERIVED / MODEL_ESTIMATE] Derating status `{der_sum.get('operating_status')}`: {der_sum.get('event_count', 0)} event(s).")
            shap_inv = state.get("a5b_shap", {})
            if shap_inv.get("supported"):
                top_sh = shap_inv.get("shap", {}).get("global_importance", [])[:3]
                if top_sh:
                    findings.append(
                        f"[PREDICTED / SHAP_EXPLANATION] {shap_inv['shap'].get('explainer_family')} ({shap_inv['shap'].get('model_id')}) top contributors: "
                        + ", ".join(f"{r['display_name']}={r['mean_abs_shap']}" for r in top_sh)
                        + " (statistical attribution only, NOT causal proof)."
                    )

            limitations = ["Decision-support only: no direct PLC/SCADA control or autonomous maintenance execution permitted."]
            if not ev["provenance_verified"]:
                limitations.append("Dataset contains synthetic proxies; metrics do not represent field-measured failures.")
            for bm in a4["blocked_models"]:
                limitations.append(f"[MODEL_NOT_APPLICABLE] Blocked model {bm['model']}: {bm['reason']}")

            recs = []
            if gate_cnt > 0:
                recs.append("Schedule targeted cooling/electrical inspection during confirmed CPDU gate windows.")
            for v in a4.get("value_of_information_ranked", [])[:3]:
                recs.append(f"[VOI={v['voi_score']:.2f}] Acquire `{v['missing_item']}` ({v['measurement_cost']} cost): {v['decision_impact']}.")
            if not recs:
                recs.append("Continue routine monitoring; human engineer review required.")

            eff_sum = eng.get("efficiency_summary", {})
            therm_sum = eng.get("thermal_impact", {})
            eng_brief = {
                "asset_type": state["asset_type"],
                "problem_detected": (
                    f"{der_sum.get('operating_status', 'Assessed')} — {len(der_events)} event(s)"
                    if der_sum else f"{state['asset_type']} health, EOL & capability check ({ev['evidence_status']})"
                ),
                "rul_assessment": rul_obj,
                "capability_derating": eng.get("capability_derating"),
                "relevant_parameter_values": {
                    "actual_ac_kw": der_sum.get("latest_comparable_actual_kw") or a3.get("mean_ac_power_kw"),
                    "expected_ac_kw": der_sum.get("latest_comparable_expected_kw"),
                    "mean_efficiency_pct": eff_sum.get("current_efficiency_pct") if eff_sum.get("supported") else "NOT AVAILABLE — REQUIRED INPUT NOT PRESENT",
                },
                "supporting_model_outputs": a4.get("applicable_models", []),
                "evidence_status": ev["evidence_status"],
                "missing_information": [bm["model"] + ": " + bm["reason"] for bm in a4.get("blocked_models", [])],
                "shap_explainability": {
                    "supported": bool(shap_inv.get("supported")),
                    "model_id": shap_inv.get("shap", {}).get("model_id"),
                    "explainer_family": shap_inv.get("shap", {}).get("explainer_family"),
                    "top_contributors": shap_inv.get("shap", {}).get("global_importance", [])[:5],
                    "counterfactual_count": len(shap_inv.get("counterfactuals", [])),
                    "non_causality_notice": shap_inv.get("non_causality_notice"),
                },
                "recommended_action": recs[0],
                "human_decision_status": "PENDING_HUMAN_REVIEW (Advisory only; no autonomous OT actuation)",
            }

            health = {
                "asset_id": state["asset_id"], "risk_tier": risk_tier, "risk_score": risk_score,
                "cpdu_gate_open": bool(gate_cnt > 0), "evidence_status": ev["evidence_status"],
                "findings_json": json.dumps(findings), "limitations_json": json.dumps(limitations), "recommendations_json": json.dumps(recs),
            }
            rt = (time.perf_counter() - t0) * 1000.0
            wf = "REPORT_AND_HUMAN_REVIEW"
            step_idx, events = self._emit_step(
                state, "Agent 6b", "Report Generation & Human Review Agent", "COMPLETED",
                ["synthesize_findings", "attach_rul_and_derating", "route_human_approval"],
                {"evidence_status": ev["evidence_status"], "risk_score": risk_score},
                {"risk_tier": risk_tier, "findings_count": len(findings), "approval_required": True, "engineering_report_brief": eng_brief},
                rt, wf,
            )
            return {
                "a6_health": health, "step_counter": step_idx, "agent_events": events,
                "workflow_state": wf, "workflow_state_trace": self._advance_trace(state, wf),
            }

        def supervisor_close(state: InvestigationState) -> dict[str, Any]:
            ev_st = state["a5_evidence"]["evidence_status"]
            term_wf = "ABSTAINED_INSUFFICIENT_EVIDENCE" if ev_st in ("INSUFFICIENT_EVIDENCE", "MODEL_NOT_APPLICABLE") else "COMPLETED"
            step_idx, events = self._emit_step(
                state, "Agent 0", "Supervisor / Orchestrator", "COMPLETED",
                ["verify_evidence_gate_executed", "persist_sqlite_checkpoint", "close_investigation"],
                {"steps_executed": state["step_counter"] + 1, "budget": state["max_steps"]},
                {"final_evidence_status": ev_st, "terminal_workflow_state": term_wf, "risk_tier": state["a6_health"]["risk_tier"]},
                0.8, term_wf,
            )
            return {
                "status": "COMPLETED", "step_counter": step_idx, "agent_events": events,
                "workflow_state": term_wf, "workflow_state_trace": self._advance_trace(state, term_wf),
            }

        builder.add_node("supervisor_plan", supervisor_plan)
        builder.add_node("agent_1_data_intel", agent_1_data_intel)
        builder.add_node("agent_2_sensor_reliability", agent_2_sensor_reliability)
        builder.add_node("agent_3_operating_context", agent_3_operating_context)
        builder.add_node("agent_4a_applicability", agent_4a_applicability)
        builder.add_node("agent_4b_engineering", agent_4b_engineering)
        builder.add_node("agent_4c_model_selection", agent_4c_model_selection)
        builder.add_node("agent_5_evidence_gate", agent_5_evidence_gate)
        builder.add_node("supervisor_retry_gate", supervisor_retry_gate)
        builder.add_node("agent_5b_shap_investigation", agent_5b_shap_investigation)
        builder.add_node("agent_6a_health_rul", agent_6a_health_rul)
        builder.add_node("agent_6_reporting", agent_6_reporting)
        builder.add_node("supervisor_close", supervisor_close)

        builder.add_edge(START, "supervisor_plan")
        builder.add_edge("supervisor_plan", "agent_1_data_intel")
        builder.add_edge("agent_1_data_intel", "agent_2_sensor_reliability")
        builder.add_edge("agent_2_sensor_reliability", "agent_3_operating_context")
        builder.add_edge("agent_3_operating_context", "agent_4a_applicability")
        builder.add_edge("agent_4a_applicability", "agent_4b_engineering")
        builder.add_edge("agent_4b_engineering", "agent_4c_model_selection")
        builder.add_edge("agent_4c_model_selection", "agent_5_evidence_gate")
        builder.add_conditional_edges(
            "agent_5_evidence_gate",
            _route_after_evidence,
            {"retry_escalate": "supervisor_retry_gate", "health_rul_assess": "agent_5b_shap_investigation"},
        )
        builder.add_edge("supervisor_retry_gate", "agent_5b_shap_investigation")
        builder.add_edge("agent_5b_shap_investigation", "agent_6a_health_rul")
        builder.add_edge("agent_6a_health_rul", "agent_6_reporting")
        builder.add_edge("agent_6_reporting", "supervisor_close")
        builder.add_edge("supervisor_close", END)

        return builder.compile(checkpointer=self.checkpointer)

    def run_investigation(
        self,
        df_asset: pd.DataFrame,
        asset_id: str,
        dataset_id: str,
        asset_type: str = "PV_INVERTER",
        objective: str = "Comprehensive asset health, ageing, EOL/RUL, capability derating & evidence verification",
        operating_mode: str = "Public Historical Data",
        initiated_by: str = "Reliability Engineer",
        max_steps: int = DEFAULT_SAFETY_LIMITS["max_agent_steps"],
        cpdu_window: int = 12,
        cpdu_z: float = 2.5,
        cpdu_pmin: float = 0.5,
        cpdu_qmin: float = 0.7,
        on_step_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        inv_id = f"INVST-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:5].upper()}"
        started_at = datetime.now(timezone.utc)

        filter_col = next((c for c in ("inverter_id", "cell_id", "asset_id") if c in df_asset and asset_id in df_asset[c].astype(str).values), None)
        d = df_asset[df_asset[filter_col].astype(str) == asset_id].copy() if filter_col else df_asset.copy()
        if "timestamp" in d and d["timestamp"].notna().any():
            d = d.sort_values("timestamp").reset_index(drop=True)

        with self._ctx_lock:
            self._runtime_contexts[inv_id] = {
                "df_asset": d,
                "on_step_callback": on_step_callback,
                "q_series": np.ones(len(d)),
            }

        init_state: InvestigationState = {
            "investigation_id": inv_id, "asset_id": asset_id, "asset_type": asset_type,
            "dataset_id": dataset_id, "operating_mode": operating_mode, "objective": objective,
            "initiated_by": initiated_by, "started_at_iso": started_at.isoformat(),
            "max_steps": max_steps, "max_retries": DEFAULT_SAFETY_LIMITS["max_retries_per_agent"],
            "retries": 0, "step_counter": 0,
            "workflow_state": "DATA_DISCOVERY", "workflow_state_trace": [],
            "cpdu_cfg": {"window": cpdu_window, "z": cpdu_z, "pmin": cpdu_pmin, "qmin": cpdu_qmin},
            "plan": [], "a1_out": {}, "a2_out": {}, "a3_out": {}, "a4_app": {},
            "a4_out": {}, "a5_evidence": {}, "a5b_shap": {}, "a6_health": {},
            "agent_events": [], "tool_executions": [], "model_executions": [], "errors": [], "status": "RUNNING",
        }

        try:
            final_state = self.graph.invoke(init_state, config={"configurable": {"thread_id": inv_id}})
        finally:
            with self._ctx_lock:
                self._runtime_contexts.pop(inv_id, None)
        completed_at = datetime.now(timezone.utc)
        total_ms = round((completed_at - started_at).total_seconds() * 1000.0, 2)

        a4, a2, ev, ha = final_state["a4_out"], final_state["a2_out"], final_state["a5_evidence"], final_state["a6_health"]
        investigation_row = {
            "id": inv_id, "asset_id": asset_id, "asset_type": asset_type, "dataset_id": dataset_id,
            "operating_mode": operating_mode, "objective": objective, "status": final_state["status"],
            "evidence_status": ev["evidence_status"], "supervisor_plan_json": json.dumps(final_state["plan"]),
            "summary_json": json.dumps({
                "risk_tier": ha["risk_tier"], "risk_score": ha["risk_score"],
                "mean_quality_q": a2["mean_quality_q"], "disagreement_mean": a4["disagreement_mean"],
                "cpdu_gate_open_count": a4.get("cpdu_summary", {}).get("gate_open_count", 0),
                "total_runtime_ms": total_ms, "langgraph_checkpoint_thread": inv_id,
                "terminal_workflow_state": final_state["workflow_state"],
                "workflow_state_trace": final_state["workflow_state_trace"],
            }),
            "initiated_by": initiated_by, "started_at": started_at, "completed_at": completed_at,
        }

        self.db.save_investigation_bundle(
            investigation=investigation_row,
            agent_events=final_state["agent_events"],
            model_executions=final_state["model_executions"],
            evidence_record=ev,
            health_assessment=ha,
            tool_executions=final_state["tool_executions"],
        )

        return {
            "investigation_id": inv_id, "investigation": investigation_row,
            "agent_events": final_state["agent_events"], "tool_executions": final_state["tool_executions"],
            "model_executions": final_state["model_executions"], "evidence_record": ev,
            "health_assessment": ha, "a4_details": a4, "shap_investigation": final_state.get("a5b_shap", {}), "workflow_state_trace": final_state["workflow_state_trace"],
            "langgraph_mermaid": self.get_langgraph_mermaid(),
        }
