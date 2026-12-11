# AEGIS Asset Intelligence

**Agentic Engineering Intelligence, Asset Health, Ageing, Derating & Remaining Useful Life Platform**  
*Decision-Support Only · Zero PLC/SCADA Write-Back · Strict Public & Benchmark Provenance Separation*

AEGIS Asset Intelligence is an industrial engineering intelligence platform built to assess **asset health, performance derating, conversion efficiency, thermal stress, irreversible component ageing, and evidence-gated Remaining Useful Life (RUL)** across three independent electrical asset modules:

1. **Photovoltaic (PV) Inverters** *(Primary active operational module — Zenodo `17775544` + `synthetic_pv_benchmark`)*
2. **Power Transformers** *(Independent module — `ETTh2` top-oil benchmark + IEC 60076-7:2018 thermal/ageing models)*
3. **Battery Energy Storage Systems (BESS)** *(Independent module — NASA PCoE Zenodo `22964185` cycling trajectories + Coulomb SOH / 2-RC ECM / Particle Filter RUL)*

> **Runtime Note:** Streamlit has been completely retired. AEGIS runs on a decoupled **Next.js 15 TypeScript** frontend (`http://localhost:3000`) backed by **FastAPI** (`http://127.0.0.1:8000`) and a **20-entity SQLAlchemy/SQLite** persistence layer.

---

## 1. Key Capabilities

- **Fleet-Wide & Drill-Down Asset Intelligence:** Multi-inverter fleet comparison (KPIs, sortable/filterable 23-column fleet comparison table, 14+ fleet charts across active/reactive/apparent power, derating, severity, thermal, efficiency, anomaly frequency, and multi-resolution trends) alongside individual asset workspaces (`/assets/[assetId]`).
- **Universal Multi-Resolution & Robust Statistical Engine (`engineering/analytics_engine.py`):** True server-side hourly, daily, weekly, and monthly UTC aggregations without silent interpolation; Mean, Median, Min, Max, Std, Q1, Q3, IQR, MAD, elapsed-time OLS trend slopes (`unit/day`), sorted `slope / avg_efficiency` normalization, and standardized 4-driver physical effect analysis (`ac_power_kw`, `reactive_power_kvar`, `ambient_temp_c`, `junction_temp_c`).
- **8-Class Persistent Change & Anomaly Detection:** Separates isolated point outliers, short bursts, repeated anomalies, persistent runs, abrupt CUSUM step shifts, EWMA drift, possible degradation runs, and stuck-sensor DQ flatlines.
- **SHAP Explainability & Constrained Counterfactual Diagnostics (`engineering/shap_engine.py`):** Model-family-compatible SHAP global importance, local waterfall/force attributions, dependence data, anomaly-to-parameter ranking, and constraint-bounded counterfactual diagnostics that explicitly separate predictive feature importance from physical causality.
- **LangGraph Stateful 10-Role / 16-State Multi-Agent Investigation (`agents/orchestrator.py`):** Coordinates Data Intelligence, Sensor Reliability, Operating Context, Model Applicability, Deterministic Engineering Models, Model Selection, Evidence Verification (6-gate CPDU), SHAP Explanation & Parameter Investigation, Health/RUL Assessment, and Report Generation with durable audit logging.
- **Strict Visual Provenance & Governance:** Every KPI, chart, table cell, and exported report carries explicit provenance (`MEASURED`, `DERIVED`, `PREDICTED`, `SIMULATED`, `PUBLISHED_REFERENCE`, `UNAVAILABLE`, `INSUFFICIENT_EVIDENCE`), RBAC authentication, SHA-256 artifact checksum verification, and `DEPRECATED` model execution blocks.

---

## 2. System Architecture

