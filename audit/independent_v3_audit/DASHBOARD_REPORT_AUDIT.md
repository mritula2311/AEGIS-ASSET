# 13. Dashboard & Report Generation Audit (`DASHBOARD_REPORT_AUDIT.md`)

**Sources Audited:** `app.py`, `ui/services.py`, `ui/pages_ops.py`, `ui/pages_intel.py`, `reports/generator.py` | **Verdict:** **PASS (with Query Limit & Filter Edge Cases)**

## 1. Fourteen-Page Streamlit Dashboard Verification
Tested automatically across all 14 pages + 3 asset-module modes (`PV_INVERTER`, `POWER_TRANSFORMER`, `BESS`) via `streamlit.testing.v1.AppTest` (`test_streamlit_all_14_pages_and_multi_asset_modes` in `AUDIT_TEST_RESULTS.txt`: **PASSED** with zero exceptions) and source inspection:

1. **Executive Overview (`pages_ops.py:40`):** Real SQLite asset/investigation/quality counts, computed energy `kWh`, AEGMO eligibility ratio, generation & hybrid scatter charts, CPDU gate table, clickable drill-down buttons.
2. **Asset Fleet (`pages_ops.py:133`):** Fleet KPIs derived from loaded dataset joined with latest `HealthAssessment`. *Minor edge bug:* `ha_rows` (`line 135`) is NOT filtered by `dataset_id`, so custom uploads reusing `INV-1`/`INV-01` could display prior dataset assessments.
3. **Asset Detail (`pages_ops.py:180`):** Asset-specific metrics, live `Run Multi-Agent Investigation` trigger, power & environmental charts, `Signal` provenance table, `render_model_traceability_panel`.
4. **PV Performance (`pages_ops.py:264`):** Actual vs Hybrid expected AC generation, irradiance curve, area-normalized specific yield (`kW/m²`), blocks efficiency curve honestly on Zenodo raw data.
5. **Thermal Intelligence Lab (`pages_ops.py:309`):** Cleanly blocks on `Zenodo 17775544` (`MODEL_NOT_APPLICABLE`), labels `SYNTHETIC_PROXY` prominently on Track B benchmark.
6. **Data & Sensor Quality (`pages_ops.py:356`):** Missingness bar + Asset × Signal heatmap, CPDU `Q_t` timeline, interactive channel rolling-median spike reconstruction, quality events table.
7. **Model Laboratory (`pages_ops.py:421`):** Shows AEGMO pre-execution gate, full model leaderboard (`26` Zenodo or `33` Synthetic — *note `limit=50` in `fetch_table` will silently truncate if >50 models exist in one dataset!*), selection rationale, LOIO bars, DL MSE validation loss curves, Train/Inf latency scatter, JSON card inspector, separate Public vs Synthetic B0–B8 ablation tabs.
8. **AI Investigation Centre (`pages_intel.py:48`):** Launches live LangGraph `InvestigationOrchestrator`, step timeline, step I/O inspector, Agent 5 checks, Agent 4 model executions, persisted `ToolExecution` table, Mermaid topology, VOI table.
9. **Reliability Assessment (`pages_intel.py:182`):** Persisted `HealthAssessment` findings/limitations/recommendations by provenance tag, Rainflow thermal cycle distribution + `BLOCKED_MISSING_FATIGUE_CURVE` warning, Monte-Carlo uncertainty & sensitivity bar, isolated synthetic Transformer/BESS sandboxes (hidden unless in Synthetic mode).
10. **Risk-Based Inspection (`pages_intel.py:297`):** Advisory Probability × Consequence scatter & queue, `Viewer` RBAC read-only guard, human approval logging.
11. **Reports (`pages_intel.py:349`):** 5 report types downloadable as PDF, Excel `.xlsx`, CSV backed by `build_investigation_report_payload`. *Observation:* Clicking download in UI does NOT auto-call `db.register_report()` (`reports` table in baseline DB remains `0` rows unless programmatic callers register!).
12. **Model & Data Registry (`pages_intel.py:400`):** 20 SQLite table counts (`limit=100` on `ModelRecord`), lifecycle promotion selector, Asset Module summary, alignment & independent validation manifests, 11-column Dynamic Parameter Registry, optional Zenodo acquisition.
13. **Audit Trail (`pages_intel.py:468`):** Read-only `AuditLog` and `ApprovalRecord` tables.
14. **Settings (`pages_intel.py:487`):** Operator name/role selector, CPDU/step budget, locked read-only safety checkboxes (`Allow PLC/SCADA Write-Back = False`).

## 2. Report Generation Audit (`reports/generator.py`)
- **5 Report Types Verified:** All 5 (`Engineering Investigation Report`, `Asset Condition Report`, `Data Quality Report`, `Model Validation Report`, `Reliability Assessment Report`) tested via ReportLab `%PDF-`, OpenPyXL `PK` `.xlsx` (7 worksheets), and UTF-8 `.csv` outputs from actual persisted SQLite records (`test_langgraph_supervisor_retry_lifecycle_and_reports`), plus `neg_12_invalid_report_id` raises `ValueError` cleanly.

## 3. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| UI-01 | All 14 pages load, navigate & render real DB/telemetry data | **PASS** | `AppTest` 14-page sweep + 3 asset-module switch checks (`AUDIT_TEST_RESULTS.txt`). | LOW | None. |
| UI-02 | Provenance labeling & separation of unconfigured modules | **PASS** | `app.py:108-125` + `pages_ops.py:312` + `pages_intel.py:266`. | LOW | Filter `Asset Fleet` `HealthAssessment` by active `dataset_id`. |
| UI-03 | `fetch_table(..., limit=50)` query cap in `Model Lab` | **PARTIAL** | `ui/pages_ops.py:424` & `ui/services.py:99` cap `limit=50` (works at `26`/`33` models today, truncates silently above 50 per dataset). | LOW | Increase `limit` or paginate cleanly. |
| UI-04 | All 5 Report Types (PDF, XLSX, CSV) backed by DB records | **PASS** | Verified `%PDF-`, `PK` 7-sheet `.xlsx`, and `.csv` in `generator.py` + `neg_12`. | LOW | Call `db.register_report()` automatically when exporting reports from the UI. |

