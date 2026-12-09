# AGENT RESPONSIBILITY AND TOOL MAPPING SPECIFICATION

**Orchestrator Module:** [`agents/orchestrator.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/agents/orchestrator.py) (10 logical agent roles / LangGraph `StateGraph` + deterministic `@tool` wrappers)
**API Exposure:** `GET /api/v1/agents/management`

---

## 1. Zero-LLM-Arithmetic Principle
All engineering physics, sensor quality filtering (`Q_t`), CUSUM/EWMA drift statistics, Bayesian/split-conformal intervals, and CPDU state updates execute in **deterministic versioned Python tools**. The orchestration layer plans dependencies, invokes registered tools, logs `ToolExecution` & `AgentEvent` records in SQLite, verifies evidence, and routes outputs cleanly to human review.

---

## 2. Ten Agent Roles, Inputs, Deterministic Tools & Failure Modes

| Role ID | LangGraph Node | Primary Inputs | Bound Deterministic Functions & LangChain `@tool`s | Outputs | Guardrail / Failure Mode |
|---|---|---|---|---|---|
| **Agent 0 — Supervisor** | `supervisor_plan`, `supervisor_retry_gate`, `supervisor_close` | `asset_id`, `dataset_id`, `asset_type`, `safety_limits` | Dependency DAG planner, step/retry budget, SQLite checkpoint persistence | `workflow_state`, `step_counter`, retry verdict | Cannot bypass `agent_5_evidence_gate`; bounds retries (`max_retries <= 2`) |
| **Agent 1 — Data Intelligence** | `agent_1_data_intel` | Raw/canonical DataFrame + dataset registry | `tool_inspect_dataset_schema`, timestamp span & gap audit, signal provenance map | `available_signals`, `missingness_pct`, `quality_event_count` | Enters `FAILED` if 0 rows exist |
| **Agent 2 — Sensor Reliability** | `agent_2_sensor_reliability` | `df`, `available_signals`, threshold policy | `detect_spikes_mad`, `detect_stuck_sensors`, `tool_evaluate_cusum_ewma_drift`, `Q_t` | `mean_quality_q`, `stuck_sensor_signals`, `drift_cusum_ewma` | Drops `Q_t < q_min (0.70)` so corrupted telemetry triggers `INSUFFICIENT_EVIDENCE` |
| **Agent 3 — Operating Context** | `agent_3_operating_context` | `df`, `asset_type` | Regime statistics (`irradiance`, `ambient_temp`, transformer load, BESS SOC/cycle range) | `a3_out` operating context summary | Prevents nocturnal zero-PV or low-load intervals from triggering derating false alarms |
| **Agent 4a — Applicability** | `agent_4a_applicability` | `available_signals`, `asset_config`, `asset_type` | `BaseAssetModule.check_model_applicability`, `evaluate_eol_eligibility`, `tool_evaluate_eol_gate` | `applicable_models`, `blocked_models`, `eol_eligibility` | Blocks inapplicable models (`MODEL_NOT_APPLICABLE`) & blocks ungrounded RUL |
| **Agent 4b — Engineering** | `agent_4b_engineering` | `df`, `asset_config`, `a4a_out` | `asset_mod.run_engineering_analysis`, capability derating `P_available`, `tool_rank_voi_recommendations` | `eng_outputs`, `capability_derating`, `voi_ranked` | Never guesses missing datasheet or heat-run constants |
| **Agent 4c — Model Selection** | `agent_4c_model_selection` | `dataset_id`, `df`, artifact store | Loads `model_selection_report_<dataset_id>.json`, SHA-256 check, executes registered models | `model_executions`, `disagreement_mean/pair`, `cpdu_trace` | Never uses hardcoded model selection or mixes synthetic cards into measured tracks |
| **Agent 5 — Evidence Gate** | `agent_5_evidence_gate` | `a2..a4` outputs & model residuals | `evaluate_cpdu_evidence_gate` (6 conditions), GPR epistemic check, provenance gate | `EvidenceRecord` (`evidence_status`, `checks_json`, `missing_evidence_json`) | Non-bypassable; routes `INSUFFICIENT_EVIDENCE` to `supervisor_retry_gate` |
| **Agent 6a — Health & RUL** | `agent_6a_health_rul` | Verified `evidence_record`, `eol_eligibility` | `aggregate_component_health`, gated RUL extraction, advisory `risk_score` / `risk_tier` | `risk_tier`, `risk_score`, `rul_assessment` | Emits `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` cleanly on gated RUL |
| **Agent 6b — Report & Review** | `agent_6_reporting` | All `a1..a6a` structured summaries | `engineering_report_brief` generator + `ApprovalRecord` queue (`PENDING_HUMAN_REVIEW`) | `HealthAssessment` & report export payload | Separates inspection recommendations from engineering facts; zero OT actuation |

