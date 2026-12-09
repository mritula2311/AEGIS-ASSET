"""Relational storage layer implementing all 20 Aegis traceability & lifecycle entities (SQLite/PostgreSQL)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    desc,
    event,
    func,
    text,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from config import DB_PATH

Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _file_sha256(path_str: str | None) -> str | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class Asset(Base):
    __tablename__ = "assets"
    id = Column(String(64), primary_key=True)
    site_name = Column(String(128), nullable=False, default="Default PV Site")
    asset_type = Column(String(64), nullable=False, default="PV_INVERTER")
    name = Column(String(128), nullable=False)
    dataset_id = Column(String(64), nullable=True)
    status = Column(String(32), nullable=False, default="REGISTERED")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AssetConfiguration(Base):
    __tablename__ = "asset_configurations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    asset_id = Column(String(64), ForeignKey("assets.id"), nullable=False, index=True)
    version = Column(String(32), nullable=False, default="v1.0")
    rated_power_kw = Column(Float, nullable=True)
    rack_area_m2 = Column(Float, nullable=True)
    rth_jc_c_per_kw = Column(Float, nullable=True)
    rth_ca_c_per_kw = Column(Float, nullable=True)
    cth_j_per_c = Column(Float, nullable=True)
    fatigue_curve_available = Column(Boolean, default=False)
    parameters_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Dataset(Base):
    __tablename__ = "datasets"
    id = Column(String(64), primary_key=True)
    name = Column(String(200), nullable=False)
    source_type = Column(String(64), nullable=False)
    doi = Column(String(128), nullable=True)
    license = Column(String(64), nullable=True)
    retrieved_utc = Column(String(64), nullable=True)
    raw_checksums_json = Column(Text, default="{}")
    processed_path = Column(String(512), nullable=False)
    manifest_path = Column(String(512), nullable=True)
    row_count = Column(Integer, default=0)
    start_timestamp = Column(String(64), nullable=True)
    end_timestamp = Column(String(64), nullable=True)
    provenance_summary_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(String(64), ForeignKey("datasets.id"), nullable=False, index=True)
    version = Column(String(32), nullable=False)
    row_count = Column(Integer, default=0)
    manifest_path = Column(String(512), nullable=True)
    checksum_sha256 = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Signal(Base):
    __tablename__ = "signals"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(String(64), ForeignKey("datasets.id"), nullable=False, index=True)
    signal_name = Column(String(128), nullable=False)
    canonical_name = Column(String(128), nullable=False)
    unit = Column(String(32), nullable=True)
    provenance = Column(String(64), nullable=False)
    derivation = Column(Text, nullable=True)
    missing_pct = Column(Float, default=0.0)


class Measurement(Base):
    __tablename__ = "measurements"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(String(64), ForeignKey("datasets.id"), nullable=False, index=True)
    asset_id = Column(String(64), ForeignKey("assets.id"), nullable=False, index=True)
    timestamp = Column(String(64), nullable=False, index=True)
    ac_power_kw = Column(Float, nullable=True)
    irradiance_wm2 = Column(Float, nullable=True)
    ambient_temp_c = Column(Float, nullable=True)
    heatsink_temp_c = Column(Float, nullable=True)
    junction_temp_c = Column(Float, nullable=True)
    efficiency_pct = Column(Float, nullable=True)
    provenance_tag = Column(String(64), nullable=False)


class DataQualityEvent(Base):
    __tablename__ = "data_quality_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(String(64), ForeignKey("datasets.id"), nullable=False, index=True)
    asset_id = Column(String(64), nullable=True, index=True)
    signal_name = Column(String(128), nullable=False)
    event_type = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)
    count = Column(Integer, default=1)
    details = Column(Text, nullable=False)
    window_start = Column(String(64), nullable=True)
    window_end = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ModelRecord(Base):
    __tablename__ = "models"
    id = Column(String(128), primary_key=True)
    name = Column(String(128), nullable=False)
    version = Column(String(32), nullable=False)
    asset_type = Column(String(64), nullable=False, default="PV_INVERTER")
    category = Column(String(64), nullable=False)
    dataset_id = Column(String(64), nullable=False, index=True)
    target_name = Column(String(128), nullable=True)
    target_provenance = Column(String(64), nullable=False)
    features_json = Column(Text, default="[]")
    metrics_json = Column(Text, default="{}")
    validation_protocol = Column(String(128), nullable=False)
    artifact_path = Column(String(512), nullable=True)
    artifact_checksum = Column(String(64), nullable=True)
    approval_status = Column(String(32), nullable=False, default="REGISTERED")
    limitations = Column(Text, nullable=False)
    trained_at = Column(String(64), nullable=False)


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    model_id = Column(String(128), ForeignKey("models.id"), nullable=False, index=True)
    version = Column(String(32), nullable=False)
    lifecycle_state = Column(String(32), nullable=False, default="REGISTERED")
    artifact_path = Column(String(512), nullable=True)
    artifact_checksum = Column(String(64), nullable=True)
    promoted_by = Column(String(128), nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class TrainingRun(Base):
    __tablename__ = "training_runs"
    id = Column(String(64), primary_key=True)
    dataset_id = Column(String(64), nullable=False, index=True)
    asset_type = Column(String(64), nullable=False, default="PV_INVERTER")
    model_count = Column(Integer, default=0)
    random_seed = Column(Integer, default=42)
    status = Column(String(32), nullable=False, default="COMPLETED")
    summary_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    training_run_id = Column(String(64), nullable=True, index=True)
    model_id = Column(String(128), nullable=False, index=True)
    dataset_id = Column(String(64), nullable=False)
    split_type = Column(String(64), nullable=False)
    metrics_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ModelExecution(Base):
    __tablename__ = "model_executions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String(64), ForeignKey("investigations.id"), nullable=True, index=True)
    model_id = Column(String(128), nullable=False, index=True)
    asset_id = Column(String(64), nullable=False)
    dataset_id = Column(String(64), nullable=False)
    applicable = Column(Boolean, default=True)
    applicability_reason = Column(Text, nullable=False)
    outputs_json = Column(Text, default="{}")
    uncertainty_json = Column(Text, default="{}")
    runtime_ms = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Investigation(Base):
    __tablename__ = "investigations"
    id = Column(String(64), primary_key=True)
    asset_id = Column(String(64), nullable=False, index=True)
    asset_type = Column(String(64), nullable=False, default="PV_INVERTER")
    dataset_id = Column(String(64), nullable=False, index=True)
    operating_mode = Column(String(64), nullable=False, default="Public Historical Data")
    objective = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="RUNNING")
    evidence_status = Column(String(64), nullable=False, default="FURTHER_INVESTIGATION_REQUIRED")
    supervisor_plan_json = Column(Text, default="[]")
    summary_json = Column(Text, default="{}")
    initiated_by = Column(String(64), default="Reliability Engineer")
    started_at = Column(DateTime(timezone=True), default=utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class AgentEvent(Base):
    __tablename__ = "agent_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String(64), ForeignKey("investigations.id"), nullable=False, index=True)
    step_index = Column(Integer, nullable=False)
    agent_id = Column(String(64), nullable=False)
    agent_name = Column(String(128), nullable=False)
    status = Column(String(32), nullable=False)
    tool_calls_json = Column(Text, default="[]")
    inputs_json = Column(Text, default="{}")
    outputs_json = Column(Text, default="{}")
    error_message = Column(Text, nullable=True)
    retries = Column(Integer, default=0)
    runtime_ms = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ToolExecution(Base):
    __tablename__ = "tool_executions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String(64), ForeignKey("investigations.id"), nullable=False, index=True)
    agent_id = Column(String(64), nullable=False)
    tool_name = Column(String(128), nullable=False)
    status = Column(String(32), nullable=False, default="COMPLETED")
    inputs_json = Column(Text, default="{}")
    outputs_json = Column(Text, default="{}")
    runtime_ms = Column(Float, default=0.0)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"
    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String(64), ForeignKey("investigations.id"), nullable=False, index=True)
    asset_id = Column(String(64), nullable=False)
    evidence_status = Column(String(64), nullable=False)
    provenance_verified = Column(Boolean, default=False)
    applicability_verified = Column(Boolean, default=False)
    consistency_verified = Column(Boolean, default=False)
    disagreement_score = Column(Float, nullable=True)
    checks_json = Column(Text, default="[]")
    missing_evidence_json = Column(Text, default="[]")
    rationale = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class HealthAssessment(Base):
    __tablename__ = "health_assessments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String(64), ForeignKey("investigations.id"), nullable=False, index=True)
    asset_id = Column(String(64), nullable=False)
    risk_tier = Column(String(32), nullable=False)
    risk_score = Column(Float, nullable=False)
    cpdu_gate_open = Column(Boolean, default=False)
    evidence_status = Column(String(64), nullable=False)
    findings_json = Column(Text, default="[]")
    limitations_json = Column(Text, default="[]")
    recommendations_json = Column(Text, default="[]")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ApprovalRecord(Base):
    __tablename__ = "approval_records"
    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String(64), ForeignKey("investigations.id"), nullable=False, index=True)
    asset_id = Column(String(64), nullable=False)
    reviewer_name = Column(String(128), nullable=False)
    reviewer_role = Column(String(64), nullable=False)
    decision = Column(String(32), nullable=False)
    approval_scope = Column(String(64), nullable=False, default="INSPECTION_RECOMMENDATION")
    comments = Column(Text, default="")
    report_version = Column(String(32), default="v2.1")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class ReportRecord(Base):
    __tablename__ = "reports"
    id = Column(String(64), primary_key=True)
    investigation_id = Column(String(64), ForeignKey("investigations.id"), nullable=False, index=True)
    report_type = Column(String(128), nullable=False)
    format = Column(String(32), nullable=False)
    file_path = Column(String(512), nullable=False)
    generated_by = Column(String(128), default="Reliability Engineer")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    actor = Column(String(128), nullable=False)
    role = Column(String(64), nullable=False)
    action = Column(String(128), nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(128), nullable=False)
    details_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AegisDB:
    """Thread-safe database repository for all 20 traceability and lifecycle entities."""

    def __init__(self, db_url: str | None = None):
        if db_url is None:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            db_url = f"sqlite:///{DB_PATH}"
        connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
        self.engine = create_engine(db_url, future=True, connect_args=connect_args)
        if db_url.startswith("sqlite"):
            @event.listens_for(self.engine, "connect")
            def _set_sqlite_pragmas(dbapi_conn, _conn_record):
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA foreign_keys=ON")
                cur.execute("PRAGMA journal_mode=WAL")
                cur.close()
        Base.metadata.create_all(self.engine)
        self._ensure_sqlite_migrations()
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

    def _ensure_sqlite_migrations(self) -> None:
        if not str(self.engine.url).startswith("sqlite"):
            return
        alter_stmts = [
            ("models", "asset_type", "ALTER TABLE models ADD COLUMN asset_type VARCHAR(64) NOT NULL DEFAULT 'PV_INVERTER'"),
            ("models", "artifact_checksum", "ALTER TABLE models ADD COLUMN artifact_checksum VARCHAR(64)"),
            ("models", "approval_status", "ALTER TABLE models ADD COLUMN approval_status VARCHAR(32) NOT NULL DEFAULT 'REGISTERED'"),
            ("investigations", "asset_type", "ALTER TABLE investigations ADD COLUMN asset_type VARCHAR(64) NOT NULL DEFAULT 'PV_INVERTER'"),
            ("approval_records", "approval_scope", "ALTER TABLE approval_records ADD COLUMN approval_scope VARCHAR(64) NOT NULL DEFAULT 'INSPECTION_RECOMMENDATION'"),
        ]
        with self.engine.begin() as conn:
            for tbl, col, stmt in alter_stmts:
                cols = [r[1] for r in conn.execute(text(f"PRAGMA table_info({tbl})")).fetchall()]
                if col not in cols:
                    conn.execute(text(stmt))

    def log_audit(
        self,
        actor: str,
        role: str,
        action: str,
        entity_type: str,
        entity_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        with self.Session() as s:
            s.add(
                AuditLog(
                    actor=actor,
                    role=role,
                    action=action,
                    entity_type=entity_type,
                    entity_id=str(entity_id),
                    details_json=json.dumps(details or {}),
                )
            )
            s.commit()

    def register_dataset_and_assets(
        self,
        dataset_meta: dict[str, Any],
        signals_meta: list[dict[str, Any]],
        quality_events: list[dict[str, Any]],
        assets_meta: list[dict[str, Any]],
        measurement_sample: list[dict[str, Any]] | None = None,
    ) -> None:
        ds_id = dataset_meta["id"]
        with self.Session() as s:
            existing = s.get(Dataset, ds_id)
            if existing:
                for k, v in dataset_meta.items():
                    if hasattr(existing, k):
                        setattr(existing, k, v)
            else:
                s.add(Dataset(**dataset_meta))
            s.flush()

            s.add(
                DatasetVersion(
                    dataset_id=ds_id,
                    version=dataset_meta.get("version", "2.0.0"),
                    row_count=int(dataset_meta.get("row_count", 0)),
                    manifest_path=dataset_meta.get("manifest_path"),
                    checksum_sha256=_file_sha256(dataset_meta.get("processed_path")),
                )
            )

            s.query(Signal).filter(Signal.dataset_id == ds_id).delete()
            for sig in signals_meta:
                s.add(Signal(dataset_id=ds_id, **sig))

            s.query(DataQualityEvent).filter(DataQualityEvent.dataset_id == ds_id).delete()
            for ev in quality_events:
                s.add(DataQualityEvent(dataset_id=ds_id, **ev))

            for a in assets_meta:
                asset_obj = s.get(Asset, a["id"])
                if asset_obj:
                    asset_obj.name = a["name"]
                    asset_obj.dataset_id = ds_id
                    asset_obj.site_name = a.get("site_name", asset_obj.site_name)
                else:
                    s.add(
                        Asset(
                            id=a["id"],
                            name=a["name"],
                            site_name=a.get("site_name", "PV Fleet"),
                            asset_type=a.get("asset_type", "PV_INVERTER"),
                            dataset_id=ds_id,
                            status="REGISTERED",
                        )
                    )
                has_cfg = s.query(AssetConfiguration).filter(AssetConfiguration.asset_id == a["id"]).first()
                if not has_cfg:
                    s.add(
                        AssetConfiguration(
                            asset_id=a["id"],
                            version="v1.0",
                            rated_power_kw=a.get("rated_power_kw"),
                            rack_area_m2=a.get("rack_area_m2"),
                            fatigue_curve_available=False,
                            parameters_json=json.dumps(a.get("config_extra", {})),
                        )
                    )

            if measurement_sample:
                s.query(Measurement).filter(Measurement.dataset_id == ds_id).delete()
                for row in measurement_sample:
                    s.add(Measurement(dataset_id=ds_id, **row))

            s.add(
                AuditLog(
                    actor="DataPipeline",
                    role="Platform Administrator",
                    action="DATASET_REGISTERED",
                    entity_type="datasets",
                    entity_id=ds_id,
                    details_json=json.dumps({"rows": dataset_meta.get("row_count", 0)}),
                )
            )
            s.commit()

    def register_model(self, model_meta: dict[str, Any]) -> None:
        checksum = model_meta.get("artifact_checksum") or _file_sha256(model_meta.get("artifact_path"))
        payload = {**model_meta, "artifact_checksum": checksum}
        payload.setdefault("asset_type", "PV_INVERTER")
        payload.setdefault("approval_status", "REGISTERED")

        with self.Session() as s:
            existing = s.get(ModelRecord, payload["id"])
            if existing:
                # Preserve existing approval status unless explicitly changed via lifecycle promotion
                prev_status = existing.approval_status
                for k, v in payload.items():
                    if hasattr(existing, k) and k != "approval_status":
                        setattr(existing, k, v)
                if prev_status not in ("APPROVED", "DEPRECATED"):
                    existing.approval_status = payload["approval_status"]
            else:
                s.add(ModelRecord(**payload))

            s.add(
                ModelVersion(
                    model_id=payload["id"],
                    version=payload["version"],
                    lifecycle_state=payload["approval_status"],
                    artifact_path=payload.get("artifact_path"),
                    artifact_checksum=checksum,
                    notes="Registered from offline training pipeline",
                )
            )
            s.add(
                EvaluationRun(
                    model_id=payload["id"],
                    dataset_id=payload["dataset_id"],
                    split_type=payload["validation_protocol"],
                    metrics_json=payload.get("metrics_json", "{}"),
                )
            )
            s.commit()

    def record_training_run(self, run_id: str, dataset_id: str, model_count: int, seed: int, summary: dict[str, Any]) -> None:
        with self.Session() as s:
            existing = s.get(TrainingRun, run_id)
            if not existing:
                s.add(
                    TrainingRun(
                        id=run_id,
                        dataset_id=dataset_id,
                        asset_type="PV_INVERTER",
                        model_count=model_count,
                        random_seed=seed,
                        status="COMPLETED",
                        summary_json=json.dumps(summary),
                    )
                )
                s.commit()

    def update_model_lifecycle(
        self,
        model_id: str,
        new_status: str,
        actor: str,
        role: str,
        notes: str = "",
    ) -> None:
        if new_status not in ("REGISTERED", "EXPERIMENTAL", "APPROVED", "DEPRECATED"):
            raise ValueError(f"Unsupported lifecycle state: {new_status}")
        if role not in ("Reliability Engineer", "Lead Reviewer", "Platform Administrator"):
            raise PermissionError(f"Role `{role}` is read-only and cannot modify model lifecycle state.")
        if new_status in ("APPROVED", "DEPRECATED") and role not in ("Lead Reviewer", "Platform Administrator"):
            raise PermissionError("Only Lead Reviewer or Platform Administrator can promote to APPROVED or mark DEPRECATED.")
        with self.Session() as s:
            m = s.get(ModelRecord, model_id)
            if not m:
                raise ValueError(f"Model {model_id} not found.")
            m.approval_status = new_status
            s.add(
                ModelVersion(
                    model_id=model_id,
                    version=m.version,
                    lifecycle_state=new_status,
                    artifact_path=m.artifact_path,
                    artifact_checksum=m.artifact_checksum,
                    promoted_by=actor,
                    notes=notes,
                )
            )
            s.add(
                AuditLog(
                    actor=actor,
                    role=role,
                    action=f"MODEL_LIFECYCLE_{new_status}",
                    entity_type="models",
                    entity_id=model_id,
                    details_json=json.dumps({"version": m.version, "notes": notes}),
                )
            )
            s.commit()

    def save_investigation_bundle(
        self,
        investigation: dict[str, Any],
        agent_events: list[dict[str, Any]],
        model_executions: list[dict[str, Any]],
        evidence_record: dict[str, Any],
        health_assessment: dict[str, Any],
        tool_executions: list[dict[str, Any]] | None = None,
    ) -> None:
        inv_id = investigation["id"]
        with self.Session() as s:
            existing = s.get(Investigation, inv_id)
            if existing:
                for k, v in investigation.items():
                    if hasattr(existing, k):
                        setattr(existing, k, v)
            else:
                s.add(Investigation(**investigation))
            s.flush()

            for ev in agent_events:
                s.add(AgentEvent(investigation_id=inv_id, **ev))
            for te in (tool_executions or []):
                s.add(ToolExecution(investigation_id=inv_id, **te))
            for me in model_executions:
                s.add(ModelExecution(investigation_id=inv_id, **me))
            s.add(EvidenceRecord(investigation_id=inv_id, **evidence_record))
            s.add(HealthAssessment(investigation_id=inv_id, **health_assessment))
            s.add(
                AuditLog(
                    actor=investigation.get("initiated_by", "Reliability Engineer"),
                    role="Reliability Engineer",
                    action="INVESTIGATION_COMPLETED",
                    entity_type="investigations",
                    entity_id=inv_id,
                    details_json=json.dumps(
                        {
                            "asset_id": investigation["asset_id"],
                            "evidence_status": investigation["evidence_status"],
                        }
                    ),
                )
            )
            s.commit()

    def save_approval(
        self,
        investigation_id: str,
        asset_id: str,
        reviewer_name: str,
        reviewer_role: str,
        decision: str,
        comments: str,
        report_version: str = "v3.1",
        approval_scope: str = "INSPECTION_RECOMMENDATION",
    ) -> None:
        if reviewer_role not in ("Reliability Engineer", "Lead Reviewer", "Platform Administrator"):
            raise PermissionError(f"Role `{reviewer_role}` is not authorized to record engineering approvals.")
        if approval_scope not in ("INSPECTION_RECOMMENDATION", "ENGINEERING_CONCLUSION"):
            raise ValueError(f"Invalid approval_scope: {approval_scope}")
        with self.Session() as s:
            inv = s.get(Investigation, investigation_id)
            if (
                approval_scope == "ENGINEERING_CONCLUSION"
                and decision == "APPROVED"
                and inv is not None
                and inv.evidence_status in ("FURTHER_INVESTIGATION_REQUIRED", "INSUFFICIENT_EVIDENCE", "MODEL_NOT_APPLICABLE")
            ):
                raise ValueError(
                    f"Cannot confirm ENGINEERING_CONCLUSION when evidence_status is `{inv.evidence_status}`. "
                    "Approve INSPECTION_RECOMMENDATION (follow-up measurement/inspection) instead."
                )
            s.add(
                ApprovalRecord(
                    investigation_id=investigation_id,
                    asset_id=asset_id,
                    reviewer_name=reviewer_name,
                    reviewer_role=reviewer_role,
                    decision=decision,
                    approval_scope=approval_scope,
                    comments=comments,
                    report_version=report_version,
                )
            )
            s.add(
                AuditLog(
                    actor=reviewer_name,
                    role=reviewer_role,
                    action=f"ENGINEERING_APPROVAL_{decision}",
                    entity_type="investigations",
                    entity_id=investigation_id,
                    details_json=json.dumps({"asset_id": asset_id, "approval_scope": approval_scope, "comments": comments}),
                )
            )
            s.commit()

    def register_report(self, report_id: str, investigation_id: str, report_type: str, fmt: str, file_path: str, actor: str) -> None:
        with self.Session() as s:
            s.add(
                ReportRecord(
                    id=report_id,
                    investigation_id=investigation_id,
                    report_type=report_type,
                    format=fmt,
                    file_path=file_path,
                    generated_by=actor,
                )
            )
            s.add(
                AuditLog(
                    actor=actor,
                    role="Reliability Engineer",
                    action="REPORT_EXPORTED",
                    entity_type="reports",
                    entity_id=report_id,
                    details_json=json.dumps({"investigation_id": investigation_id, "format": fmt, "type": report_type}),
                )
            )
            s.commit()

    def fetch_table(self, model_cls: Any, limit: int = 200, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        with self.Session() as s:
            q = s.query(model_cls)
            if filters:
                for k, v in filters.items():
                    if v is not None and hasattr(model_cls, k):
                        q = q.filter(getattr(model_cls, k) == v)
            if hasattr(model_cls, "created_at"):
                q = q.order_by(desc(model_cls.created_at))
            elif hasattr(model_cls, "started_at"):
                q = q.order_by(desc(model_cls.started_at))
            elif hasattr(model_cls, "id"):
                q = q.order_by(desc(model_cls.id))
            rows = q.limit(limit).all()
            return [{c.name: getattr(r, c.name) for c in model_cls.__table__.columns} for r in rows]

    def count_rows(self) -> dict[str, int]:
        tables = [
            Asset,
            AssetConfiguration,
            Dataset,
            DatasetVersion,
            Signal,
            Measurement,
            DataQualityEvent,
            ModelRecord,
            ModelVersion,
            TrainingRun,
            EvaluationRun,
            ModelExecution,
            Investigation,
            AgentEvent,
            ToolExecution,
            EvidenceRecord,
            HealthAssessment,
            ApprovalRecord,
            ReportRecord,
            AuditLog,
        ]
        with self.Session() as s:
            return {t.__tablename__: int(s.query(func.count()).select_from(t).scalar() or 0) for t in tables}


def get_db() -> AegisDB:
    return AegisDB()
