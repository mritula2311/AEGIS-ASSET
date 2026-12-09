# AEGIS Asset Intelligence v3.1 — Enterprise Architecture & Stack

**Architecture Pattern:** Clean Modular Monolith with Decoupled SPA/SSR Frontend  
`Next.js 15 Web UI (localhost:3000) → FastAPI v1 REST + SSE (localhost:8000) → Application Services → LangGraph / Engineering / ML Artifacts / SQLAlchemy ORM (20 SQLite Entities)`

## Core Layers

1. **Frontend (`frontend/`):**
   - Next.js 15 App Router, React 19, TypeScript, Tailwind CSS (Industrial Dark/Light Theme), TanStack Query v5, TanStack Table v8, React Hook Form + Zod.
   - **Visualizations:** Apache ECharts v5 (engineering/ML plots + PNG export), React Flow (`@xyflow/react`) for agent/pipeline/AEGMO capability graphs, Mermaid for LangGraph compiled topology, Leaflet for strictly verified geolocation markers (`coordinates_available` guard).
   - **18 Sidebar Pages:** Executive Overview, Asset Fleet, Asset Intelligence (`+ /assets/[assetId]`), Performance Analytics, Thermal Intelligence, Data & Sensor Quality, ML & DL Laboratory, AI Investigation Centre, AEGMO Evidence Engine, Reliability & Lifetime, Risk-Based Inspection, Engineering Model Library, Reports & Exports, Model Registry, Dataset Registry, Agent Management, Governance & Audit, System Settings.

2. **Backend API (`backend/app/`):**
   - `main.py`: FastAPI v3.1, CORS (`localhost:3000`), `slowapi` rate limiting (`240/min`), security headers (`X-Content-Type-Options`, `X-Frame-Options`, `X-AEGIS-Decision-Support`), unhandled exception safety.
   - `core/security.py`: PBKDF2-SHA256 credential verification & `PyJWT` (`HS256`) role-based authorization (`Viewer < Reliability Engineer < Lead Reviewer < Platform Administrator`).
   - `core/cache.py`: Thread-safe `TTLCache` replacing Streamlit `@st.cache_data`.
   - `services/platform_service.py`: Connects existing `data/`, `engineering/`, `models/`, `agents/`, `asset_modules/`, `storage/`, and `reports/` cleanly without duplicating model or database code; enforces pre-load SHA-256 checksums and blocks `DEPRECATED` artifacts.

3. **Domain Engines & Persistence (Preserved & Hardened):**
   - `agents/orchestrator.py`: LangGraph `StateGraph` + `MemorySaver` + `@tool` execution + thread-safe `_runtime_contexts` + uncertainty bounds inside Agent 5 + corrupt-artifact & checksum guards.
   - `storage/db.py`: All 20 SQLite tables with `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, 4-state lifecycle (`REGISTERED`/`EXPERIMENTAL`/`APPROVED`/`DEPRECATED`), and DB-layer RBAC enforcement.
   - `models/artifacts/`: All 59 pre-trained `.joblib` & PyTorch `.pt` artifacts preserved cleanly.

