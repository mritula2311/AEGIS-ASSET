# AEGIS ASSET INTELLIGENCE v4 — UI/UX REDESIGN ARCHITECTURE, API INTEGRATION & FEATURE CHANGELOG

**Branch:** `ui-redesign-v4` | **Verification Date:** `2026-12-09`
**Pre-Implementation Inventory:** [`deliverables/UI_MIGRATION_INVENTORY.md`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/UI_MIGRATION_INVENTORY.md)

---

## 1. Unified UI/UX Architecture & Provenance Enforcement

- **Frontend Stack:** Next.js `15.3.2` (App Router, `34` statically built/dynamic routes), React `19`, TypeScript `5.8`, Tailwind CSS, TanStack Query & Table, Apache ECharts, React Flow, Mermaid, Leaflet.
- **Persistent Collapsible 6-Group Sidebar ([`AppShell.tsx`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/frontend/src/components/layout/AppShell.tsx)):**
  1. **Portfolio:** Executive Overview (`/`), Asset Fleet (`/fleet`), Site Overview (`/site-overview`).
  2. **Asset Intelligence:** Asset Health (`/assets`, `/assets/[assetId]`), Derating & Performance (`/derating`), Thermal Intelligence (`/thermal`), Ageing & Remaining Useful Life (`/reliability`), Transformer Intelligence (`/transformers`), BESS Intelligence (`/bess`).
  3. **Diagnostics:** Parameter Monitoring (`/parameters`), Sensor Reliability (`/sensor-reliability`), Fault & Anomaly Analysis (`/fault-analysis`), Data Quality (`/data-quality`).
  4. **AI Investigation:** Investigation Centre (`/investigations`), Agent Workflow (`/agents`), Evidence Verification (`/aegmo`), Investigation History (`/investigation-history`).
  5. **Engineering:** Engineering Model Library (`/engineering-library`), Model Comparison (`/model-lab`), Model Applicability (`/model-applicability`), Engineering Parameters (`/engineering-parameters`).
  6. **Governance:** Dataset Registry (`/dataset-registry`), Model Registry (`/model-registry`), Reports & Exports (`/reports`), Audit Trail (`/governance`), User & System Settings (`/settings`).
- **5-Tier Strict Provenance System ([`provenance.ts`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/frontend/src/lib/provenance.ts)):**
  - `MEASURED` (Cobalt `#0047AB`, solid lines) | `DERIVED` (Teal `#0F766E`, solid lines) | `PREDICTED` (Indigo `#4F46E5`, dashed lines + 90% CI bounds) | `SIMULATED` (Amber `#B45309`, dotted lines — isolated strictly to synthetic tracks) | `UNKNOWN` (Slate `#6D8196` — withheld/unavailable values, never masked).

---

## 2. New v4 Backend Integration Endpoints ([`v4_service.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/backend/app/services/v4_service.py), [`v1_router.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/backend/app/api/v1_router.py))

| Endpoint | Purpose | Enforcement Highlights |
|---|---|---|
| `GET /api/v1/v4/portfolio-context` | Dynamic datasets, asset categories, assets (`INV-*`, `TRF-ETTh2-01`, `B0005..B0018`), sites & taxonomy | Flags unverified sites as `LOCATION_UNAVAILABLE_NOT_FABRICATED`. |
| `GET /api/v1/v4/asset-health-overview` | Unified 8-KPI overview across PV Inverter, Power Transformer, and BESS | Each card carries value, unit, provenance, timestamp, source/model ID, tooltip, and explicit `UNAVAILABLE`/`WITHHELD` states. |
| `GET /api/v1/v4/derating-forecast-series` | Chronological `NOW`-split AC & derating curves | Separates history (`<= NOW`, `MEASURED` + `DERIVED`) from forward predictions (`> NOW`, `PREDICTED` + 90% conformal bounds). |
| `GET /api/v1/v4/impacting-parameters` | Real parameter contributions & `"Why this prediction?"` breakdown | Separates `PHYSICAL_EQUATION` from `STATISTICAL_ASSOCIATION`; never invents feature importance percentages. |

---

## 3. Feature Lifecycle Matrix (Preserved · Modified · Removed · Added)

