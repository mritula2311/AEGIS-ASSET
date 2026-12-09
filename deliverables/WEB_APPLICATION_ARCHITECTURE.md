# WEB APPLICATION ARCHITECTURE — STREAMLIT-FREE ENTERPRISE STACK

**Full-Stack Verification:** `28` Next.js 15 App Router routes (`app/` pages + REST proxy/endpoints) | FastAPI `v3.1+` REST & SSE API (`backend/app/main.py`, `backend/app/api/v1_router.py`) | Zero `streamlit` dependency in `requirements.txt` or runtime!
**Palette Standard:** Industrial Navy (`#0B1726`), Cobalt (`#0047AB`), Ice Blue (`#82C8E5`), Slate Steel (`#6D8196`), Warm Fault Accent (`#C2593F`) — zero neon accents.

---

## 1. End-to-End Architecture

```mermaid
flowchart LR
  UI["Next.js 15 / React 19 / TypeScript\nTailwind CSS + TanStack Table + Apache ECharts + Mermaid"] -->|"HTTP / JSON / SSE\nvia frontend/src/lib/api.ts"| API["FastAPI Backend (/api/v1/*)\nPydantic v2 + RBAC + SlowAPI Cache"]
  API --> SVC["Application Services\n(platform_service & engineering_service)"]
  SVC --> ENG["Deterministic Multi-Asset Engines\n(inverter.py, transformer.py, bess.py, capability.py, cpdu.py)"]
  SVC --> LG["LangGraph 10-Role / 16-State Supervisor\n(agents/orchestrator.py + @tool)"]
  SVC --> ML["Artifact Store & Experiments\n(models/artifacts + PyTorch + Sklearn + XGBoost)"]
  LG --> DB["SQLite (PostgreSQL Portable)\naegis_platform.db (20 Tables) + langgraph_checkpoints.sqlite"]
```

---

## 2. Frontend Page Inventory (`24` Application Pages in `AppShell.tsx`)

| Group | Route | Functional Scope | Primary Backend API |
|---|---|---|---|
| **Engineering Monitoring** | `/`, `/fleet`, `/assets`, `/derating`, `/thermal`, `/efficiency`, `/parameters` | PV inverter KPIs, derating, thermal RC, electrical efficiency, dynamic parameter table | `/api/v1/dashboard/executive-summary`, `/api/v1/assets/*`, `/api/v1/engineering/*` |
| **Multi-Asset Dedicated** | `/transformers`, `/bess` | `ETTh2` top-oil + IEC 60076-7 scenario + oil-only RUL gate; `NASA 22964185` LOBO SOH, EIS, RUL & BMS charge/discharge limits | `/api/v1/multi-asset/transformer-intelligence`, `/api/v1/multi-asset/bess-intelligence` |
| **Diagnostics & AI** | `/performance`, `/behaviour`, `/investigations`, `/aegmo`, `/alerts`, `/reliability`, `/inspection` | Unsupervised KMeans regime discovery, live SSE agent traces, 6-gate CPDU matrix, RUL & risk queue | `/api/v1/multi-asset/behaviour-discovery`, `/api/v1/investigations`, `/api/v1/aegmo` |
| **Platform & Governance** | `/engineering-library`, `/model-lab`, `/model-registry`, `/dataset-registry`, `/agents`, `/reports`, `/governance`, `/settings` | Multi-asset causal graph, 10-architecture DL/AI Transformer leaderboards, dataset ingestion, Mermaid workflow, PDF/JSON exports, audit log | `/api/v1/multi-asset/*`, `/api/v1/agents/management`, `/api/v1/reports/*`, `/api/v1/audit` |

---

## 3. PostgreSQL Portability & Security Boundaries
- **Database Abstraction:** All SQLAlchemy ORM models (`storage/db.py`) avoid vendor-locked SQLite SQL so switching `DATABASE_URL` to PostgreSQL requires zero frontend or engineering-engine rewrites.
- **Safety Boundaries:** RBAC distinguishes `Viewer`, `Reliability Engineer`, and `Lead Reviewer`; OT control endpoints are strictly absent (`allow_plc_scada_write = False`).

