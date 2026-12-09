# AGENTIC INVESTIGATION WORKFLOWS SPECIFICATION

**Implementation:** [`agents/orchestrator.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/agents/orchestrator.py) (`WORKFLOW_STATES`, `InvestigationOrchestrator`, `storage/langgraph_checkpoints.sqlite`)

---

## 1. Compiled LangGraph 10-Role / 16-State Workflow Graph

```mermaid
flowchart TD
  S0["supervisor_plan (DATA_DISCOVERY)"] --> A1["agent_1_data_intel"]
  A1 --> A2["agent_2_sensor_reliability (SENSOR_RELIABILITY_SCREENING)"]
  A2 --> A3["agent_3_operating_context (OPERATING_CONTEXT_ANALYSIS)"]
  A3 --> A4A["agent_4a_applicability (ASSET_AND_MODEL_APPLICABILITY)"]
  A4A --> A4B["agent_4b_engineering (ENGINEERING_DETERMINISTIC + DERATING)"]
  A4B --> A4C["agent_4c_model_selection (ML_FORECASTING_AND_SELECTION)"]
  A4C --> A5["agent_5_evidence_gate (CPDU_EVIDENCE_GATE + EVIDENCE_VERIFICATION)"]
  A5 -->|"INSUFFICIENT_EVIDENCE & retry_ok"| RG["supervisor_retry_gate (SUPERVISOR_RETRY_ESCALATE)"]
  RG -->|"retry"| A2
  RG -->|"budget_exhausted / halt"| A6A
  A5 -->|"SUPPORTED / WITH_LIMITATIONS / FURTHER_INV / NOT_APPLICABLE"| A6A["agent_6a_health_rul (AGEING_AND_RUL + HEALTH_ASSESSMENT)"]
  A6A --> A6B["agent_6_reporting (REPORT_AND_HUMAN_REVIEW)"]
  A6B --> END["supervisor_close (COMPLETED | ABSTAINED_INSUFFICIENT_EVIDENCE)"]
```

## 2. Explicit Workflow State Machine (`16` States)
1. `DATA_DISCOVERY` — Dynamic column/provenance audit (`Agent 1`).
2. `SENSOR_RELIABILITY_SCREENING` — MAD spike, stuck flatline & CUSUM/EWMA screening (`Agent 2`).
3. `OPERATING_CONTEXT_ANALYSIS` — Environmental/load regime isolation (`Agent 3`).
4. `ASSET_AND_MODEL_APPLICABILITY` — Polymorphic `BaseAssetModule` gating & EOL eligibility (`Agent 4a`).
5. `ENGINEERING_DETERMINISTIC_ANALYSIS` — Domain physics execution (`Agent 4b`).
6. `ML_FORECASTING_AND_SELECTION` — Artifact SHA-256 verification & experiment-driven ML execution (`Agent 4c`).
7. `CONSTRAINED_CAPABILITY_DERATING` — `P_available` / $P^2+Q^2\le S^2$ / BMS charge-discharge evaluation.
8. `AGEING_AND_RUL_EVALUATION` — Gated component wear-out & RUL evaluation.
9. `CPDU_EVIDENCE_GATE` — 6-condition `G_t` evidence filter (`Agent 5`).
10. `EVIDENCE_VERIFICATION` — Final classification into `EVIDENCE_STATUSES`.
11. `SUPERVISOR_RETRY_ESCALATE` — Bounded retry/abstention coordinator (`Agent 0`).
12. `HEALTH_ASSESSMENT` — Series-criticality aggregation & advisory risk tier (`Agent 6a`).
13. `REPORT_AND_HUMAN_REVIEW` — Engineer-facing brief & `PENDING_HUMAN_REVIEW` ticket (`Agent 6b`).
14. `COMPLETED` — Traceable investigation persisted to 20-table DB + checkpoint sqlite.
15. `ABSTAINED_INSUFFICIENT_EVIDENCE` — Honest safety stop when evidence or schema fails.
16. `FAILED` — Empty dataset / runtime fault halt with diagnostic audit trail.

---

## 3. Verified Execution Paths Across All 3 Asset Modules
- **PV Inverter (`zenodo_17775544` / `INV-1`):** Executes full AC power forecasting (`PatchTST` / `Hybrid` / `HistGB`), `P^2+Q^2<=S^2` capability audit, cleanly marks thermal $T_j$/IGBT RUL `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`, ranks VOI for installing heatsink NTC + DC VI sensors -> terminal `SUPPORTED_WITH_LIMITATIONS` / `FURTHER_INVESTIGATION_REQUIRED`.
- **Power Transformer (`transformer_etth2` / `TRF-ETTh2-01`):** Executes `ETTh2` top-oil anomaly & forecasting checks, blocks unconfigured IEC 60076-7 & cellulose RUL (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`), blocks oil-only DGA -> terminal `MODEL_NOT_APPLICABLE` / `SUPPORTED_WITH_LIMITATIONS`.
- **BESS (`bess_nasa_22964185` / `B0005`):** Executes chemistry-matched (`NASA_LCO_18650`) fade RUL + BMS charge/discharge capability while blocking `PCS_CONVERTER` RUL (`EOL-BESS-PCS-001`) -> `EXPERIMENTALLY_VALIDATED` cell trajectory trace.

