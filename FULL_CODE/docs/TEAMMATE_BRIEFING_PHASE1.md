# Teammate Briefing — ZENITH'26 HC-03 (End of Phase 1)

Welcome to the HC-03 (**30-Day Unplanned Readmission Risk**) ML engine! Here is a plain-language guide to what we built in Phase 0 and Phase 1, what works, and what comes next.

---

## 1. What Problem Are We Solving?
Chandrapuri District Hospital discharges ~210–270 adult patients per week, but its care-coordination team (two nurses and one pharmacist) can only call **50 patients per week**. Our job is to:
1. Predict each patient's probability of an **unplanned** 30-day readmission at the moment of discharge (scheduled returns like chemo cycles count as `0`).
2. Make sure the probabilities are **honest (calibrated)** — if we say 30%, roughly 30% should actually return.
3. Explain **why** a patient is high risk in plain clinical terms so a nurse/pharmacist knows what action to take.

---

## 2. How Our Pipeline Works (End-to-End)
1. **Clean the messy hospital data (`preprocessing.py` & `icd10.py`):**
   - Fixes lab unit errors (e.g., haemoglobin entered in g/L instead of g/dL, WBC in cells/µL, slipped decimals on Na+/K+, HbA1c in mmol/mol).
   - Maps 100% of messy diagnosis codes & doctor abbreviations (`CHF`, `AECOPD`, `# NOF`, `FTND`) to official WHO ICD-10 codes.
   - Preserves missingness flags (`*_is_missing`), because *not* ordering a lab test is itself a clinical signal.
2. **Detect duplicate registrations (`deduplication.py`):**
   - Finds patients registered twice under two different IDs for the same stay (454 pairs in train, 142 in test) so we never leak the same person across train and validation.
3. **Engineer 95 clinical features (`features.py`):**
   - Prior admissions/ED visits, `days_since_last_discharge` (bucketed to handle time shift), chronic comorbidities, procedures, LAMA/DAMA discharge, follow-up status, polypharmacy (`>=8` meds), cleaned labs, and interactions like `polypharmacy_x_no_followup`.
4. **Train & verify models (`modeling.py` & `verify_model.py`):**
   - Everything runs **100% locally and offline** — no external APIs.

---

## 3. Models Trained & Verified Scores
We tested **7 algorithms** on the exact same strict prospective validation split (`strict_dev_val`, `n=2,624`, 13 weeks, 1 stay per patient) using the official `evaluate.py` scorer:

| Model | Strict Dev Primary Score | Recall@50 (Weekly) | AUC-PR | ECE (lower=better) |
|---|---:|---:|---:|---:|
| Official Baseline (9-feature LogReg) | `0.3069` | `43.8%` | `0.1243` | `0.0590` |
| **CatBoost (95 features)** | **`0.3839`** | **`56.3%`** | `0.1695` | `0.0545` |
| **LightGBM (95 features)** | **`0.3824`** | **`56.7%`** | `0.1468` | **`0.0516`** |
| **Improved LogReg (95 features)** | **`0.3665`** | `54.2%` | **`0.1774`** | `0.0606` |
| Random Forest | `0.3738` | `56.2%` | `0.1683` | `0.0591` |
| HistGradientBoosting | `0.3595` | `53.0%` | `0.1446` | `0.0552` |
| XGBoost | `0.3575` | `55.0%` | `0.1516` | `0.0615` |

**Plain-English takeaway:** Our top models catch **~56–57%** of each week's unplanned readmissions within the 50-call budget (up from **43.8%** for the baseline).

---

## 4. Key Discoveries & Current Limitations
- **Why `class_weight="balanced"` failed:** It artificially inflates predicted probabilities, wrecking calibration (`ECE` jumped from `0.05` to `0.21–0.35`). We rejected it.
- **Why calibration needs Phase 2 work:** Training data has `11.1%` unplanned readmissions (because sicker patients appear multiple times), while test-like index stays have `5.6%–7.4%`. That base-rate gap causes models to slightly over-predict probabilities (`ECE ~0.052`). In Phase 2, we will recalibrate on an index-stay sample.
- **What drives risk (SHAP):** Primary diagnosis (`primary_dx_cat3`), follow-up status (`followup_scheduled`), albumin/potassium/sodium/Hb/WBC/creatinine labs, age, and leaving against medical advice (`LAMA/DAMA`).
- **Protected Holdout:** We locked away 2,848 recent encounters (`2025-03-03` to `2025-06-01`) and have **not** touched them yet—they will give us an honest final check in Phase 2.
