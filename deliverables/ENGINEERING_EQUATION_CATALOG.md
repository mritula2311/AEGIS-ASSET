# AEGIS Multi-Asset Engineering Equation Catalog & Research Evidence Matrix

**Status Classifications Used:** `Implemented`, `Executed`, `Independently verified`, `Experimentally validated`, `Not testable`, `Insufficient evidence`, `Proposed`.

---

## 1. Research Evidence Matrix (All 15 Audited Publications)

| Source PDF | Citation | Asset Scope | Core Governing Equations / Models | Key Extracted Constants & Page | Dataset / Limitations | AEGIS Integration Status |
|---|---|---|---|---|---|---|
| `Reduced-Order_Thermal_Modeling_for_Photovolta.pdf` | Sangwongwanich, Wang & Blaabjerg (2020), *IEEE OJPEL* 1:407-419 | PV Inverter (3-ph 1200V/50A IGBT) | IGBT losses `Eq. (1)`; Lumped Foster `Eq. (2)`; Bayerer `Eq. (3)`; Miner `Eq. (4)` | `A=9.34e14`, `VC=12`, `t_on > 1s`, `tau_jc ~ 1s`, `tau_ca ~ 10min` `[p. 3-8]` | 10-h lab bench (`Ta=25C`); air-cooled only `[p. 5, 11-12]` | **Implemented & Executed** (`engineering/inverter.py`) |
| `PIIS240584402401870X.pdf` | Alavi et al. (2024), *Heliyon* 10:e25839 | PV Inverter (4 kW H4 + PV panels) | Modified SKiM63 `Eq. (1)`; Miner `Eq. (2)`; Weibull & series sys `Eq. (3)-(5)` | `FGH40T70SHD`: `R_th(jc)=0.56 K/W`, `A=3.4368e14`, `ar=0.29`, `Ea=0.06606 eV` `[p. 5-8]` | HelioClim-3 15-min sim (`Genk/Accra/Kabd`); note sign typos in PDF extraction `[p. 6, 9]` | **Implemented (parameter-gated)**; SKiM63 constants documented separately from Bayerer |
| `Junction_Temperature_Prediction_and_Lifetime_.pdf` | Ribeiro et al. (2024), *Eletrônica de Potência* 29:e202438 | PV Inverter (40 kW, 6x IFS150B12N3E-B31) | Loss `Eq. (1)`, Thermal `Eq. (2)`, Two-pulse `Eq. (10)`, Bayerer `Eq. (11)`, Series `Eq. (13)-(14)` | Table 2: `R_th_jc=0.2 K/W`, `R_th_ch=0.083`, `R_th_ha=0.06`; Table 3 Bayerer (`A=9.34e14, beta1=-4.416, beta2=1285, beta3=-0.463, beta4=-0.716, beta5=-0.761, beta6=-0.5`) `[p. 3-6]` | 10-yr Solcast (3 Brazilian cities); separates 5-10 yr OEM warranty from 10.5-15.2 yr `B10` `[p. 1, 10]` | **Implemented, Executed & Verified** (`engineering/inverter.py`, `engineering/registry.py`) |
| `A fast and effective method for reliability assessment of PV inverter.pdf` | Fan et al. (2026), *IJEPES* 174:111518 | PV Inverter (175 kW 2-stage) | Bayerer `Eq. (1)`; Miner `Eq. (2)`; GPRAL `Eq. (3)-(7)`; K-means `Eq. (8)-(11)` | `C_dc=2500 uF`, target `25 yr` (`D<0.04/yr`); GPR bounds `[600-1100 V, 4-11 kHz, 0-175 kW, 0-40 C]` `[p. 6-15]` | Confidential Datong/Lhasa 5-min data; no empirical `R_th`/Bayerer constants listed `[p. 6, 16]` | **Evidence-integrated** (GPR uncertainty + annual damage bounds) |
| `Accuracy of IGBT junction temperature prediction.pdf` | Li et al. (2024), *IEEE TPEL* | IGBT Modules (`MMG75SR120B`, `FGH60N60SMD`) | ISFO-optimized RBF SVR mapping `(V_ce, I_c, cycles) -> T_j` `[p. 6-9]` | Explicit EOL: `Delta V_ce >= +5%` reached at `6,000` cycles `[p. 5]` | Lab accelerated aging (386 groups, 70/30 split); requires online `V_ce(sat)` sensor `[p. 9, 11]` | **Registered EOL (`EOL-PV-IGBT-002`)**; blocked in public SCADA without `V_ce` |
| `Journal of Engineering - 2026 - Nguyen - ...pdf` | Nguyen et al. (2026), *J. Eng.* 7443278 | Whole PV Inverter (50 kW Solax X3) | Tree ML (RF/XGB/GB/HistGB) predicting `T_inv` `[p. 4-10]` | `R^2=0.9947`, `RMSE=0.601 C` (RF/XGB); removes `temp=0` rows `[p. 4, 7-10]` | 4 days Binh Phuoc 5-min logs (`n=577`); lacks ambient temp/irradiance & seasonality `[p. 3, 13-14]` | **Architectural benchmark comparison** (reinforces tree baselines) |
| `Paper_131-Temperature_Prediction_for_Photovoltaic_Inverters.pdf` | Lara-Vargas et al. (2025), *IJACSA* 16(2) | Whole PV Inverter (36 kW Yaskawa) | PSO-Symbolic Regression `Eq. (5)`, GA-SR `Eq. (4)`, MLR `Eq. (3)` `[p. 5-6]` | Test `RMSE=4.12 C`, `MAE=3.31 C` `[p. 6-7]` | 1-yr hourly Colombia (`70/30`); omits ambient temp & humidity `[p. 3, 9]` | **Literature baseline only** |
| `journal.pone.0346925.pdf` | Kshatri et al. (2026), *PLOS One* 21(4) | 3 kW PV Inverter (Si vs SiC vs GaN) | Foster `Eq. (1)-(2)`; Switching loss `Eq. (3)-(4)`; Weibull `B_x` `Eq. (7)-(9)` `[p. 4-6]` | Note paper prints Bayerer exp numerator sign & negligible `P_sw ~ 0.001 W` artifact `[p. 6, 8]` | Narsapur 1-min yearly sim; reuses IGBT curve across WBG switches `[p. 7, 24]` | **Cross-checked & Guarded** (WBG cannot borrow Si IGBT curves) |
| `1-s2.0-S0952197624017147-main.pdf` | Ramirez et al. (2025), *EAAI* 139:109556 | Power Transformer (1100 kVA Ester PV) | IEC 60076-7:2018 HST `Eq. (1)-(4)`; 1D diffusion PDE `Eq. (5)-(8)`; Montsinger `Eq. (34)-(37)` | Table 1: `DeltaTheta_HR=15.1 C, k21=2.32, k22=2.05, tau_0=266.8 min, tau_w=9.75 min`; `V=2^((T_H-98)/6)` `[p. 3, 5-7]` | Confidential 4-day Sierra Brava PV transformer + FOS; no oil convection `[p. 7, 11-13]` | **Implemented & Executed** (`engineering/transformer.py`) |
| `s40323-026-00329-6.pdf` | Achour et al. (2026), *AMSES* 13:9 | Power Transformer (ONAN Mineral Oil) | 3D CFD `Eq. (2)-(10)`; sPGD `Eq. (11)`; IEC Arrhenius `Eq. (12)-(14)`; SINDy `Eq. (16)-(23)` | `V(T_hs) = exp(15000/(110+273) - 15000/(T_hs+273))`, `t_paperlife = 20 yr` `[p. 13-15]` | 50 CFD runs + 50-yr Paris Ta + synthetic load/EOL cycles `[p. 11, 13-15]` | **Implemented & Verified** (absolute-K Arrhenius in `engineering/transformer.py`) |
| `s42162-026-00634-9.pdf` | Liu et al. (2026), *Energy Informatics* 9:25 | Power Transformer (`ETTh2`) | SSA-CEEMDAN-Transformer-BiGRU; horizon surrogate `RUL = T - W - i*S` `Eq. (11)` `[p. 5-16]` | `ETTh2` 1-h (`n=17,420`); Test `R^2=0.9721` `[p. 12, 22]` | Explicitly notes `ETTh2` lacks failure/EOL annotations `[p. 12-13]` | **Audited & Implemented in Experiment Suite** (`NOT_TESTABLE` RUL check!) |
| `1-s2.0-S2950345026000072-main.pdf` | Ledro et al. (2026), *Meas.: Energy* 10:100091 | Grid BESS (1131 kWh NMC pouch) | Partial Coulomb `SOH_k` `Eq. (8)-(9)`; 1-RC EKF `Eq. (12)-(19)`; PF RUL `Eq. (22)-(25)` | `C_N=64 Ah`, `SOH_EOL=65%`, `dSOC>=3%`, `<=0.5C`, `N=1000`, `sigma_m=0.5%` `[p. 2-7]` | 2.3-yr microgrid (confidential); linear model confounded by temp decline `[p. 8-10]` | **Implemented & Experimentally Validated** (`engineering/bess.py`) |
| `computation-14-00047-v2.pdf` | Wang et al. (2026), *Computation* 14:47 | Second-Life NMC PV-BESS (300 V) | 2-RC ECM `Eq. (4)-(7)`; 2R/2C thermal `Eq. (8)-(9)`; ASBS/Derating `P_max` `Eq. (14)-(19)` | Table 3: `R0=2.8mOhm, R1=1.9mOhm, C1=1800F, R2=5.4mOhm, C2=2000F`, `k_T=0.002/C, k_R=0.7` `[p. 4, 11, 14]` | 24-h / 30-day repeated Simulink sim; no experimental EOL cutoff `[p. 14-22]` | **Implemented** (`bess_2rc_ecm_ekf_soc` & `compute_bess_bms_power_capability`) |
| `s41598-026-54423-1.pdf` | Khoufi et al. (2026), *Sci. Rep.* 16:24985 | Li-ion Cells (Kaggle 680 cycles) | BPSO + 1D CNN-DNN RUL regression `[p. 11-20]` | Reported `R^2=99.01%` on normalized target `[p. 21]` | **Critical pitfall**: random 70/15/15 split leaks same cell IDs & uses `SOH`+`cycle` directly `[p. 11, 13]` | **Methodological counter-example** (enforces LOBO isolation in `experiments.py`) |
| `s41598-026-61586-4.pdf` | Terkes et al. (2026), *Sci. Rep.* 16:34049 | Second-Life NMC Microgrid ESS | Coupled cyc/cal decay `Eq. (10)-(11)`; SoH-adaptive SoC/C-rate zones `Eq. (12)` `[p. 10-12]` | `alpha_deg=1.8`, `L_cyc=3000`, `eta_EOL=0.50 (SLB)/0.60 (FB)` `[p. 1, 11, 17]` | 20-yr sim without temp Arrhenius term `[p. 25]` | **Incorporated in EOL separation & capability policy** |

