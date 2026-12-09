# AEGIS Asset Intelligence v3.1 — REST & SSE API Reference

All endpoints live under `http://127.0.0.1:8000` (interactive Swagger at `/docs`). Local disk paths are sanitized to basenames in API responses.

| Group | Method | Endpoint | Auth Required | Purpose |
|---|---|---|---|---|
| **Health** | `GET` | `/health` | Public | Liveness, model count, `streamlit_removed` verification |
| **Auth** | `POST` | `/api/v1/auth/login` | Public | Issue JWT Bearer token for operator RBAC role |
| **Auth** | `GET` | `/api/v1/auth/me` | Optional | Return active identity & role |
| **Overview** | `GET` | `/api/v1/overview` | Viewer | Executive KPIs, distributions, recent activity & audits |
| **Assets** | `GET` | `/api/v1/assets` | Viewer | Paginated asset fleet, coordinates guard, module summaries |
| **Assets** | `GET` | `/api/v1/assets/{asset_id}` | Viewer | Full asset detail, signals, applicability & history |
| **Assets** | `GET` | `/api/v1/assets/{asset_id}/signals` | Viewer | Dataset signal inventory for asset |
| **Assets** | `GET` | `/api/v1/assets/{asset_id}/models` | Viewer | Applicability matrix & execution history |
| **Datasets** | `GET` | `/api/v1/datasets` | Viewer | Dataset inventory & isolated optional Zenodo catalog |
| **Datasets** | `GET` | `/api/v1/datasets/{dataset_id}` | Viewer | Metadata, dynamic 11-column parameter registry & alignment |
| **Datasets** | `GET` | `/api/v1/datasets/{dataset_id}/quality` | Viewer | Missingness heatmap, CUSUM/EWMA trace & quality events |
| **Datasets** | `POST` | `/api/v1/datasets/upload` | Engineer+ | Multipart `.csv`/`.xlsx` upload & canonical normalization |
| **Models** | `GET` | `/api/v1/models` | Viewer | Filterable 59-model catalog & metrics |
| **Models** | `GET` | `/api/v1/models/{model_id}` | Viewer | Model card detail, versions, DL MSE learning curves |
| **Models** | `GET` | `/api/v1/models/{model_id}/metrics` | Viewer | JSON metrics & validation protocol |
| **Models** | `POST` | `/api/v1/models/{model_id}/predict` | Engineer+ | SHA-256 verified live inference (blocks `DEPRECATED`) |
| **Investigations** | `POST` | `/api/v1/investigations` | Engineer+ | Run stateful LangGraph + AEGMO investigation |
| **Investigations** | `GET` | `/api/v1/investigations/stream` | Engineer+ | Live Server-Sent Events (SSE) step stream |
| **Investigations** | `GET` | `/api/v1/investigations` | Viewer | Investigation list filtered by dataset/status |
| **Investigations** | `GET` | `/api/v1/investigations/{id}` | Viewer | Full events, tools, executions, evidence, health & Mermaid |
| **Investigations** | `POST` | `/api/v1/investigations/{id}/approve` | Engineer+ | Persist human approval/deferral/rejection |
| **Analytics** | `GET` | `/api/v1/analytics/performance` | Viewer | Downsampled power/weather series, kWh aggs & correlations |
| **Analytics** | `GET` | `/api/v1/analytics/thermal` | Viewer | Thermal applicability, Rainflow & Track B models |
| **Analytics** | `GET` | `/api/v1/analytics/model-comparison` | Viewer | Cross-model metrics, selection reports & DL curves |
| **Analytics** | `GET` | `/api/v1/analytics/reliability` | Viewer | Health assessments, Monte-Carlo CI & fatigue gate |
| **Analytics** | `GET` | `/api/v1/analytics/inspection` | Viewer | Transparent Probability × Consequence queue |
| **AEGMO** | `GET` | `/api/v1/aegmo` | Viewer | Capability registry, applicability matrix, VOI & B0–B8 |
| **Engineering** | `GET` | `/api/v1/engineering/library` | Viewer | Searchable PV / Transformer / BESS model library |
| **Agents** | `GET` | `/api/v1/agents/management` | Viewer | LangGraph Mermaid, `@tool` inventory & tool executions |
| **Reports** | `POST` | `/api/v1/reports/generate` | Engineer+ | Generate PDF / XLSX / CSV / JSON report & register in DB |
| **Reports** | `GET` | `/api/v1/reports/{id}/download` | Viewer | Secure stream from `reports/exports/` |
| **Governance** | `GET` | `/api/v1/audit`, `/approvals`, `/model-lifecycle` | Viewer | Immutable audit logs, approvals & version history |
| **Governance** | `POST` | `/api/v1/model-lifecycle` | Engineer+ / Lead+ | Transition `REGISTERED` / `EXPERIMENTAL` / `APPROVED` / `DEPRECATED` |

