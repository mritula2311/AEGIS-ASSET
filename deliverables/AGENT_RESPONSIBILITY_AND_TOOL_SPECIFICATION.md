# Deliverable 8 — Agent Responsibility & Tool Specification

**Implementation:** [`agents/orchestrator.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/agents/orchestrator.py) (10 logical agent roles / LangGraph `StateGraph` + `@tool` deterministic wrappers).

**Strict Mathematical Boundary:** LLMs cannot perform ungrounded arithmetic, invent parameters, alter evidence states, or bypass verification. All computations execute in deterministic Python functions/tools.

---

| Agent ID & Role | Entry Condition | Registered Tools & Physics Calls | Typed Outputs | Exit / Abstention Behaviour |
|---|---|---|---|---|
| **Agent 0 — Supervisor / Orchestrator** | Investigation request validated (`asset_id`, `dataset_id`, `asset_type`) | `create_dependency_plan`, `select_asset_module`, `enforce_budget`, SQLite thread checkpointing | 9-step ordered plan, `step_counter`, retry count, terminal `workflow_state` | Cannot bypass `agent_5_evidence_gate`; escalates via `supervisor_retry_gate` when `INSUFFICIENT_EVIDENCE` |
| **Agent 1 — Data Intelligence** | Active dataset & asset filter | `tool_inspect_dataset_schema`, missingness & timestamp span discovery, `provenance_map` | `row_count`, `available_signals`, `missingness_pct`, `quality_event_count`, `provenance_map` | Enters `FAILED` workflow state if 0 telemetry rows exist |
| **Agent 2 — Sensor Reliability** | `a1_out` populated | `detect_spikes_mad`, `detect_stuck_sensors`, `tool_evaluate_cusum_ewma_drift`, step-wise `Q_t` | `mean_quality_q`, `low_quality_pct`, `stuck_sensor_signals`, `spike_counts`, `drift_cusum_ewma` | Flags unreliable sensors (`mean_quality_q < q_min`) so CPDU refuses degradation update |
| **Agent 3 — Operating Context** | `a2_out` populated | Asset-specific context summarization (PV irradiance/power vs Transformer oil/load vs BESS temp/SOC/cycles) | `a3_out` context regime metrics | Separates high ambient/operating stress from degradation |
| **Agent 4a — Asset & Model Applicability** | Operating context ready | `BaseAssetModule.check_model_applicability`, `evaluate_eol_eligibility`, `tool_evaluate_eol_gate` | `applicable_models`, `blocked_models`, `eol_eligibility` | Blocks models (`MODEL_NOT_APPLICABLE`) & blocks RUL (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`) when inputs missing |
| **Agent 4b — Engineering Investigation & Capability** | Applicability verified | `BaseAssetModule.run_engineering_analysis`, capability derating `P_available`, Rainflow, `tool_rank_voi_recommendations` | `eng_outputs` (efficiency, derating, capability, IEC/BESS metrics, `voi_ranked`) | Never runs uncalibrated physics equations without opt-in/config |
| **Agent 4c — Model Selection & Forecasting** | `eng_outputs` populated | Reads `model_selection_report_<dataset_id>.json`, SHA-256 artifact verify, runs registered ML/UQ, computes model disagreement | `model_executions`, `disagreement_mean/pair`, `cpdu_summary` | Uses experiment selection metadata rather than hardcoded asset rankings |
| **Agent 5 — Evidence Verification & CPDU Gate** (`agent_5_evidence_gate`) | `a4_out` & `model_executions` ready | `evaluate_cpdu_evidence_gate` (6 conditions), epistemic UQ check (`GPR max_std`), disagreement gate | `EvidenceRecord` (`evidence_status`, `checks_json`, `missing_evidence_json`, `rationale`) | Routes to `supervisor_retry_gate` on `INSUFFICIENT_EVIDENCE`; non-bypassable |
| **Agent 6a — Health, Ageing & RUL Assessment** | Evidence gate completed | Aggregates verified component EOL/RUL status + advisory `risk_score` / `risk_tier` | `risk_tier`, `risk_score`, `rul_assessment` | Propagates `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` if EOL criteria unverified |
| **Agent 6b — Report & Human Review** (`agent_6_reporting`) | `health_prelim` computed | Synthesizes evidence-tagged findings, limitations, VOI actions, and `engineering_report_brief` | `HealthAssessment` + `PENDING_HUMAN_REVIEW` | Decision-support only; routes consequential actions to engineer approval |

