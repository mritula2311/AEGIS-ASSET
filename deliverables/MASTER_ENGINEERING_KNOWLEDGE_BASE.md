# MASTER ENGINEERING KNOWLEDGE BASE — AEGIS ASSET INTELLIGENCE

**Version:** `2.0.0` | **Engineering Status Classifications:** `ESTABLISHED_ENGINEERING_RELATIONSHIP` | `PUBLISHED_MODEL` | `CANDIDATE_MODEL` | `CALIBRATED_MODEL` | `EXPERIMENTALLY_VALIDATED` | `VALIDATED_WITH_LIMITATIONS` | `NOT_VALIDATED` | `INSUFFICIENT_DATA` | `NOT_APPLICABLE`

---

## 1. Central Engineering Objective & Architectural Invariant

AEGIS Asset Intelligence is a research-grade, evidence-driven, decision-support engineering platform for **AI-driven asset health assessment, component-level ageing estimation, remaining useful life (RUL) prognostics, constrained capability derating, and uncertainty-aware agentic investigation** across three independent industrial asset classes:
1. **Photovoltaic (PV) Inverters** (`engineering/inverter.py`, `engineering/models.py`, `asset_modules/pv_inverter.py`)
2. **Power Transformers** (`engineering/transformer.py`, `asset_modules/transformer.py`)
3. **Battery Energy Storage Systems (BESS)** (`engineering/bess.py`, `asset_modules/bess.py`)

### Non-Negotiable Physical & Scientific Boundaries
1. **Physics Before Algorithms:** Every analytical pipeline begins from component hierarchy, energy/thermal balance, physical stress, irreversible degradation mechanism, observable health indicator, EOL boundary, and RUL horizon. Statistical correlation alone never creates a causal edge.
2. **Task Isolation (7 Distinct Engineering Problems):** Anomaly detection, fault diagnosis, instantaneous operating capability/derating, irreversible degradation estimation, ageing rate quantification, failure probability (`Weibull B_x`), and EOL-conditioned RUL prediction are strictly separated in code (`engineering/`) and reports.
3. **Asset & Chemistry Isolation:** PV inverter equations never run on transformers or BESS; IEEE/IEC cooling classes never mix silently; BESS chemistries (`NASA_LCO_18650`, `NMC`, `LFP`) and PCS converter reliability are strictly segregated (`BLOCKED_CHEMISTRY_MISMATCH`, `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`).
4. **Provenance Strictness:** Every variable and metric carries one explicit label from `{MEASURED_PUBLIC, DERIVED_FROM_MEASURED, PUBLISHED_REFERENCE, SYNTHETIC_PROXY, USER_SUPPLIED, UNKNOWN}`. Synthetic benchmarks never contaminate measured public validation metrics.
5. **Public-Data-Only Scope:** Zero proprietary L&T SCADA files, equipment serials, or internal thresholds exist anywhere in the codebase (`audit/zero_hardcoding_scan.py`).
6. **Decision-Support Only:** AEGIS executes no SCADA/PLC actuation, no active/reactive setpoint overrides, and no autonomous maintenance work orders.

---

## 2. Common Multi-Asset Causal Chain

