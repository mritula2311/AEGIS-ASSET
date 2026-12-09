# Deliverable 11 — Zero-Hardcoding Architecture & Static Audit (`Gate 10`)

**Automated Scanner:** [`audit/zero_hardcoding_scan.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/audit/zero_hardcoding_scan.py) + `test_knowledge_graph_pq_derating_health_agg_and_ai_architectures`

---

## 1. Central Governance Registries Enforced
| Domain | Authoritative Registry / Module | Storage / Versioning |
|---|---|---|
| Asset & Component Causal Graph | [`engineering/knowledge_graph.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/knowledge_graph.py) | `KNOWLEDGE_GRAPH_VERSION = "2.0.0"` |
| Component EOL & Warranty Separation | [`engineering/eol_registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/eol_registry.py) | `EOL_REGISTRY_VERSION = "2.0.0"` |
| Engineering Parameters & Provenance | [`engineering/registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/registry.py) | `PARAMETER_REGISTRY_VERSION = "2.0.0"` |
| Operational Thresholds Policy | `data/manifests/threshold_policy_v1.json` + [`configs/thresholds.yaml`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/configs/thresholds.yaml) | Editable via `/api/v1/thresholds` & governed YAML suite (`configs/*.yaml`) |
| Model Capabilities & Eligibility | [`engineering/models.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/models.py), [`asset_modules/`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/asset_modules/registry.py) | Dynamic signal + parameter contracts (`configs/model_applicability.yaml`) |
| Asset Configurations, Models, Audits | `storage/db.py` (`aegis_platform.db`, 20 core SQLAlchemy tables) | Relational SQLite (PostgreSQL portable) |

## 2. Static Hardcoding Audit Classification (`unjustified_hardcoding = 0`)
| File & Symbol | Snippet | Classification | Remediation / Rationale |
|---|---|---|---|
| `engineering/models.py` (`L65-67`) | `nominal_array_eff=0.165, temp_coeff=-0.004, noct=45.0` | `ENGINEERING_CONSTANT_WITH_JUSTIFICATION` | Standard PV crystalline-Si baseline parameters overridable by asset configuration |
| `engineering/registry.py` (`L390-600`) | `VERSIONED_PARAMETER_REGISTRY` | `DYNAMIC_METADATA_REQUIRED` | Stores published constants with explicit source/page & blocks silent opt-in via `resolve_parameter()` |
| `engineering/capability.py` (fixed in Gate 4) | Previously defaulted `tj_derate_start_c = tj_max - 15.0` | **Remediated** (`CONFIGURATION_REQUIRED`) | Fixed to require verified `tj_derate_start_c` alongside `tj_max_c` rather than assuming `15.0` |
| `frontend/src/app/engineering-library/page.tsx` | `engine_readiness \|\| status` | `DYNAMIC_METADATA_REQUIRED` | Previously hardcoded `"DEVELOPMENT_UNCONFIGURED"`; refactored to read backend readiness status |
| `frontend/src/lib/api.ts` | `NEXT_PUBLIC_API_BASE` | `CONFIGURATION_REQUIRED` | Environment-configured single API client across all Next.js routes |
| `backend/app/core/security.py` | Local demo RBAC user table | `CONFIGURATION_REQUIRED` | Scoped offline prototype roles (Viewer / Reliability Engineer / Lead Reviewer) |
| Physical constants (`8.617333e-5`, `273.15`, `15000 K`, `sqrt(3)`) | Boltzmann `k_B`, Kelvin offset, IEC Arrhenius, 3-phase factor | `LEGITIMATE_CONSTANT` | Physical laws and unit conversion constants |

**Scan Result:** `unjustified_hardcoding = 0` across all scanned Python backend & TypeScript frontend source directories.

