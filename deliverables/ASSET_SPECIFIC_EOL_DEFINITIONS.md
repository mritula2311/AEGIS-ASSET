# ASSET-SPECIFIC END-OF-LIFE (EOL) AND WARRANTY DEFINITIONS

**Registry Module:** [`engineering/eol_registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/eol_registry.py) (`EOL_REGISTRY_VERSION = "2.0.0"`)
**Full Tabular Audit:** [`deliverables/ASSET_EOL_AND_WARRANTY_REGISTER.md`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/ASSET_EOL_AND_WARRANTY_REGISTER.md)
**Rule:** If no defensible, parameter-supported EOL threshold applies to the component and dataset, AEGIS enforces `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`.

---

## 1. Engineering EOL vs. Commercial Warranty Policy (`WARRANTY_VS_EOL_POLICY`)

| Asset Category | Typical Commercial Warranty (Contractual Only) | Engineering Physical EOL Basis | Prohibition Enforced in Code |
|---|---|---|---|
| **PV Inverter** | `5–10 years` OEM product warranty *(Ribeiro 2024 p. 1)* | IGBT fatigue ($D \ge 1.0$, $\Delta V_{ce} \ge +5\%$), Capacitor ($C/C_0 \le 0.80$, $ESR \ge 2\times$), Fan fouling ($R_{\text{th},h-a} \ge 1.35\times$) | Warranty expiry neither proves component wear-out nor constrains physical $B_{10}$ life (`10.5–15.2 yr` in Ribeiro 2024) |
| **Power Transformer** | `1–5 years` workmanship / manufacturing defect | Cellulose thermal consumption $LOL(t) \ge t_{\text{paperlife}}$ (`20–30 yr`), bushing $\tan\delta$/cap shift, DGA key-gas faults | Contractual warranty terms NEVER define dielectric/paper ageing end-of-life |
| **BESS** | Vendor throughput / `70–80%` retained capacity guarantee | Application/chemistry-calibrated $SOH_Q \le SOH_{\text{EOL}}$ (`65%` Ledro 2026; `50% SLB / 60% FB` Terkes 2026; `70%` NASA 18650 cells) | NEVER assert 70% or 80% SOH as a universal manufacturer warranty law |

---

## 2. Registered Component EOL Criteria (`12` Governed Criteria)

| Criterion ID | Asset / Component | Physical EOL Threshold / Equation | Status & Gate Behaviour |
|---|---|---|---|
| `EOL-PV-IGBT-001` | PV / IGBT Module | Bayerer-Miner $D(t) = \sum n_k/N_{f,k} \ge 1.0$ *(Ribeiro 2024 Eq. 11–14; Sangwongwanich 2020)* | `PUBLISHED_REFERENCE_PARAMETERIZED` — blocked without verified $T_j(t)$ & Bayerer params |
| `EOL-PV-IGBT-002` | PV / IGBT Module | On-state voltage drift $\Delta V_{ce}/V_{ce,0} \ge +5\%$ *(Li 2024 p. 5)* | `PUBLISHED_REFERENCE_LAB_ONLY` — blocked in public SCADA lacking $V_{ce(\text{sat})}$ |
| `EOL-PV-CAP-001` | PV / DC-Link Cap | Al-elec $C/C_0 \le 0.80$ or $ESR/ESR_0 \ge 2.0$ (or film spec) | `BLOCKED_REQUIRES_USER_CAPACITOR_DATASHEET` |
| `EOL-PV-COOL-001` | PV / Cooling System | $R_{\text{th},h-a,\text{eff}} / R_{\text{th},h-a,\text{clean}} \ge 1.35$ | Maintenance condition threshold; blocked without $T_h$ & loss boundary |
| `EOL-TRF-INS-001` | Transformer / Cellulose | IEC 60076-7 $LOL(t) \ge t_{\text{paperlife}}$ (`20–30 yr`) *(Achour 2026 p. 14; Ramirez 2025 p. 5)* | Requires full IEC parameters, load factor $K(t)$, and `initial_lol_hours` |
| `EOL-TRF-OIL-001` | Transformer / Oil | Top-oil ceiling + IEEE C57.104 DGA gas screening | `BLOCKED_WHEN_DGA_AND_MOISTURE_ABSENT` |
| `EOL-TRF-WND-001` | Transformer / Winding | $\Theta_H(t) \le \Theta_{H,\text{limit}}$ | Operating thermal envelope limit |
| `EOL-TRF-BUSH-001` | Transformer / Bushing | $\Delta\tan\delta \ge +0.5\%$ or $\Delta C/C_0 \ge +5\%$ | Requires online/test bushing $\tan\delta$ & capacitance inputs |
| `EOL-BESS-CELL-001` | BESS / Cell | $SOH_Q(t) \le SOH_{\text{EOL}}$ (chemistry & application specified) | **VALIDATED** on `NASA PCoE` (`70%` cutoff) |
| `EOL-BESS-PACK-001` | BESS / Module-Pack | Weakest series cell $\min_j SOH_j \le SOH_{\text{EOL}}$ or impedance/voltage spread | Enforces series-string bottleneck |
| `EOL-BESS-SYS-001` | BESS / Array System | System energy SOH $\le SOH_{\text{sys,EOL}}$ | System capacity envelope |
| `EOL-BESS-PCS-001` | BESS / PCS Converter | Converter IGBT $D \ge 1.0$ / capacitor $C/C_0 \le 0.80$ | **STRICTLY SEPARATED** from battery cell SOH (`NOT_ESTIMABLE` without PCS telemetry) |

---

## 3. Component-to-Asset Health Aggregation (`aggregate_component_health`)
Implemented in `engineering/eol_registry.py`:
- Missing/unverified critical components NEVER get masked by zeros or naive averages; when zero verified critical components exist, returns `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`.
- Series-connected critical subsystems compute asset health via weakest-link minimum (`min_c HI_c`), surfacing the exact `limiting_component` alongside optional weighted mean for diagnostic context.