```text
Next.js 15 + React 19 + TypeScript + Tailwind + Apache ECharts + React Flow + Mermaid + Leaflet (Port 3000)
        │  (/api/v1/* rewrite proxy -> http://127.0.0.1:8000)
        ▼
FastAPI v1/v4 REST & SSE API + PBKDF2/JWT RBAC + TTLCache + Pydantic Validation (Port 8000)
        │
        ├── Application Services (backend/app/services/platform_service.py, engineering_service.py, v4_service.py)
        ├── LangGraph Orchestrator & LangChain Tools (agents/orchestrator.py)
        ├── Engineering, SHAP & Analytics Engines (engineering/*.py)
        ├── Isolated Multi-Asset Modules (asset_modules/pv_inverter.py, transformer.py, bess.py)
        └── 20-Entity SQLAlchemy Persistence & File Storage (storage/db.py, aegis_platform.db, data/, models/, reports/)
```

### Repository Structure

- `backend/` — FastAPI server (`backend/app/main.py`), v1/v4 REST & SSE routers (`backend/app/api/v1_router.py`), service layers, security, and API tests (`backend/tests/test_api_v1.py`).
- `frontend/` — Next.js 15 App Router dashboard (`frontend/src/app/`), unified navigation shell (`AppShell.tsx`), global asset/dataset store (`store.tsx`), provenance badges, and Apache ECharts visualizations (`components/charts/`).
- `engineering/` — Deterministic electrical/thermal/ageing equations, CPDU 6-gate evidence filter, capability derating, EOL registry (`eol_registry.py`), versioned parameter registry (`registry.py`), knowledge graph (`knowledge_graph.py`), analytics engine (`analytics_engine.py`), and SHAP/counterfactual engine (`shap_engine.py`).
- `agents/` — LangGraph `StateGraph` 10-role / 16-state workflow orchestrator and LangChain `@tool` bindings.
- `asset_modules/` — Asset-isolated domain handlers (`PVInverterModule`, `TransformerModule`, `BESSModule`).
- `data/` — Public acquisition scripts (`data/prepare_public_data.py`, `data/pipeline.py`), immutable raw downloads, processed canonical telemetry, manifests, and isolated external datasets (`ETTh2`, NASA PCoE `22964185`).
- `training/`, `models/`, `research/` — Offline reproducible model training, saved `.joblib`/`.card.json`/`.pt` artifacts (`59` persisted records), and ablation suites.
- `configs/` — YAML runtime, threshold, safety, parameter, and visualization configurations (`application.yaml`..`visualization.yaml`).
- `reports/`, `storage/` — PDF/CSV/Excel report generation and SQLAlchemy relational database models.
- `tests/`, `audit/` — Automated test suites and AST zero-hardcoding compliance scanner (`audit/zero_hardcoding_scan.py`).

---

## 3. Prerequisites & Installation

- **Python:** `3.12+` (verified with `scikit-learn`, `xgboost`, `lightgbm`, `catboost`, `shap`, `langgraph`, `fastapi`, `sqlalchemy`)
- **Node.js:** `20+` (verified on `v24.14.0` / `npm 11.9.0`)

```powershell
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"
python -m pip install -r requirements.txt

cd frontend
npm install
```

### Optional Environment Variables

- `AEGIS_JWT_SECRET` — Override JWT signing secret (`HS256`).
- `AEGIS_DB_URL` — Optional SQLAlchemy PostgreSQL connection string (defaults to local `aegis_platform.db` SQLite).
- `AEGIS_BACKEND_URL` — Next.js `/api/v1/*` proxy upstream (defaults to `http://127.0.0.1:8000`).

---

## 4. Dataset & Model Setup

Primary datasets included/reproduced under `data/`:

