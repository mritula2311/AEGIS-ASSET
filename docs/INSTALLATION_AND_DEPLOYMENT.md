# AEGIS Asset Intelligence v3.1 — Installation, Startup & Deployment Guide

## 1. Prerequisites
- Python `3.12+`
- Node.js `20+` (verified on `v24.14.0` / `npm 11.9.0`)
- Existing `aegis_platform.db` and `models/artifacts/` (or run `python -m data.prepare_public_data --record-id 17775544` and `python -m training.train_models`)

## 2. Backend Setup & Launch
```powershell
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"
python -m pip install -r requirements.txt

# Optional environment variables
# $env:AEGIS_JWT_SECRET = "<strong-random-secret>"
# $env:AEGIS_DB_URL = "postgresql+psycopg2://user:pass@host:5432/aegis"

# Start FastAPI backend on port 8000 (Windows App Control safe invocation)
python -m uvicorn backend.app.main:app --reload --port 8000
```
OpenAPI Swagger UI: `http://127.0.0.1:8000/docs` | ReDoc: `http://127.0.0.1:8000/redoc`

## 3. Frontend Setup & Launch
```powershell
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence\frontend"
npm install
npm run dev
```
Open Web Application: `http://localhost:3000`

*(Note: `frontend/package.json` invokes `node ./node_modules/next/dist/bin/next` directly so `cmd.exe` does not break on the `&` character in `INTERNSHIP L&T`.)*

## 4. Production Build & Startup
```powershell
# Frontend production bundle
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence\frontend"
npm run build
npm run start

# Backend multi-worker production server (Linux/container or Windows single-process SQLite)
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

## 5. Demo RBAC Accounts (For Controlled Technical Demonstrations)
- `viewer` / `aegis-viewer` (`Viewer` — read-only)
- `engineer` / `aegis-engineer` (`Reliability Engineer` — investigations, predictions, uploads, approvals)
- `lead` / `aegis-lead` (`Lead Reviewer` — `APPROVED` / `DEPRECATED` model lifecycle, runtime settings)
- `admin` / `aegis-admin` (`Platform Administrator` — full platform governance)