---

## 2. Deterministic Engineering Equation Reference

### A. PV Inverter (`engineering/inverter.py` & `engineering/models.py`)
1. **Conduction & Switching Losses** *(Sangwongwanich 2020 p. 3; Ribeiro 2024 p. 3)*:
   - $P_{\text{con}} = V_{ce0} I_{c,\text{avg}} + R_{ce} I_{c,\text{rms}}^2$ `[W]`
   - $P_{\text{sw}} = f_{\text{sw}} (E_{\text{on}} + E_{\text{off}}) \frac{I_{c,\text{rms}}}{I_{\text{ref}}} \frac{V_{\text{dc}}}{V_{\text{ref}}}$ `[W]`
   - **Boundary invariant:** Never equate $P_{\text{dc}} - P_{\text{ac}}$ to $P_{\text{IGBT}}$.
2. **N-Node Dynamic Foster / Cauer Thermal RC Network**:
   - $C_i \frac{dT_i}{dt} = P_i(t) - \sum_j \frac{T_i - T_j}{R_{ij}}$ `[°C]`, sub-stepped whenever $\Delta t_{\text{SCADA}} > 0.2 \min(R_i C_i)$.
3. **ASTM E1049-85 Rainflow & Bayerer Fatigue + Miner Damage** *(Ribeiro 2024 Eq. 11 p. 5)*:
   - $N_f = A (\Delta T_j)^{\beta_1} \exp\left(\frac{\beta_2}{T_{j,\min} + 273.15}\right) t_{\text{on}}^{\beta_3} I_B^{\beta_4} V_C^{\beta_5} D^{\beta_6}$ `[cycles]`
   - $D(t) = \sum_k \frac{n_k}{N_{f,k}}$, $U_{\text{sys}}(t) = 1 - (1 - U_{\text{IGBT}}(t))^m$
