# Research roadmap and acceptance protocol

## Candidate approaches
A: physics-only; B: ML-only; C: hybrid (residual correction, physics-informed features, consistency gate); D: fixed workflow; E: agentic hybrid investigation. Do not assume E wins.

## Required common test scenarios
Clean baseline; random missing values; spikes; gradual drift; stuck sensors; irregular timestamps; ambient/load shifts; unseen operating regime; inverter holdout; combined data and sensor faults.

## Evaluation criteria
Temperature MAE/RMSE/R2; anomaly precision/recall/F1; false and missed degradation decisions; correct abstention under insufficient evidence; physical consistency; uncertainty calibration; cross-inverter/operating-regime transfer; explainability/provenance; runtime; engineering feasibility.

## Data tracks
1. Public PV operational datasets for operational context and power relationships.
2. IGBT/power-cycling datasets for device-level thermal/fatigue experiments where compatible measurements exist.
3. Synthetic physics-generated data for controlled ground-truth corruption experiments.
4. L&T data only after approval, with independent time/site/inverter holdouts.

## Mandatory controls
Preserve raw source files and checksums. Record units, mappings, preprocessing and model versions. Use chronological splits and group holdouts; avoid row-random leakage. Define acceptance thresholds before experiments. Distinguish measured from estimated junction temperature. Record all model parameters, assumptions and uncertainty. Require engineer review. Never infer component RUL without validated fatigue curves.

## Novelty hypotheses (unproven)
N1 availability-aware model selection; N2 evidence-gated degradation under combined data/sensor faults; N3 physics/ML disagreement investigation; N4 traceable parameter provenance; N5 context-normalised persistent degradation; N6 agentic orchestration versus the identical fixed workflow. The strongest initial candidate to test is N2+N3+N4. A literature and patent review plus ablation studies are required before making a novelty claim.

## Phases
0 feasibility/literature/parameter availability; 1 model sandbox; 2 imperfect-data experiments; 3 agentic investigation; 4 independent validation and selection; 5 application hardening and deployment controls.
