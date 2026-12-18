# Final Model Card — `h3_prod_v1.1.0` (ZENITH'26 HC-03)

- **Model Version:** `h3_prod_v1.1.0` (replaces `h3_prod_v1.0.0`, which used random-stay `intercept_index_prior` calibration)
- **Model Family:** `CatBoostClassifier` (`depth=4`, `l2_leaf_reg=10.0`, `learning_rate=0.03`, `iterations=700`, `random_seed=42`)
- **Features:** `95` strictly discharge-time features (demographics, utilization history, normalized WHO ICD-10 diagnoses & comorbidities, inpatient procedures, admission/discharge disposition, medication count, follow-up status, unit-cleaned labs + informative missingness & ambiguity flags, clinical interactions).
- **Calibration (`first_stay_oof_platt`):** 5-fold patient-disjoint grouped out-of-fold Platt (logistic sigmoid) scaling fitted on each unique patient entity's earliest stay in `train.csv` (`n=13,586` unique patients), eliminating the downward bias caused by random-stay terminal sampling in bounded windows while preserving exact rank order.
- **Post-Processing:** `HIGH`-confidence same-stay duplicate score harmonization (`harmonize_duplicates=True`, averaging probabilities across `282` paired test encounters).
- **Training Data:** `data/train.csv` (`20,044` labeled synthetic encounters, `2024-01-01` to `2025-06-01`, overall unplanned 30d prevalence `13.51%`).
- **26-Week First-Stay Test-Scale Evaluation (`n=5,474`, `observed prevalence=0.1182`, patient-disjoint):**
  - **Primary Score:** **`0.515330`** vs `0.424559` (`v1.0.0`) vs `0.445503` (official baseline)
  - **AUC-PR:** **`0.311327`** | **Recall@50:** **`0.532815`** | **10-Bin ECE:** **`0.011163`** (down `-80.3%` from `0.056549`) | **ROC-AUC:** **`0.762869`** | **Brier:** **`0.093253`** (`cal_intercept: -0.0145`, `cal_slope: 0.9664`).
- **Test Submission (`submission/H3_predictions.csv`):** `5,486` rows, `mean=0.12431`, `median=0.084965`, `min=0.007364`, `max=0.82393`.
- **Artifact SHA-256:** `305e9ceae6c50e142613f7fcacff69c810954e1bbde8e3a4f1cf920257adc986` (`models/production/production_model.joblib`, verified via `manifest.json`).
- **Intended Use & Limitations:** Clinician-assisting discharge prioritization for Chandrapuri District Hospital (`50` patients/week). Not an emergency triage tool, not causal, trained purely on synthetic data (`days_since_last_discharge` PSI=`0.2685`), and hidden test labels remain unseen.