4. **DC-Link Capacitor Ageing** *(Technology-specific gate)*:
   - $L_{\text{eff}} = L_0 \cdot \mathbb{E}\left[2^{(T_h - T_{\max})/10} (V_{\text{dc}} / V_{\text{rated}})^{n_V}\right]^{-1}$

### B. Power Transformer (`engineering/transformer.py`)
1. **IEC 60076-7 (2018) Dynamic Hot-Spot** *(Ramirez 2025 Eqs. 1-4 p. 3)*:
   - $\Theta_H(t) = \Theta_{TO}(t) + \Delta\Theta_{H1}(t) - \Delta\Theta_{H2}(t)$ `[°C]`
   - $k_{22}\tau_w \frac{d\Delta\Theta_{H1}}{dt} = k_{21}\Delta\Theta_{H,R} K(t)^y - \Delta\Theta_{H1}$
   - $\frac{\tau_o}{k_{22}} \frac{d\Delta\Theta_{H2}}{dt} = (k_{21}-1)\Delta\Theta_{H,R} K(t)^y - \Delta\Theta_{H2}$
2. **IEC 60076-7 (2018) Insulation Ageing (Mandatory Kelvin Scale)**:
   - Thermally upgraded (`110 °C`, Achour 2026 Eq. 12 p. 14): $V(T_H) = \exp\!\left(\frac{15000}{383.15} - \frac{15000}{T_H + 273.15}\right)$
   - Non-upgraded (`98 °C`, Ramirez 2025 Eq. 34 p. 5): $V(T_H) = 2^{(T_H - 98)/6}$
   - $LOL = \int_0^t V(T_H(\tau))\,d\tau$ `[equivalent hours]`

