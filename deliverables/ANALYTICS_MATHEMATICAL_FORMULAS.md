# Analytics Mathematical Formulas, Conventions & Units

Implemented deterministically in `engineering/analytics_engine.py`:

## 1. Universal Time-Resolution Aggregation & Robust Dispersion
For each UTC time bucket (`1h`, `1D`, `1W`, `1ME`), strictly over non-null samples $X = \{x_1, \dots, x_n\}$ ($n > 0$; zero silent interpolation):
- **Mean:** $\mu = \frac{1}{n} \sum_{i=1}^n x_i$
- **Quartiles & IQR (Distribution Range, NOT Confidence Interval):** $Q_1 = P_{25}(X)$, $\text{Median} = P_{50}(X)$, $Q_3 = P_{75}(X)$, $\text{IQR} = Q_3 - Q_1$
- **Median Absolute Deviation (MAD):** $\text{MAD} = \text{median}(|x_i - \text{median}(X)|)$
- **Normalized Robust Outlier Score:** $z_i^{\text{MAD}} = \frac{|x_i - \text{median}(X)|}{1.4826 \cdot \text{MAD}}$ (flagged outlier when $z_i^{\text{MAD}} > 3.5$ or outside $[Q_1 - 1.5\cdot\text{IQR}, Q_3 + 1.5\cdot\text{IQR}]$).

## 2. Elapsed-Time Ordinary Least Squares (OLS) Trend Slope
With exact elapsed time in days $t_i = (\text{ts}_i - \text{ts}_0)_{\text{seconds}} / 86400$:
$$b_{\text{day}} = \frac{\sum_{i=1}^n (t_i - \bar{t})(y_i - \bar{y})}{\sum_{i=1}^n (t_i - \bar{t})^2}, \qquad b_{\text{hour}} = \frac{b_{\text{day}}}{24}$$
95% Confidence Interval uses Student-$t$ critical value $t_{0.975, n-2} \cdot \text{SE}(b)$. When $n < 24$, trend direction emits `LOW_SAMPLE_WARNING`.
**Physical Caution:** Positive temperature slopes or negative efficiency slopes do NOT automatically prove permanent component degradation without controlling for irradiance, ambient context, and sensor drift.

## 3. Three-Phase AC Power & Efficiency
- When AC active power $P$ (kW) and power factor $|PF| \ge 0.1$ are valid (or measured $P, Q$):
  $$S = \sqrt{P^2 + Q^2} \;\; [\text{kVA}], \qquad PF = \frac{P}{S}$$
- DC-to-AC conversion efficiency (strictly requires simultaneous $P_{\text{DC}} > 1.0\,\text{kW}$ and valid $P_{\text{AC}}$):
  $$\eta = \text{clip}\left(\frac{P_{\text{AC}}}{P_{\text{DC}}} \times 100,\; 0,\; 100\right)\;\; [\%]$$

## 4. Expanded Thermal Temperature Differences
- IGBT-to-Ambient Temperature Rise: $\Delta T_{\text{IGBT}} = T_j - T_{\text{air}}$ $[{}^\circ\text{C}]$
- Junction-to-Heatsink Gradient: $\Delta T_{jc} = T_j - T_h$ $[{}^\circ\text{C}]$
- Heatsink-to-Ambient Gradient: $\Delta T_{ha} = T_h - T_{\text{air}}$ $[{}^\circ\text{C}]$
- Thermal Headroom: $\Delta T_{\text{headroom}} = T_{j,\max} - T_j$ $[{}^\circ\text{C}]$ (only when $T_{j,\max}$ limit is configured in metadata/policy).
- Thermal resistance $R_{\text{th}} = \Delta T / P_{\text{loss}}$ is NOT inferred without verified steady-state $P_{\text{loss}}$.

