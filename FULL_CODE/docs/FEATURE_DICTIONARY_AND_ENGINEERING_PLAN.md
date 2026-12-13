# ZENITH'26 HC-03 — Feature Dictionary & Phase 1 Feature Engineering Plan

---

## 1. Raw Feature Dictionary & Cleaning Strategy

| Column | Type | Available at Discharge? | Missingness (Train / Test) | Cleaning & Normalization Strategy |
|---|---|---|---|---|
| `encounter_id` | string | Yes (ID only) | 0% / 0% | **Exclude from features.** Strip/uppercase for submission alignment only. |
| `patient_id` | string | Yes (ID only) | 0% / 0% | **Exclude from features.** Used only for grouping + deduplication into `entity_patient_id`. |
| `admit_date` | date | Yes | 0% / 0% | Parse to datetime; derive LOS check and admit day-of-week. Exclude raw date string. |
| `discharge_date` | date | Yes | 0% / 0% | Parse to datetime; derive `discharge_dayofweek` and `discharge_week_start` (for weekly top-50). Exclude raw date to prevent temporal overfitting. |
| `age` | int (18–99) | Yes | 0% / 0% | Keep numeric + `age_is_multiple_of_5` flag. Audit fairness across `<40`, `40-59`, `60-74`, `75+`. |
| `sex` | string (`M`/`F`) | Yes | 0% / 0% | One-hot / categorical. Audit fairness; test ablation with/without protected attribute. |
| `payer_type` | string (5 levels) | Yes | 0% / 0% | Categorical. Audit fairness across PM-JAY, Self-pay, CGHS/ESIS, Private, Employer. |
| `admission_type` | string (2 levels) | Yes | 0% / 0% | Binary (`Emergency` vs `Elective`). Emergency rate 14.20% vs Elective 4.19%. |
| `department` | string (8 levels) | Yes | 0% / 0% | Categorical. Strong clinical stratification (Nephrology 25.6% vs OB/GYN 1.95%). |
| `primary_dx_code` | string | Yes | 0% / 0% | Normalize via `ICD10Normalizer` → `primary_dx_norm`, `primary_dx_cat3`, `primary_dx_chapter`, `primary_dx_quality_flag`. |
| `primary_dx_desc` | string | Yes | 2.93% / 3.04% | Used for abbreviation disambiguation (`LSCS` elective vs emergency) + missingness flag. |
| `secondary_dx_codes` | string (`;` sep) | Yes | 21.98% / 23.04% | Normalize each code via `ICD10Normalizer` → comorbidity flags & chapter counts. |
| `n_secondary_dx` | int | Yes | 0% / 0% | Keep numeric (validated 0 mismatches against `secondary_dx_codes`). |
| `procedures` | string (`;` sep) | Yes | 29.74% / 31.59% | Parse procedure count, missingness flag, and high-risk procedure indicators (dialysis, transfusion, ventilation, ICU, surgery). |
| `length_of_stay_days` | int (>=1) | Yes | 0% / 0% | Keep numeric + log1p transform for linear models. |
| `prior_admissions_6m` | int | Yes | 0% / 0% | Keep numeric + ratio/delta with `prior_admissions_12m`. |
| `prior_admissions_12m` | int | Yes | 0% / 0% | Keep numeric. |
| `prior_ed_visits_12m` | int | Yes | 0% / 0% | Keep numeric. |
| `days_since_last_discharge` | float | Yes | 47.09% / 41.56% | Keep `is_missing` flag (strongest missingness signal: 8.43% vs 18.03%) + bucketed recency (`<=30d`, `31-90d`, `91-180d`, `>180d`, `NONE`) to mitigate longitudinal lookback shift (`PSI=0.1852`). |
| `discharge_disposition` | string (5 levels) | Yes | 0% / 0% | Categorical (`LAMA / DAMA` has 34.60% unplanned rate!). |
| `n_discharge_medications` | int | Yes | 0% / 0% | Keep numeric + polypharmacy thresholds (`>=5`, `>=8`, `>=10` meds). |
| `followup_scheduled` | string (`Y`/`N`/blank) | Yes | 30.80% / 30.24% | Explicit 3-level categorical (`Y`, `N`, `UNKNOWN`) + `is_missing` flag. |
| `hb_g_dl` | float | Yes | 3.13% / 3.59% | Unit-clean (`>30` ÷ 10), add `hb_is_missing`, `hb_unit_error_flag`, anaemia severity (`<8`, `<10`). |
| `creatinine_mg_dl` | float | Yes | 5.09% / 5.60% | Unit-clean (`>25` ÷ 88.4), add `creatinine_is_missing`, renal dysfunction (`>1.5`, `>3.0`). |
| `sodium_mmol_l` | float | Yes | 6.79% / 7.11% | Unit-clean (`<25` × 10), add `sodium_is_missing`, hyponatraemia (`<135`), hypernatraemia (`>145`). |
| `potassium_mmol_l` | float | Yes | 7.03% / 7.27% | Unit-clean (`>15` ÷ 10), add `potassium_is_missing`, hypo/hyperkalaemia flags (`<3.5`, `>5.0`). |
| `albumin_g_dl` | float | Yes | 20.72% / 21.51% | Keep clean values, add `albumin_is_missing` (-5.72% risk diff), hypoalbuminaemia (`<3.0`, `<2.5`). |
| `hba1c_pct` | float | Yes | 64.14% / 64.51% | Unit-clean (`>25` IFCC→NGSP), add `hba1c_is_missing`, poor glycaemic control (`>=8.0`, `>=10.0`). |
| `wbc_10e9_l` | float | Yes | 2.98% / 3.19% | Unit-clean (`>200` ÷ 1000), add `wbc_is_missing`, leukopenia/leukocytosis (`<4.0`, `>11.0`, `>15.0`). |
| `readmitted_30d`, `readmission_type`, `unplanned_30d` | labels | **NO (Post-discharge)** | — | **Target / Leakage.** Only `unplanned_30d` is used as training target `y`. |