| Dataset ID | Asset Scope | Provenance | Verified Baseline Metrics |
|---|---|---|---|
| `zenodo_17775544` | `PV_INVERTER` (`INV-1`, `INV-2`, `INV-3`) | `MEASURED_PUBLIC` | `67,096` 5-min rows, `7` MD5-verified raw files, `99.097%` weather coverage (`+4.0h` UTC alignment) |
| `synthetic_pv_benchmark` | `PV_INVERTER` (`INV-01`..`INV-05`) | `SYNTHETIC_PROXY` | `2,400` benchmark intervals with synthetic thermal $T_j$/$T_h$, $P_{DC}$, and injected faults (strictly isolated) |
| `transformer_etth2` | `POWER_TRANSFORMER` (`ETTh2`) | `MEASURED_PUBLIC` | `17,420` hourly rows (top-oil temp + 6 electrical load features; zero DGA/failure labels) |
| `bess_nasa_22964185` | `BESS` (`B0005`, `B0006`, `B0007`, `B0018`) | `MEASURED_PUBLIC` | NASA PCoE Li-ion cycle degradation trajectories (validated forward RUL @ `SOH_EOL = 70%`) |

To re-run acquisition or canonical preprocessing:

```powershell
python -m data.prepare_public_data --record-id 17775544
```

---

## 5. Running the Application

### Option A — Unified Launcher Script (Recommended)

```powershell
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"
.\run_aegis.ps1
```

### Option B — Manual Start (Two Terminals)

```powershell
# Terminal 1 — FastAPI Backend (http://127.0.0.1:8000 | Swagger: /docs)
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Next.js Frontend (http://localhost:3000)
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence\frontend"
npm run build
npm run start
```

> **Windows Note:** `frontend/package.json` invokes `node ./node_modules/next/dist/bin/next` directly so `cmd.exe` does not split on the `&` character in folder names.

### Demo RBAC Operator Accounts

| Role | Username | Password | Capabilities |
|---|---|---|---|
| `Viewer` | `viewer` | `aegis-viewer` | Read-only dashboards, charts, exports |
| `Reliability Engineer` | `engineer` | `aegis-engineer` | Run investigations, live predictions, dataset uploads, reports, approvals |
| `Lead Reviewer` | `lead` | `aegis-lead` | Model lifecycle governance (`APPROVED` / `DEPRECATED`), threshold & safety settings |
| `Platform Administrator` | `admin` | `aegis-admin` | Full governance & audit permissions |

---

## 6. Navigation & Workspace Guide

| Group | Workspace Pages | Purpose |
|---|---|---|
| **Asset Management** | Executive Overview (`/`), Asset Fleet (`/fleet`), Asset Intelligence (`/assets`, `/assets/[assetId]`), Asset Comparison (`/site-overview`), Transformer (`/transformers`), BESS (`/bess`) | Fleet-wide KPIs, 23-column sortable inverter comparison table, 14+ fleet charts, multi-asset isolation, and individual asset drill-down |
| **Performance & Engineering** | Derating Analysis (`/derating`), Thermal / IGBT Intelligence (`/thermal`), Efficiency Analysis (`/efficiency`), Electrical Performance (`/performance`), Parameter Monitoring (`/parameters`) | Constrained capability derating, `NOW`-split forecasts, Backward-Euler RC + Rainflow cycles, $\Delta T_{j-a}$ scatters, $S=\sqrt{P^2+Q^2}$ / $PF$ analysis, and 8 temporal/correlation heatmaps |
| **Diagnostics & Reliability** | Anomaly Detection (`/fault-analysis`), **SHAP Explainability & Parameter Investigation (`/shap-explainability`)**, AI Investigation Centre (`/investigations`), AEGMO Evidence Engine (`/aegmo`), Engineering Alerts (`/alerts`), Reliability & Lifetime (`/reliability`), Risk-Based Inspection (`/inspection`), Data Quality (`/data-quality`), Sensor Reliability (`/sensor-reliability`) | 8-class anomaly taxonomy, SHAP feature attribution & constrained counterfactuals, live LangGraph SSE investigation runs, CPDU 6-gate evidence audits, and Bayerer-Miner / BESS PF RUL |
| **Model & Data Management** | Engineering Model Library (`/engineering-library`), ML & DL Laboratory (`/model-lab`), Model Applicability (`/model-applicability`), Engineering Parameters (`/engineering-parameters`), Model Registry (`/model-registry`), Dataset Registry (`/dataset-registry`), Agent Management (`/agents`) | Cross-model comparison, applicability rules, 19-parameter provenance registry, LangGraph topology & tool catalog |
| **Governance** | Reports & Exports (`/reports`), Governance & Audit (`/governance`), System Settings (`/settings`) | Audit log, investigation report exports (JSON/CSV/PDF/Excel), RBAC lifecycle & threshold policy management |

