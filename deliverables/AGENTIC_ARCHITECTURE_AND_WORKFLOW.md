# Deliverable 9 — Agentic Architecture & 16-State Workflow Specification

**Implementation:** [`agents/orchestrator.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/agents/orchestrator.py) + `storage/langgraph_checkpoints.sqlite` + `storage/db.py`.

---

## 1. Compiled LangGraph Topology
```mermaid
flowchart TD
  START((START)) --> S0["supervisor_plan (Agent 0)"]
  S0 --> A1["agent_1_data_intel (Agent 1)"]
  A1 --> A2["agent_2_sensor_reliability (Agent 2)"]
  A2 --> A3["agent_3_operating_context (Agent 3)"]
  A3 --> A4a["agent_4a_applicability (Agent 4a)"]
  A4a --> A4b["agent_4b_engineering (Agent 4b)"]
  A4b --> A4c["agent_4c_model_selection (Agent 4c)"]
  A4c --> A5["agent_5_evidence_gate (Agent 5 + 6-Gate CPDU)"]
  A5 -->|INSUFFICIENT_EVIDENCE & retries < max| SR["supervisor_retry_gate (Agent 0)"]
  A5 -->|Otherwise| A6a["agent_6a_health_rul (Agent 6a)"]
  SR --> A6a
  A6a --> A6b["agent_6_reporting (Agent 6b)"]
  A6b --> SC["supervisor_close (Agent 0 + SQLite Checkpoint)"]
  SC --> END((END))
```

## 2. Sixteen Explicit Deterministic Workflow States
`DATA_DISCOVERY` $\to$ `SENSOR_RELIABILITY_SCREENING` $\to$ `OPERATING_CONTEXT_ANALYSIS` $\to$ `ASSET_AND_MODEL_APPLICABILITY` $\to$ `ENGINEERING_DETERMINISTIC_ANALYSIS` $\to$ `ML_FORECASTING_AND_SELECTION` $\to$ `CONSTRAINED_CAPABILITY_DERATING` $\to$ `AGEING_AND_RUL_EVALUATION` $\to$ `CPDU_EVIDENCE_GATE` $\to$ `EVIDENCE_VERIFICATION` $\to$ (`SUPERVISOR_RETRY_ESCALATE`) $\to$ `HEALTH_ASSESSMENT` $\to$ `REPORT_AND_HUMAN_REVIEW` $\to$ terminal state (`COMPLETED` | `ABSTAINED_INSUFFICIENT_EVIDENCE` | `FAILED`).

## 3. Conditional Routing & Governance Invariants
1. **Sensor Quality Failure:** If $Q_t < Q_{\min}$, CPDU holds persistent state $D_t$ frozen ($G_t = 0$), `agent_5_evidence_gate` assigns `INSUFFICIENT_EVIDENCE`, `supervisor_retry_gate` increments retries & escalates missing requirements, and terminal state logs `ABSTAINED_INSUFFICIENT_EVIDENCE`.
2. **Model Inapplicability:** `agent_4a_applicability` blocks unsupported models before execution (`MODEL_NOT_APPLICABLE`); VOI prioritizes which measurements/parameters unlock the most capability.
3. **Human-in-the-Loop:** `agent_6_reporting` always emits `human_decision_status = PENDING_HUMAN_REVIEW`, separating inspection recommendations from confirmed conclusions.