---

## 2. Proposed Phase 1 Feature Groups (Clinically Defensible)

1. **Demographics & Equity Audit:** `age`, `age_band`, `age_is_multiple_of_5`, `sex`, `payer_type`.
   - *Fairness risk:* `sex` (M: 17.96% vs F: 10.42%) and `age` (75+: 25.7% vs <40: 5.7%) strongly affect risk, while `payer_type` may reflect socioeconomic/access barriers. In Phase 1, we will run **explicit ablation** (with vs without `sex` and `payer_type`) and inspect subgroup Recall@50 and ECE in `evaluate.py`.
2. **Historical Utilization & Recency:** `prior_admissions_6m`, `prior_admissions_12m`, `prior_ed_visits_12m`, `total_prior_visits_12m`, `recent_readmission_30d_flag` (`days_since_last_discharge <= 30`), `days_since_last_discharge_bucket`.
   - *Risk:* `days_since_last_discharge` has a `PSI = 0.1852` shift between train and test; bucketing and capping at 365 days prevents tree splits from relying on >365-day artifacts.
3. **Index Stay Acuity & Disposition:** `admission_type`, `department`, `length_of_stay_days`, `discharge_disposition`, `followup_scheduled_clean`, `is_lama_dama`.
4. **Normalized ICD-10 & Comorbidity Burden:** `primary_dx_cat3`, `primary_dx_chapter`, `is_planned_chemo_or_dialysis` (`Z51.1`, `Z49.0`, `Z99.2` — high `planned` rate, low `unplanned` rate), `n_secondary_dx`, comorbidity flags (Heart Failure `I50`, CKD `N18`, COPD `J44`, Diabetes `E11`, Liver Cirrhosis `K74`, Sepsis `A41`, Stroke `I63/I64`).
5. **Procedures & Medication Burden:** `n_procedures`, `n_discharge_medications`, `polypharmacy_flag` (`>=8`), `high_polypharmacy_flag` (`>=10`).
6. **Cleaned Labs & Missingness Indicators:** Unit-normalized labs + `*_is_missing` + clinically meaningful abnormality counts (`n_abnormal_labs`, `n_labs_ordered`).
7. **Clinically Meaningful Interactions:**
   - `polypharmacy_x_no_followup`: high medication count (`>=8`) combined with `followup_scheduled == N` (direct target for pharmacist call!).
   - `lama_x_prior_admit`: LAMA/DAMA discharge with prior admissions.
   - `hf_or_ckd_x_electrolyte_abnormality`: Heart failure / CKD with abnormal K+, Na+, or creatinine.
   - `elderly_x_polypharmacy`: `age >= 65` × `n_discharge_medications`.
