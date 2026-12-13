# 3-Minute Jury Demonstration Script — ZENITH'26 HC-03

**Core Narrative:** Chandrapuri District Hospital has two nurses and one pharmacist who can contact only **50 discharged patients per week**. We predict unplanned 30-day readmission risk, explain why each patient is at risk, recommend clinician-reviewed interventions, and manage the weekly outreach workflow offline.

## 0:00–0:25 — Problem & Resource Constraint
- **Open:** Operations Overview (`/`).
- **Say:** "Chandrapuri District Hospital discharges over 200 patients a week (`5,486` test stays across `26` weeks), but our 2 nurses and 1 pharmacist can only reach `50` unique patients per week. Our goal is to turn calibrated readmission risk into an actionable Monday morning care-coordination list."

## 0:25–0:55 — Technical Credibility (Model Laboratory)
- **Navigate:** Model Laboratory (`/model-lab`).
- **Say:** "We benchmarked seven model families (`Logistic Regression`, `HistGradientBoosting`, `Random Forest`, `CatBoost`, `LightGBM`, `XGBoost`) across strict patient-separated temporal splits and 95 discharge-time features. Our frozen `CatBoostClassifier` (`h3_prod_v1.0.0`, SHA-256 `0684f7f5...`) achieved `0.492326` primary score on the semi-independent locked holdout versus `0.404629` for the official baseline, with `0.014651` ECE after index-prior calibration."
- **Action:** Run the **Live Synthetic Prediction Playground** (`Run Real Model Inference`), adjust Age/Meds/Prior Admits, and show the live offline CatBoost prediction updating immediately.

## 0:55–1:35 — Monday Morning Call List
- **Navigate:** Monday Call List (`/call-list`).
- **Say:** "Every Monday morning, care coordinators generate the operational 50-patient list. Unlike raw encounter ranking, operational mode collapses HIGH-confidence duplicate registrations into a single outreach slot (`4` collapsed in week `2025-11-24`) so staff never waste a call slot, while keeping a 15-patient waitlist and one-page PDF/CSV export."

## 1:35–2:10 — Patient Intelligence & Clinical Action
- **Action:** Click patient #1 (`IPD-6DJK3MO2`, `56.3%` calibrated risk) to open the Patient Intelligence Drawer.
- **Say:** "Here are the observed patient facts, TreeSHAP log-odds risk contributors (clearly separated from causal claims), missing-lab warnings, and literature-informed intervention recommendations requiring clinician review. Staff can approve, assign, or record simulated outreach with a hash-chained audit trail."

## 2:10–2:35 — Responsible AI & Safety
- **Navigate:** Fairness Observatory (`/fairness`).
- **Say:** "We audit calibration and recall across age bands, sex, and payer groups without altering official risk probabilities. Clinical safety warnings remain visible regardless of risk rank, and pharmacist unavailability safely defers medication reconciliation rather than reassigning it to nurses."

## 2:35–3:00 — Scenario Impact & Adaptability
- **Navigate:** Impact Simulator (`/impact`).
- **Say:** "Under conservative, moderate, or optimistic assumptions, we estimate readmissions potentially averted without double-counting multi-intervention patients—and capacity or staff assumptions can be adjusted live for changing hospital constraints."
