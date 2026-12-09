"""Pydantic v2 request and response schemas for AEGIS Asset Intelligence FastAPI v1."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=2, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    display_name: str
    role: str


class InvestigationCreateRequest(BaseModel):
    asset_id: str = Field(..., min_length=1, max_length=64)
    dataset_id: str = Field(..., min_length=1, max_length=64)
    asset_type: Literal["PV_INVERTER", "POWER_TRANSFORMER", "BESS"] = "PV_INVERTER"
    objective: str = Field(
        default="Assess operational health, AEGMO model agreement, CPDU persistence, and evidence status.",
        min_length=5,
        max_length=500,
    )
    operating_mode: str = Field(default="Public Historical Data", max_length=80)
    date_start: str | None = None
    date_end: str | None = None
    signal_subset: list[str] | None = None
    model_families: list[str] | None = None
    analysis_depth: Literal["standard", "deep"] = "standard"
    max_steps: int = Field(default=12, ge=6, le=20)
    cpdu_window: int = Field(default=12, ge=4, le=36)
    cpdu_z: float = Field(default=2.5, ge=1.0, le=5.0)
    cpdu_pmin: float = Field(default=0.5, ge=0.2, le=0.95)
    cpdu_qmin: float = Field(default=0.7, ge=0.3, le=0.99)


class ApprovalCreateRequest(BaseModel):
    asset_id: str = Field(..., min_length=1, max_length=64)
    decision: Literal["APPROVED", "DEFERRED", "REJECTED"]
    approval_scope: Literal["INSPECTION_RECOMMENDATION", "ENGINEERING_CONCLUSION"] = "INSPECTION_RECOMMENDATION"
    comments: str = Field(default="", max_length=500)


class AlertAckRequest(BaseModel):
    decision: Literal["ACKNOWLEDGED", "RESOLVED", "ACTIVE"]
    notes: str = Field(default="", max_length=500)


class ThresholdPolicyUpdateRequest(BaseModel):
    min_expected_power_kw: float = Field(default=2.0, ge=0.2, le=50.0)
    derating_suspected_pct: float = Field(default=8.0, ge=1.0, le=50.0)
    derating_confirmed_pct: float = Field(default=15.0, ge=2.0, le=80.0)
    derating_severe_pct: float = Field(default=25.0, ge=5.0, le=90.0)
    min_consecutive_intervals: int = Field(default=3, ge=1, le=24)
    efficiency_drop_warn_pct: float = Field(default=2.0, ge=0.2, le=15.0)
    efficiency_drop_crit_pct: float = Field(default=4.0, ge=0.5, le=25.0)
    cpdu_qmin: float = Field(default=0.7, ge=0.3, le=0.99)


class ModelLifecycleUpdateRequest(BaseModel):
    model_id: str = Field(..., min_length=2, max_length=128)
    new_status: Literal["REGISTERED", "EXPERIMENTAL", "APPROVED", "DEPRECATED"]
    notes: str = Field(default="", max_length=500)


class ModelPredictRequest(BaseModel):
    dataset_id: str | None = None
    asset_id: str | None = None
    features_input: dict[str, float] | None = None
    limit_rows: int = Field(default=200, ge=1, le=2000)


class ReportGenerateRequest(BaseModel):
    investigation_id: str = Field(..., min_length=3, max_length=64)
    report_type: str = Field(default="Engineering Investigation Report", max_length=128)
    format: Literal["pdf", "xlsx", "csv", "json"] = "pdf"


class SystemSettingsUpdateRequest(BaseModel):
    max_agent_steps: int = Field(default=12, ge=6, le=20)
    cpdu_window: int = Field(default=12, ge=4, le=36)
    cpdu_z: float = Field(default=2.5, ge=1.0, le=5.0)
    cpdu_pmin: float = Field(default=0.5, ge=0.2, le=0.95)
    cpdu_qmin: float = Field(default=0.7, ge=0.3, le=0.99)

