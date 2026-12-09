# 10. AEGMO Research Contribution & Ablation Audit (`AEGMO_RESEARCH_AUDIT.md`)

**Sources Audited:** `engineering/models.py:305-571`, `research/ablation_b0_b8.py`, `agents/orchestrator.py` | **Verdict:** **FAIL (B0–B8 Ablation Circularity) / PARTIAL (Core AEGMO Architecture)**

## 1. Audit of Five Claimed AEGMO Mechanisms

| Mechanism | Implemented & Where | Executed Runtime? | Audit Evaluation & Limitations |
|---|---|---|---|
| **1. Engineering Capability Graph** | `MODEL_CAPABILITY_REGISTRY` (`engineering/models.py:307-388`) | Yes (`agent_4`) | Static list of 8 model families mapping required signals/config/assumptions/prohibited claims. Works cleanly cleanly blocking `Zenodo 24791229`, Transformer, BESS, and Zenodo thermal/RUL. Not dynamically inferred from a graph DB yet. |
| **2. Constraint-Based Model Applicability** | `check_model_applicability` (`engineering/models.py:506-570`) + `asset_modules/*` | Yes (`agent_4`, `Model Lab`) | **Works well** for missing columns/config & synthetic checks. **Weakness:** checks only presence (`notna().any()`) and config existence — does NOT enforce physical unit ranges (e.g., passed `neg_04` W-disguised-as-kW into ML models). |
| **3. Cross-Model Consistency Investigation** | Pairwise diff across `model_preds` (`orchestrator.py:514-526`), `agent_5` `disagreement_mean > 2.5` | Yes (`agent_4`, `agent_5`) | **Works conceptually**, but compares raw `max(|pred_i - pred_j|)` across *all* regressors (so one poor OLS/SVR model raises max disagreement regardless of ensemble consensus). |
| **4. Value-of-Information (VOI) Investigation** | `rank_value_of_information` (`engineering/models.py:391-469`) + `@tool` | Yes (`agent_4`, `AI Centre`, `Reports`) | Uses a static heuristic dictionary (`voi_catalog`, e.g., `heatsink_temp_c=0.92`) rather than formal expected posterior variance reduction $E[\Delta \text{Var}]$ or decision-theoretic EVPI. Useful engineering triage heuristic, but NOT an analytical information-theoretic EVPI calculation. |
| **5. Evidence-Based Decision & Abstention** | `agent_5_evidence_gate` (`orchestrator.py:585-650`) | Yes (unbypassable final node before `agent_6`) | Enforces 5-status taxonomy cleanly (`MODEL_NOT_APPLICABLE`, `INSUFFICIENT_EVIDENCE`, `FURTHER_INVESTIGATION_REQUIRED`, `SUPPORTED_WITH_LIMITATIONS`, `SUPPORTED`). Missing uncertainty integration (`UQ-04`). |

## 2. CRITICAL SCIENTIFIC AUDIT OF `B0`–`B8` ABLATION (`research/ablation_b0_b8.py`)
Reproducing and reading lines 71–199 of `research/ablation_b0_b8.py` exposed **three serious methodological flaws** that invalidate strong statistical/novelty claims from the current ablation tables:

1. **CRITICAL CIRCULARITY — ORACLE GROUND TRUTH `true_sf` USED INSIDE `B7` AND `B8` (`lines 97–98`)!!**
   ```python
   ("B7", "Disagreement + VOI gated", lambda: (persist_p >= 0.5) & (q_t >= 0.7) & (~true_sf), lambda: (q_t < 0.7) | true_sf, 7),
   ("B8", "Full AEGMO Orchestration", lambda: (persist_p >= 0.5) & (q_t >= 0.7) & (~true_sf), lambda: (q_t < 0.7) | true_sf, 8),
   ```
   - `true_sf` is the **ground-truth sensor-fault label vector** (`true_sensor_fault`)!
   - Plugging `~true_sf` into `pred_fn` and `(q_t < 0.7) | true_sf` into `abstain_fn` mathematically guarantees `unsupported_conclusions = int(np.sum(pred_deg & true_sf & (~abstain))) == 0` and boosts synthetic `correct_abstentions` from `51` (`B6`) to `81` (`B7/B8`) — pure **label leakage / circular evaluation**! It does NOT evaluate an actual unsupervised disagreement detector (`|pred_hyb - pred_rf|`) or CUSUM/EWMA sensor-drift rule!
2. **`B7` and `B8` Have Identical Boolean Logic:** Except for the hard-coded integer `tool_call_count` (`7` vs `8`), `B7` and `B8` run identical masks (`runtime_ms = 0.003 ms`). Neither invokes the real `InvestigationOrchestrator` LangGraph workflow.
3. **`B2` ("ML-only smoothed residual") Reuses `exp` (`tj_expected` / `exp_p`):** All of `B1`, `B2`, `B3` compute `res = obs - exp` against the **same** physics array `exp` rather than independent RF/ML predictions. And `public_ablation` adds `thermal_blocked_count` strictly to `code in ("B0", "B1", "B2", "B3")` by manual rule (`line 113`).

## 3. Novelty & Scientific Contribution Assessment
- **Established Methods Reused:** ASTM Rainflow, Miner's rule, 1st-order RC thermal, CUSUM/EWMA, Split Conformal, Ensemble trees, LangGraph StateGraph.
- **Actual Architectural Strength:** Integrating domain-gated model applicability (`check_model_applicability`), mandatory `Agent 5` abstention gating, sensor-quality persistence filtering (`CPDU`), and VOI missing-sensor prioritization into one traceable audit pipeline is a coherent applied-systems contribution (`systems engineering novelty`).
- **Required Experiments to Support Publication / Research Claims:** Replace `B0–B8` oracle `true_sf` logic with *real* independent detector execution (`CUSUM/EWMA` drift score + cross-model disagreement `|Hybrid - RF|` + full `InvestigationOrchestrator` end-to-end runs) on blinded synthetic and independent plant datasets with multi-seed confidence intervals.

## 4. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| AEG-01 | Capability graph & constraint-based applicability blocking | **PASS** | `check_model_applicability` blocks Zenodo `24791229`, thermal RC, and RUL without parameters. | LOW | Add physical unit/range assertions inside applicability check. |
| AEG-02 | Non-bypassable Agent 5 evidence gate & 5-state abstention | **PASS** | Graph topology enforces `agent_5_evidence_gate` prior to `agent_6_reporting`. | LOW | Integrate `uncertainty_json` bounds into `agent_5`. |
| AEG-03 | VOI missing-input prioritization | **PARTIAL** | `rank_value_of_information` uses static scores (`voi_catalog`) rather than analytical uncertainty reduction. | MEDIUM | Clarify static heuristic nature in docs or implement entropy/variance reduction VOI. |
| AEG-04 | Independent, non-circular `B0`–`B8` ablation evaluation | **FAIL** | `research/ablation_b0_b8.py:97-98` leaks ground-truth `true_sf` directly into `B7` and `B8`; `B7` & `B8` are identical; `B2` reuses `exp`. | **CRITICAL** | Rewrite `B2`, `B7`, `B8` to execute real ML predictors, real disagreement/CUSUM-EWMA drift detectors (without touching `true_sf`), and full LangGraph runs. |