- **Preserved:** 20-table SQLAlchemy DB (`storage/db.py`), LangGraph 10-role/16-state orchestrator (`agents/orchestrator.py`), all deterministic PV/Transformer/BESS physics (`engineering/`), CPDU 6-gate filter (`cpdu.py`), 59 model cards & DL `.pt` artifacts, `configs/*.yaml` registries, RBAC auth, and PDF/Excel/CSV report generation.
- **Modified:**
  - `AppShell.tsx` & `store.tsx`: Upgraded to collapsible 6-group sidebar, Category (`ALL`/`PV_INVERTER`/`POWER_TRANSFORMER`/`BESS`), Site, and Provenance global selectors, plus always-accessible Impacting Parameters toggle.
  - `page.tsx` (`/`), `derating/page.tsx`, `thermal/page.tsx`, `efficiency/page.tsx`, `parameters/page.tsx`, `agents/page.tsx`, `reports/generator.py`: Added 8 standardized `ProvenanceKpiCard`s, vertical `NOW` markers on forecast plots, persisted 11-stage agent workflow trace with `Insufficient Evidence Feedback Loop`, and `asset_configuration` + `parameter_impact_summary` in reports.
  - `engineering/derating.py` & `backend/app/services/engineering_service.py`: Restricted `simulated_preview` & fallback signals strictly to `synthetic_pv_benchmark`, withholding absent DC/thermal telemetry cleanly on `MEASURED` datasets.
- **Removed / Blocked:** Silent `simulated_preview` & `(SIM)` fallback column injection onto `MEASURED` datasets (`zenodo_17775544` Efficiency, Thermal, and Parameter Monitoring views); unexecuted workflow animations.
- **Newly Added Routes & Components:** `/site-overview`, `/sensor-reliability`, `/fault-analysis`, `/investigation-history`, `/model-applicability`, `/engineering-parameters`, `ImpactingParametersDrawer`, `ProvenanceBadge`, `ProvenanceKpiCard`, and `frontend/src/app/icon.svg`.

---

## 4. Browser E2E Verification & Screenshot Inventory (`deliverables/screenshots/`)
Executed via [`tests/e2e_v4_verify.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/tests/e2e_v4_verify.py) against live headless Chrome (`http://localhost:3005`, backend `:8005`): **`19` screenshots captured, `0` page errors, `0` console errors** ([`deliverables/E2E_VERIFICATION_REPORT.json`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/E2E_VERIFICATION_REPORT.json)):
1. `01_executive_overview_pv.png` (PV 8 KPIs + withheld Thermal/Efficiency + `NOW` forecast)
2. `02_impacting_parameters_drawer.png` (`Why This Prediction?` + separated Physical/Statistical/Missing inputs)
3. `03_overview_transformer.png` (`TRF-ETTh2-01` `NOT VALIDATED` / `INSUFFICIENT EVIDENCE` RUL)
4. `04_overview_bess.png` (`NASA B0005` SOH & isolated BMS/PCS status)
5. `05_derating_now_split.png` (Vertical `NOW` boundary + conformal intervals + prediction contract)
6. `06_thermal_withheld.png` (Explicit IGBT $T_j$ prediction withholding)
7. `07_transformer_intelligence.png` (`ETTh2` & IEC 60076-7 workspace)
8. `08_bess_intelligence.png` (`NASA` cycles, EIS impedance & LOBO validation)
9. `09_agent_workflow.png` (11-stage persisted execution graph & `Insufficient Evidence Feedback Loop`)
10. `10_site_overview.png` (`LOCATION_UNAVAILABLE_NOT_FABRICATED` geospatial guard)
11. `11_sensor_reliability.png` (`Sensor Reliability Diagnostics`)
12. `12_fault_anomaly_analysis.png` (`Fault, Anomaly & Operating-Regime Analysis`)
13. `13_investigation_history.png` (`Investigation History Explorer`)
14. `14_model_comparison.png` (`ML & DL Model Comparison`)
15. `15_model_applicability.png` (`3-Asset Model Applicability Matrix`)
16. `16_engineering_parameters.png` (`19-Parameter Versioned Registry`)
17. `17_ageing_and_rul.png` (`Ageing & Remaining Useful Life`)
18. `18_reports_and_exports.png` (`Reports & Traceable Exports`)
19. `19_executive_overview_light_theme.png` (High-contrast Light Industrial Theme)