---

## 7. Verification & Testing

```powershell
cd "d:\INTERNSHIP L&T\PV_Sentinel_Agentic_AI_Prototype\aegis_asset_intelligence"

# 1. Automated Backend, Engineering, Analytics & API Tests
python -m pytest -v tests/test_aegis_platform.py tests/test_multi_asset_engines.py tests/test_advanced_analytics.py backend/tests/test_api_v1.py

# 2. Static Zero-Hardcoding AST Audit
python audit/zero_hardcoding_scan.py

# 3. Frontend Production Typecheck & Build
cd frontend
npm run build
```

---

## 8. Key API Endpoints

Interactive OpenAPI documentation is served at `http://127.0.0.1:8000/docs`. Core endpoints include:

- `GET /health` & `GET /api/v1/health` — System liveness, entity counts, and registered model count.
- `GET /api/v1/v4/portfolio-context`, `/api/v1/v4/asset-health-overview`, `/api/v1/v4/fleet-intelligence`, `/api/v1/v4/derating-forecast-series`, `/api/v1/v4/impacting-parameters`, `/api/v1/v4/analytics-hub` — Fleet-wide intelligence, `NOW`-split forecasts, multi-resolution stats, heatmaps, and rankings.
- `GET /api/v1/v4/shap-explainability` — Model-compatible SHAP global importance, local attributions, dependence plots, anomaly-to-parameter mapping, and constrained counterfactual scenarios.
- `POST /api/v1/models/{model_id}/predict` — SHA-256 verified batch/single-row prediction (strictly blocks `DEPRECATED` models).
- `POST /api/v1/investigations` & `GET /api/v1/investigations/{id}/stream` — LangGraph investigation execution and SSE event stream.

---

## 9. Known Limitations & Scientific Boundaries

1. **Public PV SCADA Telemetry Gap (`zenodo_17775544`):** Contains AC power and meteorological data only — it omits DC bus telemetry, heatsink NTC temperatures, IGBT junction temperatures ($T_j$), and manufacturer Coffin-Manson/Bayerer curves. On `zenodo_17775544`, direct efficiency ($\eta = P_{AC}/P_{DC}$), thermal RC, and field IGBT RUL are honestly reported as `UNAVAILABLE` / `INSUFFICIENT_EVIDENCE` (simulated benchmarks remain strictly isolated under `synthetic_pv_benchmark`).
2. **No Verified Site Coordinates:** Public datasets omit GPS coordinates; geospatial views display an explicit unverified-location guard instead of fabricating markers.
3. **Deep Learning Runtime Policy & Inference:** Saved `.card.json` PyTorch DL metrics are tracked offline; local Windows Application Control policy blocks `torch/lib/shm.dll` native loading at runtime, so live tabular inference and `shap.TreeExplainer` / `LinearExplainer` operate directly on verified tree/linear `.joblib` models.
4. **Transformer & BESS Field Calibration:** `ETTh2` omits DGA, winding temperature, moisture, and failure labels (`NOT_TESTABLE` for transformer RUL); `bess_nasa_22964185` validates cell SOH/PF RUL on 4 NASA 18650 LCO cells only.
5. **Single-Process Persistence:** Local development defaults to SQLite + LangGraph `MemorySaver`; horizontally scaled production deployments require `AEGIS_DB_URL` (PostgreSQL) and durable `PostgresSaver`/`SqliteSaver` checkpointers.
