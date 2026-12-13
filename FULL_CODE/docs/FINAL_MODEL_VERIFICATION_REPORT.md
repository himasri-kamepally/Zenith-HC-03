# Final Model Verification Report — ZENITH'26 HC-03

## 1. Frozen Production Artifact & Checksums
- **Model ID:** `h3_prod_v1.0.0` (`CatBoostClassifier`, depth 4, L2 leaf reg 10, learning rate 0.03, 700 iterations, 95 discharge-time features, index-prior intercept calibration, HIGH-confidence duplicate harmonization).
- **Production Model SHA-256 (`models/production/production_model.joblib`):** `0684f7f5f38fd3198e32f718fb006c382f9a0fbd4adaffce90659c4bf219ea7d`
- **Submission CSV SHA-256 (`submission/H3_predictions.csv`):** `e13f86062118b378ede48b06370467cd79d1393cebbe30471bd951e9dfdeefae`
- **Official Evaluator SHA-256 (`H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk/evaluate.py`):** `85aa5ffbd6c48e58c98b0637046f2dd62085fc8eca5f35473b1ae707a49c84ffbe63`

## 2. Independent Verification Results
- **Exact Submission Reproduction:** Running `ProductionReadmissionEngine.load(...)` and `predict_batch(test_df, harmonize_duplicates=True)` across all `5,486` test encounters reproduced `submission/H3_predictions.csv` with `max_abs_diff_vs_frozen_engine = 0.0`.
- **Output Bounds:** `0` NaNs, `min_prob = 0.00312`, `max_prob = 0.674113` (all finite within `[0, 1]`).
- **Offline Operation:** Zero external AI API calls; model loads locally and verifies `manifest.json` SHA-256 before inference.
- **Validation Independence Note:** Locked evaluation (`Primary: 0.492326`, `AUC-PR: 0.228145`, `Recall@50: 0.575924`, `ECE: 0.014651`, `ROC-AUC: 0.778105`, `Brier: 0.064579`, vs baseline `0.404629`) is semi-independent due to Phase 1 aggregate exposure; hidden test performance remains unknown.

## 3. Production Robustness Probes & Defect D1 Fix
- `empty_dataframe_0_rows`, `single_patient_row`, `all_labs_missing`, `unseen_dept_and_dx`, `ambiguous_creatinine_27` (warned), `extreme_numeric_hb999_age150` (warned), and `large_batch_5486_rows` all completed cleanly.
- **Defect D1 Fixed:** `preprocess_dataframe` (`preprocessing.py`) and `validate_and_prepare` (`engine.py`) plus `SingleEncounterInput` (`schemas.py`) now raise clean `ValueError` / HTTP 400 / HTTP 422 on malformed `admit_date`/`discharge_date`, negative utilization/medication counts, and `length_of_stay_days < 1`. Verified via `test_phase6.py`.
