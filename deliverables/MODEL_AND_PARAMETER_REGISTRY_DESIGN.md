# MODEL AND PARAMETER REGISTRY DESIGN

**Code & Config Sources:** [`engineering/registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/registry.py) (`v2.0.0`), [`engineering/eol_registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/eol_registry.py) (`v2.0.0`), [`configs/engineering_parameters.yaml`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/configs/engineering_parameters.yaml), [`configs/model_registry.yaml`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/configs/model_registry.yaml), [`storage/db.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/storage/db.py)

---

## 1. Versioned Parameter Registry (`19` Governed Parameters)
Exported to [`PARAMETER_AND_PROVENANCE_REGISTRY.csv`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/PARAMETER_AND_PROVENANCE_REGISTRY.csv) and `.json`.

Every registered engineering constant stores:
- `parameter_id`, `name`, `value`, `unit`, `asset_component`
- `source_citation` (with exact document edition & page number `[p. X]`)
- `provenance` (`PUBLISHED_REFERENCE`, `USER_SUPPLIED`, `MEASURED_PUBLIC`, etc.)
- `uncertainty_or_range`, `validity_conditions`, `effective_date`, `approval_status`, `version`

**Mandatory Non-Substitution Resolver (`resolve_parameter`):**
```python
val, status = resolve_parameter("PV_RTH_JC_RIBEIRO", user_config, allow_default_substitution=False)
```
If the asset configuration omits a required parameter and explicit published-scenario opt-in is `False`, `resolve_parameter` returns `MISSING_REQUIRES_EXPLICIT_PARAMETER` and disables the dependent physical equation—zero silent defaults.

---

## 2. Governed YAML Configuration Suite (`configs/*.yaml`)
Kept cleanly under `configs/` (loaded via `config.load_yaml_config(stem)`) so Python module resolution for `config.py` is never shadowed:
- `application.yaml`, `assets.yaml`, `datasets.yaml`, `signals.yaml`, `engineering_parameters.yaml`, `model_registry.yaml`, `model_applicability.yaml`, `agent_workflows.yaml`, `thresholds.yaml`, `security.yaml`, `visualization.yaml`.

---

## 3. ML & Physics Model Registry & Persistence (`20`-Table Relational DB)
- Every trained artifact (`models/artifacts/*.joblib`, `*.pt`, plus `experiments/<tag>/*.pt`) saves an immutable SHA-256 checksum verified at inference time (`verify_artifact_checksum`) and a companion `.card.json` metadata card.
- Lifecycle governance tracks `CANDIDATE -> STAGED -> APPROVED -> DEPRECATED` transitions inside SQLite `model_versions` + `audit_logs` tables, enforced via Lead Reviewer / Reliability Engineer RBAC permissions (`/api/v1/model-lifecycle`).
- Target provenance tracks (`MEASURED_PUBLIC` vs `SYNTHETIC_PROXY`) are partitioned across both database metadata and API query scopes so synthetic accuracies never mask field performance gaps.

