# Requirements Compliance Matrix — ZENITH'26 HC-03

| Requirement | Implementation | Evidence / Verification | Status |
|---|---|---|---|
| Predict unplanned 30-day readmission | `h3_prod_v1.0.0` (`engine.py`) | `submission/H3_predictions.csv` (`5,486` rows, `0.0` diff) | Implemented & Verified |
| Calibrated probabilities | Index-prior intercept calibration | Locked ECE `0.014651`, `min=0.00312`, `max=0.674113` | Implemented & Verified |
| 50-patient weekly prioritization | `prioritization.py` | All 26 test weeks audited (`<=50` unique entities) | Implemented & Verified |
| Patient-level explanations | TreeSHAP + observed facts (`patient_intelligence.py`) | Patient Drawer + `test_phase3.py` | Implemented & Verified |
| Clinician-reviewed interventions | `interventions.py` + `workflow` | Literature-informed rules; pharmacist deferral verified (`27/27`) | Implemented & Verified |
| 1-page Monday morning call list | `call_list.py` + `/exports/*/pdf` | Verified 1-page 50-row landscape PDF + CSV export | Implemented & Verified |
| Fairness audit (age, sex, payer) | `impact_and_fairness.py` + Fairness Observatory | `test_phase6.py` proves allocation recall recalculation | Implemented & Verified |
| Scenario-based impact estimation | `estimate_scenario_impact` | Zero/empty edge cases & `422` validation verified | Implemented & Verified |
| Offline operation & RBAC | FastAPI + React/Vite (`frontend/dist`) | Playwright 12/12 screens, `0` errors, RBAC matrix verified | Implemented & Verified |
| Official Git clone submission | `README.md`, `.gitignore`, `submission/`, `FULL_CODE/` | `submission_preflight.py` passed; **pending `git init`** | Partial (Git init needed) |
