"""Traceable Engineering Alert Centre & Early-Warning Engine for PV Inverter Derating."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from config import MANIFESTS_DATA_DIR
from engineering.registry import get_threshold_policy
from storage.db import get_db

ACK_STORE_PATH = MANIFESTS_DATA_DIR / "alert_acknowledgements.json"

ALERT_CATEGORIES = [
    "DERATING_DETECTED",
    "DERATING_SEVERITY_INCREASING",
    "PREDICTED_DERATING",
    "ABNORMAL_AC_DEVIATION",
    "EFFICIENCY_DETERIORATION",
    "IGBT_TEMPERATURE_ANOMALY",
    "HIGH_THERMAL_LOADING",
    "ABNORMAL_PARAMETER_TREND",
    "SENSOR_RELIABILITY_DEGRADATION",
    "HIGH_MODEL_UNCERTAINTY",
    "INSUFFICIENT_EVIDENCE",
]


def _load_acks() -> dict[str, dict[str, Any]]:
    if ACK_STORE_PATH.exists():
        try:
            return json.loads(ACK_STORE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def acknowledge_alert(
    alert_id: str,
    decision: str,
    actor: str,
    role: str,
    notes: str = "",
) -> dict[str, Any]:
    """Persist human acknowledgement/resolution of an engineering alert and log to AuditLog."""
    if role not in ("Reliability Engineer", "Lead Reviewer", "Platform Administrator"):
        raise PermissionError(f"Role `{role}` cannot acknowledge or resolve engineering alerts.")
    if decision not in ("ACKNOWLEDGED", "RESOLVED", "ACTIVE"):
        raise ValueError(f"Invalid alert lifecycle decision: {decision}")

    acks = _load_acks()
    rec = {
        "alert_id": alert_id,
        "lifecycle": decision,
        "acknowledged_by": actor,
        "acknowledged_role": role,
        "acknowledged_at": datetime.now(timezone.utc).isoformat(),
        "notes": notes,
    }
    acks[alert_id] = rec
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    ACK_STORE_PATH.write_text(json.dumps(acks, indent=2), encoding="utf-8")
    get_db().log_audit(actor, role, f"ENGINEERING_ALERT_{decision}", "alerts", alert_id, rec)
    return rec


def _make_alert_id(category: str, dataset_id: str, inverter_id: str, discriminator: str) -> str:
    h = hashlib.sha1(f"{category}|{dataset_id}|{inverter_id}|{discriminator}".encode("utf-8")).hexdigest()[:6].upper()
    return f"ALT-{category[:4]}-{h}"


def generate_engineering_alerts(
    dataset_id: str,
    asset_id: str,
    derating_res: dict[str, Any],
    efficiency_res: dict[str, Any],
    thermal_res: dict[str, Any],
    forecast_res: dict[str, Any],
    param_health: dict[str, Any],
    investigations: list[dict[str, Any]] | None = None,
    dq_events: list[dict[str, Any]] | None = None,
    policy: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Synthesize governed, traceable engineering alerts strictly from computed telemetry & persisted records."""
    pol = policy or get_threshold_policy()
    acks = _load_acks()
    alerts: list[dict[str, Any]] = []
    pol_src = f"{pol.get('policy_source', 'AEGIS Policy')} (v{pol.get('policy_version', '1.0.0')})"
    is_synth = "synthetic" in dataset_id.lower()
    prov_prefix = "[SYNTHETIC_PROXY] " if is_synth else ""

    def _add(
        category: str,
        inverter_id: str,
        timestamp: str | None,
        severity: str,
        parameter: str,
        observed_val: str,
        reference_val: str,
        reference_source: str,
        threshold_str: str,
        explanation: str,
        estimated_impact: str,
        supporting_evidence: str,
        recommended_action: str,
        disc: str = "",
    ) -> None:
        aid = _make_alert_id(category, dataset_id, inverter_id, disc or parameter)
        ack = acks.get(aid)
        alerts.append({
            "alert_id": aid,
            "category": category,
            "dataset_id": dataset_id,
            "inverter_id": inverter_id,
            "timestamp": timestamp or str(derating_res.get("latest_timestamp") or ""),
            "severity": severity,
            "parameter": parameter,
            "observed_value": observed_val,
            "reference_value": reference_val,
            "reference_source": reference_source,
            "threshold": threshold_str,
            "threshold_provenance": pol_src,
            "explanation": f"{prov_prefix}{explanation}",
            "estimated_impact": estimated_impact,
            "supporting_evidence": supporting_evidence,
            "recommended_action": recommended_action,
            "lifecycle": ack["lifecycle"] if ack else "ACTIVE",
            "acknowledged_by": ack["acknowledged_by"] if ack else None,
            "acknowledged_at": ack["acknowledged_at"] if ack else None,
            "acknowledgement_notes": ack["notes"] if ack else "",
        })

    # 1 & 2. Derating detected & severity increasing from sustained events
    events = derating_res.get("events", [])
    suspected_t = float(pol["derating_suspected_pct"]["value"])
    confirmed_t = float(pol["derating_confirmed_pct"]["value"])
    severe_t = float(pol["derating_severe_pct"]["value"])

    for ev in events[:8]:
        cat = "DERATING_DETECTED" if ev["mean_derating_pct"] >= confirmed_t else "ABNORMAL_AC_DEVIATION"
        _add(
            category=cat,
            inverter_id=ev["inverter_id"],
            timestamp=ev["end"],
            severity=ev["severity"],
            parameter="derating_pct / ac_power_kw",
            observed_val=f"{ev['mean_derating_pct']:.2f}% avg ({ev['peak_derating_pct']:.2f}% peak)",
            reference_val=derating_res.get("expected_power_model") or "Expected AC Model",
            reference_source=derating_res.get("expected_power_provenance", "MODEL_ESTIMATE"),
            threshold_str=f">= {suspected_t}% suspected / >= {confirmed_t}% confirmed (>= {pol['min_consecutive_intervals']['value']} intervals)",
            explanation=f"Sustained AC output shortfall ({ev['event_id']}): mechanism={ev['mechanism']}. {ev['note']}",
            estimated_impact=f"{ev['mean_power_loss_kw']:.3f} kW avg loss; {ev['energy_loss_kwh']:.2f} kWh over {ev['duration_minutes']:.0f} min",
            supporting_evidence=f"Status: {ev['evidence']} | Contributors: {ev['likely_contributors']}",
            recommended_action="Inspect event timeline, compare parallel inverters under same irradiance, and check curtailment/cooling telemetry.",
            disc=ev["event_id"],
        )

    if len(events) >= 2:
        newest = sorted(events, key=lambda e: str(e.get("end", "")))[-1]
        prev = sorted(events, key=lambda e: str(e.get("end", "")))[-2]
        if newest["peak_derating_pct"] > prev["peak_derating_pct"] + 3.0:
            _add(
                category="DERATING_SEVERITY_INCREASING",
                inverter_id=newest["inverter_id"],
                timestamp=newest["end"],
                severity="MEDIUM",
                parameter="peak_derating_pct",
                observed_val=f"{newest['peak_derating_pct']:.2f}%",
                reference_val=f"{prev['peak_derating_pct']:.2f}% (prior episode {prev['event_id']})",
                reference_source="DERIVED_FROM_MEASURED",
                threshold_str="+3.0 percentage points episode escalation",
                explanation=f"Peak derating escalated from {prev['peak_derating_pct']:.1f}% ({prev['event_id']}) to {newest['peak_derating_pct']:.1f}% ({newest['event_id']}).",
                estimated_impact=f"{newest['mean_power_loss_kw']:.2f} kW average deficit in latest episode",
                supporting_evidence=f"Cross-episode comparison across {len(events)} persisted derating windows",
                recommended_action="Prioritize engineering inspection before escalation breaches severe derating limit.",
                disc=f"{prev['event_id']}_{newest['event_id']}",
            )

    # 3. Predicted upcoming derating
    if forecast_res.get("supported"):
        pred_d = float(forecast_res["predicted_derating_pct"])
        if pred_d >= suspected_t:
            _add(
                category="PREDICTED_DERATING",
                inverter_id=asset_id,
                timestamp=derating_res.get("latest_comparable_timestamp") or derating_res.get("latest_timestamp"),
                severity="HIGH" if pred_d >= severe_t else "MEDIUM",
                parameter="predicted_derating_pct",
                observed_val=f"{pred_d:.2f}% (90% PI: {forecast_res['prediction_interval_90_pct']})",
                reference_val=f"0% nominal baseline ({forecast_res['model_id']})",
                reference_source=forecast_res["provenance"],
                threshold_str=f">= {suspected_t}% forecasted next-step derating",
                explanation=f"Chronological forecaster predicts {pred_d:.1f}% derating over horizon `{forecast_res['prediction_horizon']}`.",
                estimated_impact=f"Expected loss ~{forecast_res['predicted_power_loss_kw']:.3f} kW",
                supporting_evidence=f"{forecast_res['validation_protocol']} (MAE={forecast_res['chronological_mae_pct']:.2f}%)",
                recommended_action="Monitor inverter cooling, DC voltage, and grid export ceiling during upcoming intervals.",
                disc="forecast",
            )

    # 4. Efficiency deterioration
    if efficiency_res.get("supported") and efficiency_res.get("deterioration_alert"):
        _add(
            category="EFFICIENCY_DETERIORATION",
            inverter_id=asset_id,
            timestamp=derating_res.get("latest_timestamp"),
            severity="HIGH" if abs(float(efficiency_res["efficiency_deviation_pct"])) >= float(pol["efficiency_drop_crit_pct"]["value"]) else "MEDIUM",
            parameter="efficiency_pct",
            observed_val=f"{efficiency_res['current_efficiency_pct']:.2f}%",
            reference_val=f"{efficiency_res['reference_efficiency_pct']:.2f}% (non-derated median)",
            reference_source=efficiency_res["status"],
            threshold_str=f"Drop >= {pol['efficiency_drop_warn_pct']['value']}% pts vs clean baseline",
            explanation=f"DC-to-AC conversion efficiency dropped {efficiency_res['efficiency_deviation_pct']:.2f} percentage points below daytime baseline.",
            estimated_impact="Elevated total conversion losses (P_dc - P_ac); separate semiconductor vs cooling/filter loss.",
            supporting_evidence=efficiency_res["formula"],
            recommended_action="Correlate efficiency drop against DC current, heatsink temperature, and derating episodes.",
            disc="eff_drop",
        )

    # 5. IGBT Thermal anomaly & High thermal loading (ONLY when supported & limit sourced/synthetic)
    if thermal_res.get("junction_temp_supported"):
        tj_row = next((r for r in thermal_res.get("thermal_parameters", []) if r["parameter"] == "junction_temp_c"), None)
        tj_val = tj_row.get("latest_value") if tj_row else None
        tj_lim = thermal_res.get("tj_limit_c")
        if tj_val is not None and tj_lim is not None and float(tj_val) >= float(tj_lim) * 0.85:
            _add(
                category="HIGH_THERMAL_LOADING" if float(tj_val) < float(tj_lim) else "IGBT_TEMPERATURE_ANOMALY",
                inverter_id=asset_id,
                timestamp=derating_res.get("latest_timestamp"),
                severity="HIGH" if float(tj_val) >= float(tj_lim) else "MEDIUM",
                parameter="junction_temp_c",
                observed_val=f"{tj_val:.1f} °C",
                reference_val=f"{tj_lim:.1f} °C",
                reference_source=thermal_res["tj_limit_source"],
                threshold_str=f">= 85% of {tj_lim:.1f} °C reference limit",
                explanation=f"IGBT junction temperature reached {tj_val:.1f} °C ({'synthetic proxy' if is_synth else 'measured'}).",
                estimated_impact=f"Remaining thermal headroom: {float(tj_lim) - float(tj_val):.1f} °C",
                supporting_evidence="; ".join(thermal_res.get("impact_findings", [])[:1]),
                recommended_action="Verify heatsink airflow, fan speed, and thermal grease contact integrity.",
                disc="tj_load",
            )

    # 6. Abnormal parameter trends
    for prow in param_health.get("parameters", []):
        if "ABNORMAL" in str(prow.get("trend", "")) or prow.get("alert_status") == "ALERT":
            _add(
                category="ABNORMAL_PARAMETER_TREND",
                inverter_id=asset_id,
                timestamp=prow.get("timestamp"),
                severity="MEDIUM",
                parameter=prow["parameter"],
                observed_val=f"{prow.get('latest_value')} {prow.get('unit')} ({prow['trend']})",
                reference_val=prow.get("operating_range", "Historical stability envelope"),
                reference_source=prow.get("measurement_classification", "UNKNOWN"),
                threshold_str="Standardized recent 24-interval slope > 1.8σ",
                explanation=f"{prow['display_name']} shows {prow['trend']} trend / range alert.",
                estimated_impact="Potential early precursor to efficiency drift or output reduction.",
                supporting_evidence=f"Model dependencies: {prow.get('model_dependencies')}",
                recommended_action=f"Inspect `{prow['parameter']}` trend on Asset Intelligence parameter comparison view.",
                disc=prow["parameter"],
            )

    # 7. Sensor reliability degradation (top quality events)
    for dq in (dq_events or [])[:5]:
        if dq.get("severity") in ("HIGH", "MEDIUM"):
            _add(
                category="SENSOR_RELIABILITY_DEGRADATION",
                inverter_id=dq.get("asset_id") or asset_id,
                timestamp=dq.get("window_end"),
                severity=dq["severity"],
                parameter=dq.get("signal_name", "telemetry"),
                observed_val=f"{dq.get('event_type')} ({dq.get('count')} events)",
                reference_val="Clean continuous telemetry (Q_t >= 0.70)",
                reference_source="Data Quality Audit",
                threshold_str=f"Q_min >= {pol['cpdu_qmin']['value']}",
                explanation=dq.get("details", "Sensor reliability degradation detected."),
                estimated_impact="Suppresses physical fault attribution (CPDU abstains to prevent false thermal alarms).",
                supporting_evidence="Stored in DataQualityEvent table",
                recommended_action="Audit telemetry ingestion alignment and sensor health before mechanical intervention.",
                disc=f"{dq.get('signal_name')}_{dq.get('event_type')}",
            )

    # 8. Insufficient evidence / High uncertainty from persisted investigations
    for inv in (investigations or [])[:5]:
        ev_st = inv.get("evidence_status")
        if ev_st in ("INSUFFICIENT_EVIDENCE", "FURTHER_INVESTIGATION_REQUIRED", "MODEL_NOT_APPLICABLE"):
            summ = {}
            try:
                summ = json.loads(inv.get("summary_json") or "{}")
            except Exception:
                pass
            cat = "INSUFFICIENT_EVIDENCE" if ev_st in ("INSUFFICIENT_EVIDENCE", "MODEL_NOT_APPLICABLE") else "HIGH_MODEL_UNCERTAINTY"
            _add(
                category=cat,
                inverter_id=inv.get("asset_id") or asset_id,
                timestamp=str(inv.get("completed_at") or inv.get("started_at") or ""),
                severity="MEDIUM" if ev_st == "FURTHER_INVESTIGATION_REQUIRED" else "LOW",
                parameter="evidence_status",
                observed_val=ev_st,
                reference_val="SUPPORTED (Full signal & parameter observability)",
                reference_source=f"Investigation {inv['id']}",
                threshold_str="Agent 5 Evidence Verification Gate",
                explanation=f"Investigation {inv['id']} could not confirm single root cause ({ev_st}); missing telemetry prevents unsupported thermal/RUL attribution.",
                estimated_impact=f"Disagreement mean={summ.get('disagreement_mean', 'N/A')}; missing thermal/DC instrumentation.",
                supporting_evidence=f"LangGraph Investigation {inv['id']}",
                recommended_action="Review VOI missing-input priorities before approving diagnostic conclusions.",
                disc=inv["id"],
            )

    sev_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    alerts.sort(key=lambda a: (0 if a["lifecycle"] == "ACTIVE" else 1, sev_rank.get(a["severity"], 3)))
    return alerts