### C. BESS (`engineering/bess.py`)
1. **Partial-Discharge Coulomb Counting SOH** *(Ledro 2026 Eqs. 8-9 p. 4)*:
   - $\widehat{SOH}_k = \frac{\sum I_i \Delta t_i / 3600}{C_N} \cdot \frac{100}{|\Delta SOC_k|} \cdot 100$ `[%]`, gated on $I \le 0.5\,C_N$ and $\Delta SOC \ge 3\%$.
2. **2-RC ECM + EKF SOC** *(Wang 2026 Eqs. 4-7, 14 p. 3-4, 8)*:
   - $U_k = U_{OC}(z_k, T_k) - i_k R_0 - U_{1,k} - U_{2,k}$
   - $U_{m,k+1} = e^{-\Delta t / (R_m C_m)} U_{m,k} + R_m (1 - e^{-\Delta t / (R_m C_m)}) i_k$, $m \in \{1, 2\}$
3. **PF RUL** *(Ledro 2026 Eqs. 22-25 p. 5)*:
   - $t_{\text{EOL}}^{(i)} = \frac{SOH_{\text{EOL}} - b^{(i)}}{a^{(i)}}$ `[days/cycles]`

### D. Constrained Capability & Derating (`engineering/capability.py`)
- Strictly separated from cumulative ageing:
  $$P_{\text{available}}(t) = \max P \quad\text{s.t. verified thermal, electrical, SOC, and operational constraints}$$
  - PV Inverter: $P_{\text{avail}} = \min(P_{\text{rated}}, P_{\text{thermal}}(T_j), P_{\text{AC,max}}, P_{\text{curt}})$
  - Transformer: $S_{\text{avail}} = \min(S_{\text{rated}}, S_{\text{hotspot}}(T_H), S_{\text{top-oil}}(T_{TO}))$
  - BESS *(Wang 2026 Eq. 18 p. 11)*: $P_{\max}(z,T,SOH_Q) = P_{\text{rated}}[1 - k_T(T-T_0)_+ - k_R(1-SOH_Q)]$ intersected with SOC bounds.

