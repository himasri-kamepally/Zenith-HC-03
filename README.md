# ZENITH'26 HC-03: Predicting 30-Day Unplanned Readmission — And Doing Something About It

A clinical decision-support and readmission risk prediction system for **Chandrapuri District Hospital**, built for **ZENITH'26 (Track 1: HC-03)**. Designed to predict calibrated 30-day unplanned readmission probabilities (`unplanned_30d`) at discharge, prioritize the care-coordination team's **50 calls/week** capacity, explain individual risk drivers, and audit fairness across age, sex, and payer groups—running **100% locally and offline**.

---

## Project Structure

```
.
├── README.md                                  # Project overview, setup, and reproduction guide
├── .gitignore                                 # Excludes data/, models/, .venv/, node_modules/, .env
├── submission/
│   └── H3_predictions.csv                     # Validated test predictions (5,486 rows)
├── FULL_CODE/                                 # All implementation code, configs, reports, tests
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── configs/phase0_config.yaml
│   ├── docs/
│   │   ├── DATA_AUDIT_AND_QUALITY_REPORT.md
│   │   ├── FEATURE_DICTIONARY_AND_ENGINEERING_PLAN.md
│   │   ├── LEAKAGE_REGISTER_AND_VALIDATION_STRATEGY.md
│   │   └── REQUIREMENTS_TRACEABILITY_AND_DECISIONS.md
│   ├── reports/
│   │   ├── data_audit_summary.json
│   │   ├── baseline_reproduction.json
│   │   ├── validation_splits_summary.json
│   │   └── figures/                           # EDA & data quality visualizations
│   ├── scripts/
│   │   └── run_phase0.py                      # Reproducible Phase 0 runner
│   ├── src/h3_readmission/                    # Modular Python package
│   └── tests/
│       └── test_phase0.py                     # Automated data, leakage & format tests
└── H3_30Day_Readmission_Risk/                 # Original organizer pack (datasets & evaluate.py untouched)
```

---

## Setup & Local Reproduction

### 1. Data Placement
Place the official organizer pack under `H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk/` (containing `data/train.csv`, `data/train_labels.csv`, `data/test.csv`, `data/icd10_reference.csv`, `evaluate.py`, and `baseline/baseline.py`). Datasets are excluded from Git via `.gitignore`.

### 2. Python Environment
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r FULL_CODE/requirements.txt
```

### 3. Run Phase 0–3 Pipelines & Automated Tests
```powershell
$env:PYTHONPATH = "FULL_CODE/src"
.\.venv\Scripts\python.exe FULL_CODE/scripts/run_phase0.py
.\.venv\Scripts\python.exe -m h3_readmission.phase3_verify_gate
.\.venv\Scripts\python.exe -m h3_readmission.impact_and_fairness
.\.venv\Scripts\python.exe -m pytest FULL_CODE/tests -v
```

### 4. One-Command Offline Application Launch (Backend + Frontend)
```powershell
# First-time frontend build (requires Node 20+):
cd FULL_CODE/frontend; npm install; npm run build; cd ../..

# Launch same-origin offline app (default http://127.0.0.1:8000; set H3_PORT=8010 if 8000 is busy):
$env:PYTHONPATH = "FULL_CODE/src"
.\.venv\Scripts\python.exe FULL_CODE/scripts/launch_app.py
```

### 5. Production Offline Inference & Explanation Example
```python
from pathlib import Path
from h3_readmission.engine import ProductionReadmissionEngine

engine = ProductionReadmissionEngine.load(Path("models/production"))
# engine.predict_single(patient_dict) / engine.predict_batch(df) / engine.explain_patient(patient_dict)
```

### 4. Verify Official Submission Format
```powershell
cd H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk
..\..\.venv\Scripts\python.exe evaluate.py --submission ..\..\submission\H3_predictions.csv --truth data/train_labels.csv --out check.json
```

---

## Phase 0 Key Benchmarks (Official Baseline Reproduced)

| Evaluation Regime | Primary Score | AUC-PR | Recall@50 (Weekly) | ECE (10-Bin) | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| Grouped 5-Fold OOF (`n=20,044`) | `0.444042` | `0.288035` | `0.400736` | `0.015733` | `0.724907` |
| Organizer Test-Like Temporal Val (`n=5,610`) | `0.380277` | `0.158945` | `0.467554` | `0.035161` | `0.702272` |
