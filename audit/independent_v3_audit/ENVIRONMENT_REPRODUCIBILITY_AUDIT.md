# 2. Environment & Reproducibility Audit (`ENVIRONMENT_REPRODUCIBILITY_AUDIT.md`)

**Audit Date:** 2026-12-08 | **Manifest:** `AUDIT_ENVIRONMENT_MANIFEST.txt` | **Overall Category Verdict:** **PARTIAL**

## 1. Environment Summary (Measured)
- **Project Directory:** `D:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence` (`v3.0.0`, legacy v1 files present in parent root `../index.html`, `../model_metadata.json`, `../pv_inverter_training_dataset.csv`).
- **OS & Hardware:** `Windows-11-10.0.26300-SP0`, 16 logical CPU cores (`Intel64 Family 6 Model 197 Stepping 2`), `31.4 GB` total RAM, `NVIDIA GeForce RTX 5060 Laptop GPU`.
- **Python & Core Stack:** Python `3.12.10`, SQLite `3.49.1`, PyTorch `2.14.1+cu130` (`CUDA available: True`), `scikit-learn 1.9.0`, `xgboost 3.4.1`, `catboost 1.2.10`, `lightgbm 4.7.0`, `langgraph 1.2.25`, `langchain-core 1.9.2`, `langchain` **NOT_INSTALLED**, `sqlalchemy 2.0.44`, `streamlit 1.60.0`, `plotly 6.9.0`, `reportlab 5.1.0`, `openpyxl 3.1.5`, `pytest 9.1.1`.
- **Environment Variables & External APIs:** `OPENAI_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `AEGIS_DB_URL` are all **UNSET**. Live network required ONLY when executing `data.prepare_public_data` against `zenodo.org`. Offline modeling, LangGraph investigations, UI rendering, and test suite execute without external APIs.

## 2. Reproducibility & Dependency Assessment

| Req ID | Requirement | Classification | Evidence & File Reference | Severity | Recommended Correction |
|---|---|---|---|---|---|
| ENV-01 | Dependency manifests & lock files | **PARTIAL** | Only loose lower-bound `requirements.txt` exists (`>=`); no `pyproject.toml`, `poetry.lock`, `uv.lock`, or pinned hash lock file. `psutil` used optionally wasn't listed; `pytorch-forecasting` (for TFT) absent. | MEDIUM | Generate a pinned `requirements.lock` / `uv.lock` alongside `requirements.txt`. |
| ENV-02 | Fixed random seeds across ML & DL | **PASS** | `RANDOM_SEED = 42` applied across `sklearn`, `xgboost`, `catboost`, `lightgbm`, `torch.manual_seed`, `np.random.seed` in `training/train_models.py` & `training/temporal_dl.py`. | LOW | Note CuDNN non-determinism across GPU hardware without `torch.use_deterministic_algorithms(True)`. |
| ENV-03 | Saved training config & package metadata in model cards | **PASS** | `_save_model_artifact` writes `.card.json` containing Python/library versions, seed, feature list, excluded leakage list, and validation protocol. | INFORMATIONAL | None. |
| ENV-04 | Fresh-process model reload & inference | **PASS** | `audit_part2_ml_dl_uq.py` reloaded all **59/59** `.joblib` and `.pt` artifacts in a fresh Python process (`failed_reload = []`, `card_metric_mismatches = []`). | INFORMATIONAL | Use `weights_only=True` or SafeTensors for PyTorch `.pt` files in production instead of pickle-enabled `torch.load`. |
| ENV-05 | Offline operation without LLM keys | **PASS** | Executed `InvestigationOrchestrator.run_investigation()` and `pytest` with all LLM API env vars unset (`neg_09_offline_no_llm_key` succeeded cleanly). | INFORMATIONAL | Explicitly state in UI/docs that offline orchestration uses deterministic Python + LangGraph routing, not an active LLM. |
| ENV-06 | Self-containment inside app root | **PARTIAL** | `config.py:20` references parent directory `SYNTHETIC_FALLBACK_CSV = PROJECT_ROOT / "pv_inverter_training_dataset.csv"`, outside `aegis_asset_intelligence/`. | LOW | Move fallback CSV inside `data/synthetic/` so `aegis_asset_intelligence/` is cleanly self-contained. |
| ENV-07 | Windows App Control execution safety | **PARTIAL** | Direct `streamlit.exe` launcher is blocked by Windows App Control; `python -m streamlit run app.py` is required. | LOW | Document `python -m` entrypoint prominently in install scripts (`README.md` updated). |

