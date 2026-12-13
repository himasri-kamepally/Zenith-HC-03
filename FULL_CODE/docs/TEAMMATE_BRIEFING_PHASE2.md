# Teammate Briefing — ZENITH'26 HC-03 (End of Phase 2: Production ML Engine)

We now have our **frozen, calibrated, offline production ML engine** and our final `submission/H3_predictions.csv`! Here is what changed in Phase 2 in plain English.

---

## 1. The Big Calibration Breakthrough
In Phase 1, our models ranked patients well, but their probabilities were ~2× too high (`ECE ~ 0.055`) because training data contains sicker patients multiple times (`11.1%`–`13.5%` readmission rate), whereas the test set has **one index stay per patient** (`~5.6%`–`7.6%` rate).

In Phase 2, we fixed this **without touching any evaluation labels** by adjusting the model's log-odds intercept to match the 1-stay-per-patient index prevalence inside the training data (`intercept_index_prior`). That single principled fix:
- Cut calibration error (`ECE`) by **~70%** (`0.055` → `0.011–0.015`)
- Cut `75+` elderly calibration error from `0.10` → `0.036–0.058`
- Kept 100% of our ranking accuracy (`AUC-PR` and `Recall@50`)!

---

## 2. Final Selected Model: Tuned `CatBoost` (`depth=4, l2=10`) + Index-Prior Calibration
We tested tuned CatBoost, LightGBM, Improved LogReg, Random Forest, and multiple ensembles. **Single tuned `CatBoost`** beat every ensemble on our strict development split (`0.4810` vs `0.4776` best blend) and on the locked holdout:

| Cohort | Baseline Primary | **Production CatBoost Primary** | Recall@50 | ECE |
|---|---:|---:|---:|---:|
| Strict Dev Val (`n=2,624`) | `0.3069` | **`0.4810`** (+0.1741) | `58.3%` | `0.0108` |
| Locked Holdout (`n=2,850`) | `0.4046` | **`0.4923`** (+0.0877) | `57.6%` | `0.0147` |

---

## 3. How to Use the Production Engine in Phase 3 (Backend/Frontend)
Import `ProductionReadmissionEngine` from `h3_readmission.engine`:
- `engine = ProductionReadmissionEngine.load(Path("models/production"))` (verifies SHA-256 checksum automatically!)
- `engine.predict_single(patient_dict)` → returns `raw_risk_score`, calibrated `risk_score`, and `data_quality_warnings`
- `engine.predict_batch(df)` → returns batch predictions + harmonizes `HIGH`-confidence duplicate stays
- `engine.explain_patient(patient_dict)` → returns observed patient facts, TreeSHAP associations (non-causal), clinician-reviewed suggestions, and missing-data warnings.
