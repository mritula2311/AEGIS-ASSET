# 22. Final Recommendations & Prioritized Remediation Roadmap (`FINAL_RECOMMENDATIONS_AND_REMEDIATION_ROADMAP.md`)

**Prepared By:** Independent Technical Audit (`v3.0.0`) | **Policy:** Do NOT modify code during audit; prioritize fixes cleanly below.

---

## P0 — Critical Safety, Scientific Validity & Data-Integrity Fixes (Must Resolve First)

1. **Eliminate Oracle Label Leakage in AEGMO `B0`–`B8` Ablations (`research/ablation_b0_b8.py:97-98`):**
   - **Defect:** `B7` and `B8` currently evaluate `~true_sf` and `(q_t < 0.7) | true_sf` using the ground-truth sensor-fault mask, making zero unsupported conclusions circular. Additionally, `B7` and `B8` are identical except for `tool_call_count`, and `B2` reuses the physics baseline `exp`.
   - **Fix:** Replace `B2` with true ML regressor residuals, replace `B7` with actual cross-model disagreement (`|Hybrid - RF| > threshold`) + CUSUM/EWMA drift detector outputs (without reading `true_sf`), and make `B8` execute the actual end-to-end `InvestigationOrchestrator` gate across blinded scenarios.
2. **Fix Fault Classifier Train/Test Stratification (`training/train_models.py:761-788`):**
   - **Defect:** Chronological 80/20 split on `synthetic_pv_benchmark` places 100% of `DC_ARC_SIGNATURE` only in test and 3 other fault classes only in train, yielding `0%` fault recall disguised as `95.0%` majority-class accuracy.
   - **Fix:** Redesign synthetic fault scenarios to recur across the timeline (or use event-grouped stratified 5-fold CV ensuring every fault class is represented in both train and test), and report per-class PR-AUC, F1, and event-level detection latency.
3. **Add Pre-Load SHA-256 Integrity Check & Exception Guard (`agents/orchestrator.py:405`, `ui/services.py:206`):**
   - **Defect:** `joblib.load()` crashes `agent_4` cleanly with an unhandled `KeyError: 79` on corrupted artifacts (`neg_08`) and ignores `ModelRecord.artifact_checksum`.
   - **Fix:** Verify file SHA-256 against `ModelRecord.artifact_checksum` prior to deserialization, wrap `joblib.load` / `torch.load` (`weights_only=True` or SafeTensors) in `try/except`, record `FAILED` model execution cleanly, and isolate failing artifacts without aborting the investigation.
4. **Enforce `DEPRECATED` Runtime Exclusion & Fix RBAC Deprecation Bypass (`storage/db.py:527-535`, `agents/orchestrator.py:385`):**
   - **Defect:** `Viewer` role can downgrade models to `DEPRECATED` or `REGISTERED`, `EXPERIMENTAL` is unsupported, and `agent_4` still executes `DEPRECATED` models.
   - **Fix:** Restrict ALL `update_model_lifecycle` transitions and `save_approval` to authorized roles at the DB layer, add `"EXPERIMENTAL"`, filter `approval_status != "DEPRECATED"` in `agent_4` & `apply_registered_inference`, and enable `PRAGMA foreign_keys=ON` + `WAL` mode on SQLite connect.

## P1 — Important Engineering, Deep Learning & Agent Orchestration Fixes

5. **Fix DL Temporal Gap-Crossing Windows & Horizon Card Metadata (`training/temporal_dl.py:30`, `train_models.py:622`):**
   - Split per-inverter series into contiguous time segments wherever `timestamp.diff() > 15 min` before creating sliding windows (`1,079–1,120` gap events in Zenodo `17775544`), standardize DL targets `y` on `tr_sub` so `LSTM`/`GRU` converge on `~60 °C` thermal data, run live `.pt` inference inside `agent_4`, and correct `.card.json` `"horizon": 0` (or shift target to `end_idx + 1`).
6. **Eliminate Pre-Split Median Leakage & Simultaneous-Timestamp Row Splits (`training/train_models.py:282, 146`):**
   - Compute imputation medians strictly inside `tr` (`fit` on train, `transform` on test) and split multi-asset DataFrames by unique timestamp cutoff rather than raw integer index (fixing `2024-05-01 16:25:00` overlap across inverters).
7. **Wire Predictive Uncertainty & Physical Unit Sanity Checks into `Agent 5` (`agents/orchestrator.py:585-649`):**
   - Incorporate `GPR` `std` / OOD flags and `conformal_histgb` interval widths into `Agent 5` evidence checks, enforce pre-inference unit plausibility bounds (blocking `1000x` W-as-kW mistakes as `MODEL_NOT_APPLICABLE`), and decouple `agent_4` `hybrid_residual` from DB row ordering.
8. **Adopt Persistent Checkpointing & Remove Mutable `_runtime_context` (`agents/orchestrator.py:133-134`):**
   - Replace in-memory `MemorySaver` with `SqliteSaver` / `PostgresSaver` for process-restart recovery and store runtime telemetry references keyed per `thread_id` (not shared mutable `self._runtime_context`).
9. **Refine Open-Meteo Timestamp Alignment Precision (`data/pipeline.py:222`):**
   - Replace `.hour` floor truncation with continuous `hour + minute/60` (`+3.25h` vs Solcast, sensitivity-tested against `-3h` vs `-4h` across seasons).

## P2 — Research Improvements

10. Evaluate Adaptive / Conformalized Quantile Regression (`CQR`) so Zenodo `90%` nominal coverage does not drop to `80.2%` in high irradiance and `79.95%` on `INV-2` under seasonal shift.
11. Upgrade static `voi_catalog` to analytical posterior-variance / decision-theoretic Expected Value of Information (`EVPI`), add multi-seed DL confidence intervals, and optionally implement `TFT`/`PINN` if calibrated multi-node RC thermal parameters become available.
12. Onboard validated public **Power Transformer** (e.g., IEC thermal + DGA benchmarks) and **BESS** (e.g., NASA/CALCE cell ageing datasets) via polymorphic `BaseAssetModule` delegation.

## P3 — Performance, UX & Operational Maturity

13. Update `tests/scalability_benchmark.py` to run warm multi-repetition latency stats across ALL `26` models, add pinned dependency lock files (`uv.lock`), move fallback dataset inside `aegis_asset_intelligence/`, enforce authentication behind reverse proxy before multi-user deployment, remove hard `limit=50` DB fetch caps in `Model Lab`, and persist UI-triggered report downloads to `reports` table.

