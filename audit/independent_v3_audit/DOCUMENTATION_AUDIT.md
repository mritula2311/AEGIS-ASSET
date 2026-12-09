# 17. Technical Documentation Audit (`DOCUMENTATION_AUDIT.md`)

**Sources Audited:** `README.md`, `TECHNICAL_AUDIT_REPORT.md`, `.card.json` model cards, `parameter_registry_*.json`, `RESEARCH_ROADMAP.md` | **Verdict:** **PARTIAL**

## 1. Mismatches Between Documentation, Model Cards, and Implementation

| Document / Location | Claimed Statement | Actual Observed Code / Output | Classification | Severity |
|---|---|---|---|---|
| `README.md` (line 10) | `ENGINEERING_LIB_VERSION = 2.0.0` | `engineering/models.py:8` still sets `ENGINEERING_LIB_VERSION = "1.0.0"`. | **FAIL** | LOW |
| `.card.json` for all 10 DL models (`train_models.py:622`) | `"horizon": 1` | `temporal_dl.py:39` predicts `arr_y[end_idx]`, which is contemporaneous **horizon = 0** estimation! | **FAIL** | MEDIUM |
| `TECHNICAL_AUDIT_REPORT.md` (Checklist #16, #18, #19, #21, #22) | Marked **PASS** for Track C `B0–B8`, SQLite entity integrity, RBAC lifecycle, and Scalability `100k` | Independent audit uncovered: (a) `B7`/`B8` leak oracle `true_sf` (`FAIL`), (b) `sqlite PRAGMA foreign_keys = OFF` & `Viewer` can deprecate models (`FAIL`), (c) un-warmed `10k` `1484 ms` outlier + 4-model subset in concurrent load test (`PARTIAL`), and (d) Fault Classifier `0%` test fault recall behind `95%` accuracy (`CRITICAL FAIL` unmentioned!). | **FAIL** | **HIGH** |
| `TECHNICAL_AUDIT_REPORT.md` (Deliverable #14 & Checklist #8/#10) | Claims `Fault Classification` evaluated cleanly on Track B | Synthetic 80/20 split put `DC_ARC_SIGNATURE` exclusively in test and other faults only in train — zero test fault recall! | **FAIL** | **HIGH** |
| `README.md` & UI run command (`python -m streamlit run app.py`) | Properly documents Windows App Control workaround and `Zenodo 17775544` / `24791229` provenance limits | Matches `audit_part1` & `requirements.txt`. Note: `requirements.txt` does not pin `psutil` or upper version bounds. | **PASS** | LOW |
| Model Cards & Provenance Tags (`models/artifacts/*/*.card.json`) | Every model has a JSON card with features, seed, metrics, library versions, provenance, and limitations | Verified across all `59` models (except `horizon: 1` error on DL cards & missing per-regime uncertainty breakdown). | **PARTIAL** | MEDIUM |

## 2. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| DOC-01 | Accurate version, horizon & architecture claims across README/cards | **FAIL** | `ENGINEERING_LIB_VERSION` (`1.0.0` vs `2.0.0`) & DL card `"horizon": 1` (`h=0`). | MEDIUM | Synchronize `ENGINEERING_LIB_VERSION` and correct DL `horizon` metadata. |
| DOC-02 | Prior audit report accuracy vs independent behavior | **FAIL** | `TECHNICAL_AUDIT_REPORT.md` omitted `B7`/`B8` oracle leakage, fault classifier zero-recall split, `Viewer` deprecation bypass, and `joblib.load` crash on corrupt artifact. | **HIGH** | Treat `audit/independent_v3_audit/EXECUTIVE_AUDIT_SUMMARY.md` as authoritative baseline until P0/P1 remediations are merged. |
| DOC-03 | Explicit separation of Public Measured vs Synthetic Proxy claims | **PASS** | `README.md`, `TECHNICAL_AUDIT_REPORT.md`, UI banners, and DB tags consistently maintain provenance boundaries. | LOW | None. |

