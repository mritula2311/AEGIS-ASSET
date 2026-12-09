# Aegis Asset Intelligence — Enterprise Web Platform (v3.1.0)

**Agentic Engineering Intelligence & Asset Reliability Platform** combining **Next.js 15 + TypeScript + Tailwind + Apache ECharts + React Flow + Leaflet**, **FastAPI**, **LangGraph + LangChain**, **AEGMO** (Adaptive Evidence-Guided Model Orchestration), 59 preserved ML/DL/UQ/anomaly artifacts, and a 20-entity SQLAlchemy/SQLite governance store.

> **Streamlit Completely Removed:** Legacy `app.py`, `ui/`, and `streamlit` dependencies have been retired and replaced by the FastAPI + Next.js enterprise stack.

## Directory Layout

- `backend/` — FastAPI v1 REST + SSE API, PBKDF2/JWT RBAC security, Pydantic schemas, TTL cache, and regression tests (`backend/tests/test_api_v1.py`).
- `frontend/` — Next.js 15 TypeScript application (18 navigation routes + dynamic asset detail, dark/light control-room themes, TanStack Table/Query, ECharts, React Flow, Leaflet).
- `agents/`, `asset_modules/`, `data/`, `engineering/`, `models/`, `reports/`, `research/`, `storage/`, `training/` — Preserved & hardened Python engineering modules and `59` trained artifacts.
- `audit/independent_v3_audit/` — Independent v3.0.0 technical audit findings & deliverables.
- `docs/` — Architecture, Installation/Deployment, API Reference, Migration Report, Known Limitations, and Regression Report.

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
python -m pytest -v tests/test_aegis_platform.py backend/tests/test_api_v1.py
```

## Safety & Scientific Boundaries

- **Decision-support only:** Zero PLC/SCADA write-back, setpoint modification, or autonomous maintenance execution.
- **Provenance separation:** `MEASURED_PUBLIC` (`Zenodo 17775544`) and `SYNTHETIC_PROXY` benchmarks are never merged; thermal/RUL models remain blocked without calibrated physical inputs, and geospatial maps never invent unverified coordinates.