Implemented machine-readably in [`engineering/knowledge_graph.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/knowledge_graph.py) (`KNOWLEDGE_GRAPH_VERSION = "2.0.0"`) and exported to [`deliverables/engineering_knowledge_graph.json`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/engineering_knowledge_graph.json):

$$\text{Asset} \longrightarrow \text{Subsystem} \longrightarrow \text{Component (11 total)} \longrightarrow \text{Operating Variables} \longrightarrow \text{Physical Stress} \longrightarrow \text{Degradation Mechanism} \longrightarrow \text{Health Indicator} \longrightarrow \text{EOL Criterion} \longrightarrow \text{RUL}$$

| Asset Class | Primary Benchmark Dataset (`MEASURED_PUBLIC`) | Audited Component Subsystems (`11`) | Measured Field Coverage | Primary Honest Evidence Abstention (`NOT_ESTIMABLE` / `NOT_TESTABLE`) |
|---|---|---|---|---|
| **PV Inverter** | `Zenodo 17775544` (`67,096` 5-min rows, `INV-1..INV-3`, `99.097%` weather match) + `synthetic_pv_benchmark` (`12,000` rows, `SYNTHETIC_PROXY`) | IGBT Power Module, DC-Link Capacitor, Cooling System / Fan, Gate Drive & AC Stage | `ac_power_kw` + weather (`POA`, `GHI`, `T_a`, `RH`, `wind`, `cloud`) | Field IGBT $T_j$, Miner $D(t)$, capacitor $C/C_0$, and RUL blocked in public SCADA (`dc_power_kw`, `heatsink_temp_c`, `V_ce(sat)`, Bayerer constants absent) |
| **Power Transformer** | `ETTh2` (`17,420` hourly rows, `top_oil_temp_c` + 6 load vars) | Solid Cellulose Insulation, Mineral/Ester Dielectric Oil, Windings & Condenser Bushings | `top_oil_temp_c`, `HUFL..LULL` loads | Cellulose insulation RUL & DGA (`NOT_TESTABLE`: lacks `ambient_temp_c`, rated `MVA`/load factor, DP, furan, moisture, DGA gases, and physical EOL failures) |
| **BESS** | `NASA PCoE Zenodo 22964185` (`636` cycles across `B0005, B0006, B0007, B0018`) | Cell (`LCO/NMC/LFP`), Module/Pack, System, Bidirectional PCS Converter | `Capacity_Ah`, `SOH_%`, `Re`, `Rct`, `V`, `I`, `T_cell`, duration | PCS semiconductor/capacitor RUL strictly isolated and abstained (`EOL-BESS-PCS-001`) |

---

## 3. Master Literature Evidence Matrix (15 Audited Sources)

All constants and equations in [`engineering/registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/registry.py) and [`engineering/eol_registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/eol_registry.py) are traced to the 15 project literature PDFs (full page citations in [`ENGINEERING_EQUATION_CATALOG.md`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/ENGINEERING_EQUATION_CATALOG.md)):
- **PV Inverter Reliability & Thermal:** Sangwongwanich et al. (*IEEE OJPEL* 2020), Alavi et al. (*Heliyon* 2024), Ribeiro et al. (*Eletrônica de Potência* 2024), Fan et al. (*IJEPES* 2026), Li et al. (*IEEE TPEL* 2024), Nguyen et al. (*J. Eng.* 2026), Lara-Vargas et al. (*IJACSA* 2025), Kshatri et al. (*PLOS One* 2026).
- **Power Transformer Thermal & Ageing:** Ramirez et al. (*EAAI* 2025), Achour et al. (*AMSES* 2026), Liu et al. (*Energy Informatics* 2026).
- **BESS Electrochemical State, Degradation & RUL:** Ledro et al. (*Meas.: Energy* 2026), Wang et al. (*Computation* 2026), Khoufi et al. (*Sci. Rep.* 2026 — documented leakage counter-example), Terkes et al. (*Sci. Rep.* 2026).

---

## 4. Cross-Asset Engineering Governance Rules

- **No Silent Parameter Default Substitution:** `resolve_parameter(..., allow_default_substitution=False)` blocks execution unless verified asset configuration or explicit scenario opt-in is supplied.
- **Commercial Warranty $\ne$ Physical EOL:** Warranty terms (5–10 yr PV inverter, 1–5 yr transformer workmanship, 70–80% BESS throughput contract) are stored separately from physical EOL criteria in `WARRANTY_VS_EOL_POLICY`.
- **Series Criticality Aggregation:** `aggregate_component_health()` applies weakest-link / series-reliability weighting ($\min_c HI_c$ for critical series components) rather than masking a failing component inside a fleet mean.

