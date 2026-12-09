"""Reproducible engineering report generator supporting PDF, CSV, and Excel exports."""
from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import MANIFESTS_DATA_DIR, REPORTS_DIR
from storage.db import (
    AegisDB,
    AgentEvent,
    ApprovalRecord,
    AssetConfiguration,
    AuditLog,
    Dataset,
    EvidenceRecord,
    HealthAssessment,
    Investigation,
    ModelExecution,
    ModelRecord,
    get_db,
)


REPORT_TYPES = [
    "Engineering Investigation Report",
    "Asset Condition Report",
    "Data Quality Report",
    "Model Validation Report",
    "Reliability Assessment Report",
]


def build_investigation_report_payload(
    investigation_id: str,
    report_type: str = "Engineering Investigation Report",
    db: AegisDB | None = None,
) -> dict[str, Any]:
    """Assemble complete traceable report payload from SQLite entities."""
    db = db or get_db()
    invs = db.fetch_table(Investigation, limit=1, filters={"id": investigation_id})
    if not invs:
        raise ValueError(f"Investigation {investigation_id} not found.")
    inv = invs[0]
    ds_rows = db.fetch_table(Dataset, limit=1, filters={"id": inv["dataset_id"]})
    ds = ds_rows[0] if ds_rows else {}
    events = sorted(
        db.fetch_table(AgentEvent, limit=50, filters={"investigation_id": investigation_id}),
        key=lambda x: x["step_index"],
    )
    models = db.fetch_table(ModelExecution, limit=50, filters={"investigation_id": investigation_id})
    ev_rows = db.fetch_table(EvidenceRecord, limit=5, filters={"investigation_id": investigation_id})
    evidence = ev_rows[0] if ev_rows else {}
    ha_rows = db.fetch_table(HealthAssessment, limit=5, filters={"investigation_id": investigation_id})
    health = ha_rows[0] if ha_rows else {}
    approvals = db.fetch_table(ApprovalRecord, limit=20, filters={"investigation_id": investigation_id})
    audits = db.fetch_table(AuditLog, limit=20, filters={"entity_id": investigation_id})
    reg_models = {m["id"]: m for m in db.fetch_table(ModelRecord, limit=100, filters={"dataset_id": inv["dataset_id"]})}

    model_traceability = []
    for me in models:
        rm = reg_models.get(me["model_id"], {})
        model_traceability.append(
            {
                "model_id": me["model_id"],
                "version": rm.get("version", "N/A"),
                "target": rm.get("target_name", "N/A"),
                "target_provenance": rm.get("target_provenance", "N/A"),
                "validation_protocol": rm.get("validation_protocol", "N/A"),
                "features": json.loads(rm["features_json"]) if rm.get("features_json") else [],
                "metrics": json.loads(rm["metrics_json"]) if rm.get("metrics_json") else {},
                "applicable": me["applicable"],
            }
        )

    a4_ev = [e for e in events if e["agent_id"] == "Agent 4"]
    a4_out = json.loads(a4_ev[0]["outputs_json"]) if a4_ev else {}
    a6_ev = [e for e in events if e["agent_id"] == "Agent 6"]
    a6_out = json.loads(a6_ev[0]["outputs_json"]) if a6_ev else {}
    voi_ranked = a4_out.get("value_of_information_ranked", [])
    eng_out = a4_out.get("engineering_outputs", {})
    eng_brief = a6_out.get("engineering_report_brief", {})
    reg_path = MANIFESTS_DATA_DIR / f"parameter_registry_{inv['dataset_id']}.json"
    param_summary = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else []
    cfg_rows = db.fetch_table(AssetConfiguration, limit=1, filters={"asset_id": inv["asset_id"]})
    asset_cfg = cfg_rows[0] if cfg_rows else {}

    return {
        "report_type": report_type,
        "report_version": "v4.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "investigation": inv,
        "asset_configuration": asset_cfg,
        "dataset": ds,
        "engineering_report_brief": eng_brief,
        "derating_summary": eng_out.get("derating_summary", {}),
        "derating_events": eng_out.get("derating_events", []),
        "efficiency_summary": eng_out.get("efficiency_summary", {}),
        "thermal_impact": eng_out.get("thermal_impact", {}),
        "parameter_table": eng_out.get("parameter_table", []),
        "parameter_impact_summary": [
            {
                "parameter": p.get("parameter"),
                "provenance": p.get("measurement_classification"),
                "trend": p.get("trend"),
                "validity": p.get("validity_status"),
            }
            for p in eng_out.get("parameter_table", [])[:16]
        ],
        "agent_events": events,
        "model_executions": models,
        "model_traceability": model_traceability,
        "value_of_information": voi_ranked,
        "parameter_count": len(param_summary),
        "evidence_record": evidence,
        "health_assessment": health,
        "approvals": approvals,
        "audit_references": audits,
    }


