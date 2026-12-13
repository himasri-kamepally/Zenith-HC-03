# Model Card — `h3_prod_v1.0.0` (Chandrapuri District Hospital 30-Day Readmission Risk)

- **Model Version:** `h3_prod_v1.0.0`
- **Algorithm:** `CatBoostClassifier` (`iterations=700, learning_rate=0.03, depth=4, l2_leaf_reg=10.0, random_seed=42`)
- **Calibration:** `intercept_index_prior` (logit-intercept shift from multi-stay training prevalence `0.135103` to index-stay training prevalence `0.076256`, preserving rank order)
- **Duplicate Harmonization:** Mean calibrated probability across `HIGH`-confidence same-stay duplicate pairs
- **Training Data:** `data/train.csv` (20,044 synthetic adult inpatient discharges, `2024-01-01` to `2025-06-01`)
- **Features:** 95 deterministic discharge-time features (utilization, normalized WHO ICD-10 diagnoses & comorbidities, procedures, admission/discharge/meds/follow-up, unit-cleaned labs + missingness flags, demographics, clinical interactions)
- **Artifact Location:** `models/production/production_model.joblib` + `models/production/manifest.json` (SHA-256 verified)
- **Intended Use:** Clinician-assisting discharge prioritization for Chandrapuri District Hospital's 50-calls/week care-coordination team. **Not** for autonomous diagnosis, prescribing, or unsupervised clinical decisions.
- **Limitations:** Trained on synthetic data; `days_since_last_discharge` shifts longitudinally (`PSI=0.2685`); younger `<40` patients have lower call-list representation due to lower baseline risk (`3.27%` vs `16.86%` in `75+`).
