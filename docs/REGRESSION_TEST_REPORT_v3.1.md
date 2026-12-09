# AEGIS Asset Intelligence v3.1 — Regression & Migration Verification Report

**Verification Date:** `2026-12-08` | **Pytest Result:** `13 passed in 21.35s` | **Next.js Production Build:** `21/21 routes built cleanly`

## 1. Automated Regression Suite Results (`tests/test_aegis_platform.py` + `backend/tests/test_api_v1.py`)

| Test Case | Outcome | Scope Verified |
|---|---|---|
| `test_dynamic_inventory_classification_handles_singular_and_plural` | **PASSED** | Zenodo singular/plural CSV inventory classification |
| `test_zenodo_raw_checksums_and_processed_alignment` | **PASSED** | 7 raw Zenodo MD5 hashes & `67,096`-row canonical alignment (`r > 0.85`) |
| `test_engineering_calculations_cusum_ewma_and_safety_blocks` | **PASSED** | DC/AC power, `igbt_losses_kw=None`, RC missing-param block, Rainflow, Miner block, CUSUM/EWMA, Monte-Carlo |
| `test_multi_asset_module_isolation` | **PASSED** | `PV_INVERTER` (`ACTIVE_VALIDATED`) vs `POWER_TRANSFORMER` & `BESS` (`DEVELOPMENT_UNCONFIGURED`, `MODEL_NOT_APPLICABLE`) |
| `test_aegmo_applicability_and_voi` | **PASSED** | Applicability blocking & VOI prioritization |
| `test_leakage_audit_dl_sequences_and_model_cards` | **PASSED** | Zero cross-inverter sequences & all Track A `.card.json` leakage exclusions |
| `test_track_c_ablation_b0_to_b8` | **PASSED** | Reproducible B0–B8 ablation manifest generation |
| `test_langgraph_supervisor_retry_lifecycle_and_reports` | **PASSED** | LangGraph retry escalation, FK-enabled 20-table SQLite commits, RBAC & 5 ReportLab/XLSX/CSV exports |
| `test_fastapi_enterprise_endpoints_and_no_streamlit` | **PASSED** | Confirms `app.py` & `ui/` removed, `"streamlit"` absent from `requirements.txt`, `/health` & `/api/v1/*` operational |
| `test_api_all_read_endpoints_and_no_fabricated_coords` | **PASSED** | Verified `/api/v1/*` read routes & `coordinates_available: False` without invented lat/lon |
| `test_rbac_auth_prediction_and_isolated_module_rejection` | **PASSED** | Real JWT RBAC (`Viewer` 403, `Engineer` 200 predict & 403 promote, `Lead` 200 settings) & `POWER_TRANSFORMER` 400 block |
| `test_filesystem_path_redaction_in_api_responses` | **PASSED** | Local filesystem paths redacted cleanly from JSON payloads |
| `test_p0_hardening_corrupt_artifact_deprecated_block_and_fk_enforced` | **PASSED** | SQLite `PRAGMA foreign_keys=ON` verified; `DEPRECATED` model blocked; corrupt `.joblib` caught safely without crash |

## 2. Frontend Production Build & Live Server Verification
- **`frontend/` Build (`node ./node_modules/next/dist/bin/next build`):** Compiled with TypeScript `strict: true` (`0` type errors, `21/21` static/dynamic routes generated: `/`, `/fleet`, `/assets`, `/assets/[assetId]`, `/performance`, `/thermal`, `/data-quality`, `/model-lab`, `/investigations`, `/aegmo`, `/reliability`, `/inspection`, `/engineering-library`, `/reports`, `/model-registry`, `/dataset-registry`, `/agents`, `/governance`, `/settings`).
- **Preserved Artifacts Verified:** All `59` `.joblib`/`.pt` models in `models/artifacts/` and `aegis_platform.db` persisted cleanly with pre-load SHA-256 verification active.

