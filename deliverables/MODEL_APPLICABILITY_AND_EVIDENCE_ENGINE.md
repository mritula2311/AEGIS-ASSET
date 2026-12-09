# Deliverable 10 — Model Applicability & Evidence Engine Specification

**Implementation:** [`engineering/models.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/models.py) (`check_model_applicability`, `rank_value_of_information`), [`asset_modules/`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/asset_modules/registry.py), [`engineering/cpdu.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/cpdu.py), and `agent_5_evidence_gate`.

---

## 1. Four-Layer Evidence Verification Gate
1. **Signal & Parameter Contract Gate (`AEGMO`):** Every model family declares `required_signals`, `required_config`, `assumptions`, and `prohibited_claims`. Absence of any required input transitions the model to `MODEL_NOT_APPLICABLE` before execution.
2. **Provenance Verification:** Telemetry carrying `SYNTHETIC_PROXY` triggers `SUPPORTED_WITH_LIMITATIONS` or synthetic-track tagging and is never promoted as field validation.
3. **6-Condition CPDU Persistence Gate (`evaluate_cpdu_evidence_gate`):** Ensures residuals against context-conditioned baselines are statistically robust (rolling MAD), persistent ($P_t \ge 0.50$), high-quality ($Q_t \ge 0.70$), in-regime, model-applicable, and evidence-sufficient before permitting state updates.
4. **Cross-Model Disagreement & Epistemic Uncertainty Gate:** Measures pairwise prediction discrepancies (`disagreement_mean > 2.5`) and GPR uncertainty (`max_std > 4.5`). When exceeded, `agent_5_evidence_gate` escalates to `FURTHER_INVESTIGATION_REQUIRED` rather than silently averaging conflicting outputs, and ranks missing measurements via transparent Value of Information (VOI).

## 2. Formal Evidence Status Outputs (`EVIDENCE_STATUSES`)
- `SUPPORTED`
- `SUPPORTED_WITH_LIMITATIONS`
- `FURTHER_INVESTIGATION_REQUIRED`
- `INSUFFICIENT_EVIDENCE`
- `MODEL_NOT_APPLICABLE`

