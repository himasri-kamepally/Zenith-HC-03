# HC-03 — Final Model Evidence & Clean-Room Reproducibility Guide

## 1. Problem Framing & Why Supervised Binary Classification

- **Target Variable (`unplanned_30d`):** Binary indicator (`1` if `readmission_type == 'unplanned'`, `0` otherwise). Planned readmissions (e.g., scheduled chemotherapy cycles or staged procedures) are excluded from the positive target (`0`) per `evaluate.py`, because outreach calls cannot prevent scheduled clinical care.
- **No External AI Required:** Predictions, calibrations, and TreeSHAP explanations run deterministically offline (`python`, `catboost`, `scikit-learn`, `shap`) in ~`2.2s` for all `5,486` test rows.

---

## 2. Dataset & Leakage Controls

- **Training Set (`data/train.csv`):** `20,044` labeled discharge encounters (`2024-01-01` to `2025-06-01`, `74` weeks, overall unplanned rate `13.51%`).
- **Official Test Set (`data/test.csv`):** `5,486` unlabeled discharge encounters (`2025-06-02` to `2025-11-30`, `26` Monday–Sunday weeks, target `6.31%` index prior via age/sex/department/time structure).
- **Messiness Handled (`preprocessing.py`, `icd10.py`, `deduplication.py`):**
  - `184` WHO ICD-10 codes normalized (`100%` test coverage, mapping local descriptions cleanly).
  - Unit-error lab detection & conservative bounds (flagging e.g. unit errors + ambiguous creatinine `20–35` -> treated as missing rather than corrupting creatinine distributions).
  - Informative missingness flags preserved for all 7 labs, `days_since_last_discharge`, `followup_scheduled`, `procedures`, `secondary_dx_codes`.
  - Conservative HIGH-confidence duplicate detection (`282` test encounters harmonized by mean predicted risk across duplicate stay records without merging uncertain matches).
- **Temporal & Entity-Separated Validation (`splits.py`):** Grouped by `entity_patient_id` so the same person never leaks across train and validation folds, respecting discharge-time cutoff boundaries.

---

## 3. Benchmarked Model Families (`phase1_leaderboard.json` & `phase2_optimization.json`)

Seven model families were trained across the `95` strictly discharge-time engineered features (`seed=42`):
- Official Logistic Regression (`9` features baseline)
- Improved L2 Logistic Regression (`95` features)
- Histogram Gradient Boosting (`hist_gb`)
- Random Forest (`rf`)
- **CatBoost** (`cb_d4_l2_10` — selected)
- LightGBM (`lgb`)
- XGBoost (`xgb`)

**Why `CatBoostClassifier` (`depth=4`, `iterations=700`, `learning_rate=0.03`, `l2_leaf_reg=10`)?**
- Natively handles high-cardinality clinical categoricals (`primary_dx_cat3`, `department`, `payer_type`, `discharge_disposition`) and ordered missingness splits without sparse OHE explosion.
- Achieved the top strict calibrated development composite score (**`0.481044`**, `ECE 0.010787`) outperforming single LogReg (`0.459443`), LightGBM (`0.44745`), and multi-model blends (`0.465106–0.477623`).

---

## 4. Official Scoring Metric & Calibration Evidence

Verified directly from `H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk/evaluate.py`:

$$\text{Primary Score} = 0.4 \times \text{AUC-PR} + 0.4 \times \text{Recall@50} + 0.2 \times \left(1 - \min\!\left(\frac{\text{ECE}}{0.10},\, 1\right)\right)$$

*(where `Recall@50` measures the share of each week's unplanned readmissions captured by the top 50 ranked encounters/week, averaged across weeks, and `ECE` uses `10` equal-mass decile bins capped at `0.10`.)*

| Metric | Official Baseline (`LogReg`, 9 feat) | Production Model (`h3_prod_v1.0.0`, Calibrated CatBoost, 95 feat) | Notes |
| :--- | :---: | :---: | :--- |
| **Primary Composite Score** | `0.404629` | **`0.492326`** | ~`21.67%` relative improvement (locked holdout `n=2,850`; NOT "accuracy") |
| **AUC-PR** | `0.190385` | **`0.228145`** | Ranking quality under `~7.58%` locked holdout prevalence |
| **Recall@50** | `0.529289` | **`0.575924`** | Operational capture under hospital `50/week` cap |
| **10-Bin ECE** | `0.041620` | **`0.014651`** | ~`64.8%` ECE reduction via **index-prior intercept calibration** |
| **ROC-AUC (informational)** | `0.723291` | **`0.778105`** | Separability |
| **Brier Score** | `0.068887` | **`0.064579`** | Proper scoring check |

- **Disclosure:** Locked holdout (`2025-03-03` to `2025-06-01`, `n=2,850`) is **semi-independent** because earlier Phase 1 aggregate audits touched that cohort. Hidden test metrics are unknown; never generalize performance beyond Chandrapuri synthetic test data.
- **Why Index-Prior Intercept Calibration Worked:** Training encounters span `2024–2025` where repeat admissions inflate observed encounter risk (`13.51%` vs `6.31%` index prior in test). Shifting log-odds intercept cleanly aligns calibrated probabilities with target test base rate without perturbing rank-based `AUC-PR` or `Recall@50`.

---

## 5. TreeSHAP Explanations & Interactive Model Laboratory

- `engine.explain_patient()` runs `shap.TreeExplainer` on raw CatBoost log-odds (`shap_log_odds_raw_model`) paired with human-readable facts and `causal_disclaimer` (*statistical associations only, never causal proof or diagnosis*).
- Judges can alter synthetic patient vitals, labs, medications, and follow-up flags inside **Model Intelligence** to observe live `CatBoostClassifier` inference (`max_abs_diff = 0.0` batch vs single).

---

## 6. Clean-Room Reproducibility Commands & Checksums

```powershell
# Reconstruct h3_prod_v1.0.0 and regenerate submission/H3_predictions.csv
$env:PYTHONPATH = "FULL_CODE\src"
.\.venv\Scripts\python.exe -m h3_readmission.phase2_finalize

# Run independent preflight check
.\.venv\Scripts\python.exe FULL_CODE\scripts\submission_preflight.py
```

- **Frozen Model Artifact (`models/production/production_model.joblib`):** `0684f7f5f38fd3198e32f718fb006c382f9a0fbd4adaffce90659c4bf219ea7d`
- **Submission File (`submission/H3_predictions.csv`, 5,486 rows):** `e13f86062118b378ede48b06370467cd79d1393cebbe30471bd951e9dfdeefae` (`max_abs_diff_vs_frozen_engine = 0.0`)
- **Official Evaluator (`H3_30Day_Readmission_Risk/.../evaluate.py`):** `85aa5ffbd6c48e58c98b146f2dd62085fc8eca5f35473b1ae707a49c84ffbe63`
