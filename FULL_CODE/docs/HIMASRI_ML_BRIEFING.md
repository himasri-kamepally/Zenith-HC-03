# ML & Data Science Briefing — Himasri

## Role & Ownership
- Data quality audit, leakage prevention, 95-feature engineering pipeline, 7-model benchmarking, index-prior calibration, TreeSHAP explanations, and reproducibility.

## Key Numbers & Methodology
- **Datasets:** `20,044` synthetic training encounters, `5,486` test encounters (`test.csv`).
- **Data Quality:** Conservative ICD-10 normalization (`icd10_reference.csv`), lab unit-error flags (`creatinine` 20–35 ambiguous range treated as missing), and HIGH-confidence same-stay duplicate detection (`deduplication.py`).
- **Validation & Calibration:** Training prevalence (~13.51%) vs index-stay dev/holdout prevalence (~5.6–7.4%) caused prior-probability shift. Index-prior intercept recalibration reduced locked holdout ECE to `0.014651` while preserving ranking (`AUC-PR: 0.228145`, `Recall@50: 0.575924`, `ROC-AUC: 0.778105`, `Primary: 0.492326` vs baseline `0.404629`).
- **Honest Limitation:** Locked holdout is semi-independent; hidden test score is unknown.
