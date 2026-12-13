# Final Requirements Matrix — ZENITH'26 HC-03

| Requirement | Implementation | Verification | Status |
|---|---|---|---|
| Calibrated 30-day unplanned readmission risk | `h3_prod_v1.0.0` + index-prior calibration | `submission/H3_predictions.csv` (`5,486` rows, `0.0` diff) | Complete |
| Weekly 50-patient prioritization | `prioritization.py` (operational + official) | 26-week audit + `test_phase6.py` | Complete |
| Patient-level explanations | TreeSHAP log-odds + observed facts | `PatientIntelligenceDrawer.tsx` + `test_phase3.py` | Complete |
| Clinician-reviewed interventions & safety | `interventions.py`, `safety.py` | `27/27` pharmacist deferral + `test_phase3.py` | Complete |
| 1-page Monday morning call list (PDF/CSV) | `call_list.py` + `/exports/*` | Verified 1-page 50-row PDF + CSV | Complete |
| Fairness audit (age, sex, payer) | `impact_and_fairness.py` | `test_phase6.py` + `FairnessPage.tsx` | Complete |
| Scenario-based impact estimation | `estimate_scenario_impact` | Edge cases (`0` contact/RRR/empty) + `ImpactPage.tsx` | Complete |
| Offline local app & RBAC | FastAPI + SQLite + React/Vite | Playwright 12/12 + network-isolated verification | Complete |
| Official Git & submission compliance | `README.md`, `.gitignore`, `submission/`, `FULL_CODE/` | `git` initialized + fresh-clone + preflight | Complete |