def export_report_pdf_bytes(payload: dict[str, Any]) -> bytes:
    """Render structured engineering report as a clean PDF using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#0f2744"), spaceAfter=6)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor("#1e4e79"), spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, leading=12)

    inv = payload["investigation"]
    ds = payload["dataset"]
    ev = payload["evidence_record"]
    ha = payload["health_assessment"]
    approvals = payload["approvals"]

    story = [
        Paragraph(f"AEGIS ASSET INTELLIGENCE — {payload.get('report_type', 'ENGINEERING REPORT').upper()}", h1),
        Paragraph(
            f"<b>Investigation ID:</b> {inv['id']} &nbsp;|&nbsp; <b>Asset:</b> {inv['asset_id']} &nbsp;|&nbsp; "
            f"<b>Mode:</b> {inv.get('operating_mode')} &nbsp;|&nbsp; <b>Generated:</b> {payload['generated_utc'][:19]}Z",
            body,
        ),
        Spacer(1, 8),
        Paragraph("1. Objective & Provenance", h2),
        Paragraph(f"<b>Objective:</b> {inv.get('objective')}", body),
        Paragraph(
            f"<b>Dataset:</b> {ds.get('name', inv['dataset_id'])} | Source: {ds.get('source_type', 'N/A')} | "
            f"DOI: {ds.get('doi') or 'N/A'} | Rows: {ds.get('row_count', 'N/A')}",
            body,
        ),
        Paragraph("2. Evidence Verification & Risk Summary", h2),
        Paragraph(
            f"<b>Evidence Status:</b> {ev.get('evidence_status', inv.get('evidence_status'))} &nbsp;|&nbsp; "
            f"<b>Risk Tier:</b> {ha.get('risk_tier', 'N/A')} ({ha.get('risk_score', 'N/A')}/100) &nbsp;|&nbsp; "
            f"<b>CPDU Gate Open:</b> {ha.get('cpdu_gate_open', False)}",
            body,
        ),
        Paragraph(f"<b>Verification Rationale:</b> {ev.get('rationale', 'N/A')}", body),
    ]

    story.append(Paragraph("3. Findings, Limitations & Recommendations", h2))
    for label, key in [("Findings", "findings_json"), ("Limitations", "limitations_json"), ("Recommendations", "recommendations_json")]:
        items = json.loads(ha.get(key) or "[]")
        story.append(Paragraph(f"<b>{label}:</b>", body))
        for it in items:
            story.append(Paragraph(f"• {it}", body))

    story.append(Paragraph("4. Derating, Efficiency & IGBT Thermal Summary", h2))
    der_s = payload.get("derating_summary", {})
    eff_s = payload.get("efficiency_summary", {})
    th_s = payload.get("thermal_impact", {})
    story.append(
        Paragraph(
            f"<b>Derating Status:</b> {der_s.get('operating_status', 'N/A')} | "
            f"<b>Events:</b> {der_s.get('event_count', 0)} | "
            f"<b>Energy Loss:</b> {der_s.get('total_event_energy_loss_kwh', 'N/A')} kWh | "
            f"<b>Expected Model:</b> {der_s.get('expected_power_model', 'N/A')}",
            body,
        )
    )
    story.append(
        Paragraph(
            f"<b>Efficiency Status:</b> {eff_s.get('status', 'NOT AVAILABLE — REQUIRED INPUT NOT PRESENT')} "
            + (f"({eff_s.get('current_efficiency_pct')}%)" if eff_s.get("supported") else f"— {eff_s.get('reason', '')}"),
            body,
        )
    )
    story.append(
        Paragraph(
            f"<b>IGBT Thermal Support:</b> {'SUPPORTED (SYNTHETIC PROXY)' if th_s.get('is_synthetic_proxy') and th_s.get('junction_temp_supported') else ('SUPPORTED' if th_s.get('junction_temp_supported') else 'NOT AVAILABLE — REQUIRED INPUT NOT PRESENT')}",
            body,
        )
    )

    story.append(Paragraph("5. Applicable & Blocked Models (AEGMO)", h2))
    m_rows = [["Model ID", "Applicable", "Reason / Summary"]]
    for m in payload["model_executions"]:
        m_rows.append([m["model_id"].split("__")[-1], "YES" if m["applicable"] else "BLOCKED", m["applicability_reason"][:85]])
    t = Table(m_rows, colWidths=[140, 65, 310])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102a48")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(t)

    story.append(Paragraph("6. Engineer Approval & Audit References", h2))
    if approvals:
        for ap in approvals:
            story.append(
                Paragraph(
                    f"Decision: <b>{ap['decision']}</b> (Scope: <b>{ap.get('approval_scope', 'INSPECTION_RECOMMENDATION')}</b>) by {ap['reviewer_name']} ({ap['reviewer_role']}) — {ap.get('comments', '')}",
                    body,
                )
            )
    else:
        story.append(Paragraph("Pending human engineering approval.", body))
    story.append(Paragraph(f"Audit events recorded: {len(payload['audit_references'])}", body))

    doc.build(story)
    return buf.getvalue()


def export_report_excel_bytes(payload: dict[str, Any]) -> bytes:
    """Render multi-sheet Excel engineering workbook."""
    buf = io.BytesIO()
    inv = payload["investigation"]
    ha = payload["health_assessment"]
    ev = payload["evidence_record"]
    summary_df = pd.DataFrame(
        [
            {
                "investigation_id": inv["id"],
                "asset_id": inv["asset_id"],
                "dataset_id": inv["dataset_id"],
                "operating_mode": inv.get("operating_mode"),
                "evidence_status": ev.get("evidence_status"),
                "risk_tier": ha.get("risk_tier"),
                "risk_score": ha.get("risk_score"),
                "cpdu_gate_open": ha.get("cpdu_gate_open"),
                "rationale": ev.get("rationale"),
                "generated_utc": payload["generated_utc"],
            }
        ]
    )
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        pd.DataFrame(payload.get("parameter_table", [])).to_excel(writer, sheet_name="Parameter_Availability", index=False)
        pd.DataFrame(payload.get("derating_events", [])).to_excel(writer, sheet_name="Derating_Events", index=False)
        pd.DataFrame(payload["agent_events"]).to_excel(writer, sheet_name="Agent_Events", index=False)
        pd.DataFrame(payload["model_executions"]).to_excel(writer, sheet_name="Model_Executions", index=False)
        pd.DataFrame(payload.get("model_traceability", [])).to_excel(writer, sheet_name="Model_Traceability", index=False)
        pd.DataFrame(payload.get("value_of_information", [])).to_excel(writer, sheet_name="VOI_Missing_Inputs", index=False)
        pd.DataFrame(payload["approvals"]).to_excel(writer, sheet_name="Approvals", index=False)
        pd.DataFrame(payload["audit_references"]).to_excel(writer, sheet_name="Audit_Log", index=False)
    return buf.getvalue()


def export_report_csv_bytes(payload: dict[str, Any]) -> bytes:
    """Render flattened model execution + evidence CSV."""
    rows = []
    inv = payload["investigation"]
    ev = payload["evidence_record"]
    ha = payload["health_assessment"]
    for m in payload["model_executions"]:
        rows.append(
            {
                "investigation_id": inv["id"],
                "asset_id": inv["asset_id"],
                "dataset_id": inv["dataset_id"],
                "evidence_status": ev.get("evidence_status"),
                "risk_tier": ha.get("risk_tier"),
                "model_id": m["model_id"],
                "applicable": m["applicable"],
                "applicability_reason": m["applicability_reason"],
                "outputs_json": m["outputs_json"],
                "uncertainty_json": m["uncertainty_json"],
            }
        )
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def save_report_bundle(investigation_id: str, db: AegisDB | None = None) -> dict[str, Path]:
    """Persist PDF, Excel, and CSV report artifacts to reports/exports/."""
    payload = build_investigation_report_payload(investigation_id, db=db)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    pdf_p = REPORTS_DIR / f"{investigation_id}.pdf"
    xlsx_p = REPORTS_DIR / f"{investigation_id}.xlsx"
    csv_p = REPORTS_DIR / f"{investigation_id}.csv"
    pdf_p.write_bytes(export_report_pdf_bytes(payload))
    xlsx_p.write_bytes(export_report_excel_bytes(payload))
    csv_p.write_bytes(export_report_csv_bytes(payload))
    return {"pdf": pdf_p, "xlsx": xlsx_p, "csv": csv_p}

