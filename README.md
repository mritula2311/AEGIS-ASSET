# Aegis Asset Intelligence — Enterprise Multi-Asset Platform (v3.2.0)

**Agentic Engineering Intelligence, Ageing, RUL & Capability Assessment Platform** covering **PV Inverters**, **Power Transformers**, and **Battery Energy Storage Systems (BESS)** — combining **Next.js 15 + TypeScript + Tailwind + Apache ECharts + Mermaid + Leaflet**, **FastAPI**, **LangGraph 10-role / 16-state Orchestration + LangChain Tools**, **AEGMO** (Adaptive Evidence-Guided Model Orchestration), **10 AI/DL & PINN Architectures** (`PatchTST`, `TFT`, `iTransformer`, `Informer`, `Autoformer`, `FEDformer`, `Vanilla Transformer`, `CNN-LSTM`, `LSTM`, `PINN`) alongside classical/physics models, `configs/*.yaml` registries, and a 20-entity SQLAlchemy/SQLite governance store.

> **Streamlit Completely Removed:** Legacy `app.py`, `ui/`, and `streamlit` dependencies have been retired and replaced by the FastAPI + Next.js enterprise stack.

## Directory Layout

- `backend/` — FastAPI v1 REST + SSE API, PBKDF2/JWT RBAC security, Pydantic schemas, TTL cache, and regression tests (`backend/tests/test_api_v1.py`).
- `frontend/` — Next.js 15 TypeScript application (24 sidebar navigation routes / 28 build routes including `/transformers`, `/bess`, and `/behaviour`, dark/light industrial cobalt-slate themes, TanStack Table/Query, ECharts, Mermaid, Leaflet).
- `engineering/` — Deterministic domain physics, constrained capability derating (`P^2 + Q^2 <= S^2`), CPDU 6-gate evidence filter, `v2.0.0` Knowledge Graph, EOL/Warranty Registry, and 19-parameter Versioned Parameter Registry.
- `configs/` — Governed YAML configuration suite (`application.yaml` .. `visualization.yaml`) loaded safely via `config.load_yaml_config()`.
- `agents/`, `asset_modules/`, `data/`, `models/`, `reports/`, `research/`, `storage/`, `training/` — Hardened Python modules, public benchmark pipelines (`Zenodo 17775544`, `ETTh2`, `NASA PCoE 22964185`), and multi-asset comparison runners (`training/experiments.py`).
- `deliverables/` — 20 required engineering, physics, AI Transformer, uncertainty, workflow, and regression deliverable reports plus `engineering_knowledge_graph.json` and `REPRODUCIBILITY_MANIFEST.json`.
- `audit/` — Static AST zero-hardcoding scanner (`audit/zero_hardcoding_scan.py`) & independent v3 technical audit artifacts.

## Quick Run Commands

```powershell
# Terminal 1 — Start FastAPI Backend (http://127.0.0.1:8000 | Swagger: /docs)
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"
python -m uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — Start Next.js Frontend (http://localhost:3000)
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence\frontend"
npm run dev
```

## Automated Verification

```powershell
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"
python -m pytest -v tests/test_aegis_platform.py tests/test_multi_asset_engines.py backend/tests/test_api_v1.py
python audit/zero_hardcoding_scan.py
```

## Safety & Scientific Boundaries

- **Decision-support only:** Zero PLC/SCADA write-back, setpoint modification, or autonomous maintenance execution.
- **Provenance & asset separation:** `MEASURED_PUBLIC` (`Zenodo 17775544`, `ETTh2`, `NASA 22964185`) and `SYNTHETIC_PROXY` benchmarks are never merged; thermal/RUL models remain gated (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` / `MODEL_NOT_APPLICABLE`) without calibrated physical inputs and EOL criteria, and geospatial maps never invent unverified coordinates.
