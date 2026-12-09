# AEGIS Agentic Orchestration & 16-State Workflow Specification

**Status Classification:** `Implemented`, `Executed`, and `Independently verified` in `agents/orchestrator.py` (LangGraph `StateGraph` + SQLite checkpoint snapshots).

---

## 1. Decision-Support Boundary
AEGIS is strictly decision-support software. No agent or LangChain `@tool` can actuate switchgear, alter inverter active/reactive power setpoints, dispatch BESS charge/discharge commands, or auto-approve maintenance work orders. All consequential recommendations route to human engineering review (`PENDING_HUMAN_REVIEW`).

## 2. Ten Logical Agent Roles

| Logical Role | LangGraph Node(s) | Deterministic / ML Responsibilities | Mandatory Restrictions |
|---|---|---|---|
| **Agent 0 — Supervisor / Orchestrator** | `supervisor_plan`, `supervisor_retry_gate`, `supervisor_close` | Builds dependency-aware 9-step investigation plan, enforces `max_steps` / `max_retries`, manages retry/escalation when `INSUFFICIENT_EVIDENCE`, persists thread checkpoints | Cannot bypass `agent_5_evidence_gate` or alter agent outputs |
| **Agent 1 — Data Intelligence Agent** | `agent_1_data_intel` | Discovers available signals, computes missingness %, queries signal provenance & data-quality events via `tool_inspect_dataset_schema` | Never alters provenance tags |
| **Agent 2 — Sensor Reliability Agent** | `agent_2_sensor_reliability` | Evaluates MAD spike counts, rolling stuck-sensor flatlines, physical bounds plausibility, CUSUM/EWMA drift (`tool_evaluate_cusum_ewma_drift`), and step-wise `Q_t` | Cannot impute missing thermal targets as measured |
| **Agent 3 — Operating Context Agent** | `agent_3_operating_context` | Summarizes PV loading/irradiance, transformer oil/load regime, or BESS cycling/SOC/temp operating context | Strictly isolated per `asset_type` |
| **Agent 4a — Asset Identification & Model Applicability Agent** | `agent_4a_applicability` | Dispatches polymorphic `BaseAssetModule`, checks every signal/parameter contract (`AEGMO`), and runs `tool_evaluate_eol_gate` | Blocks inapplicable models (`MODEL_NOT_APPLICABLE`) and missing EOL (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`) |
| **Agent 4b — Engineering Investigation Agent** | `agent_4b_engineering` | Invokes `asset_mod.run_engineering_analysis`, capability derating (`P_available`), PV/Transformer/BESS physics, and `tool_rank_voi_recommendations` | Never invents coefficients when datasheet parameters are absent |
| **Agent 4c — Model Selection & Forecasting Agent** | `agent_4c_model_selection` | Reads persisted `model_selection_report_<dataset_id>.json` (NO hardcoded ranking), verifies SHA-256 artifact checksums, runs registered models, computes disagreement & prepares CPDU trace | Cannot promote or invent unapproved model scores |
| **Agent 5 — Evidence Verification & CPDU Gate Agent** | `agent_5_evidence_gate` | Enforces 6-gate `evaluate_cpdu_evidence_gate`, checks provenance, epistemic UQ (`GPR max_std`), disagreement, and assigns formal `EVIDENCE_STATUSES` | Non-bypassable abstention (`INSUFFICIENT_EVIDENCE` / `MODEL_NOT_APPLICABLE`) |
| **Agent 6a — Health, Ageing & RUL Assessment Agent** | `agent_6a_health_rul` | Aggregates Miner damage / IEC cellulose LOL / BESS SOH_EOL trajectory only if `eol_eligibility == ELIGIBLE`; computes advisory `risk_score` & `risk_tier` | Propagates `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` cleanly whenever unverified |
| **Agent 6b — Report Generation & Human Review Agent** | `agent_6_reporting` | Synthesizes evidence-tagged findings, model limitations, ranked VOI recommendations, and `engineering_report_brief` | Separates inspection recommendations from engineering conclusions |

## 3. Sixteen Explicit Workflow States (`WORKFLOW_STATES`)
1. `DATA_DISCOVERY`
2. `SENSOR_RELIABILITY_SCREENING`
3. `OPERATING_CONTEXT_ANALYSIS`
4. `ASSET_AND_MODEL_APPLICABILITY`
5. `ENGINEERING_DETERMINISTIC_ANALYSIS`
6. `ML_FORECASTING_AND_SELECTION`
7. `CONSTRAINED_CAPABILITY_DERATING`
8. `AGEING_AND_RUL_EVALUATION`
9. `CPDU_EVIDENCE_GATE`
10. `EVIDENCE_VERIFICATION`
11. `SUPERVISOR_RETRY_ESCALATE`
12. `HEALTH_ASSESSMENT`
13. `REPORT_AND_HUMAN_REVIEW`
14. `COMPLETED`
15. `ABSTAINED_INSUFFICIENT_EVIDENCE`
16. `FAILED`

Every step persists a transition record in `storage/langgraph_checkpoints.sqlite` (`workflow_checkpoints`) alongside the 20-entity `aegis.db` investigation bundle.

