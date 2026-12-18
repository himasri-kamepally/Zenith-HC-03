# ZENITH'26 HC-03 — Predicting 30-Day Unplanned Readmission & Care Coordination Platform

**Problem Statement:** HC-03 (H3) — *Predicting the 30-Day Readmission, And Doing Something About It*  
**Clinical Context:** Fictional **Chandrapuri District Hospital** (`2` ward nurses, `1` pharmacist, **50 patient outreach slots/week**).  
**Synthetic Data & Scope Notice:** Uses official synthetic competition data exclusively (`20,044` train stays; `5,486` test index stays). This software is a clinician-assisting hackathon prototype—not clinically validated or approved for real patient diagnosis, prescribing, or emergency triage.

---

## 1. Architecture Overview

| Layer | Modules (`FULL_CODE/`) | Purpose |
|---|---|---|
| **Ingestion & Cleaning** | `src/h3_readmission/preprocessing.py`, `icd10.py`, `deduplication.py` | Normalizes noisy ICD-10 codes, flags/corrects lab unit slips, isolates ambiguous creatinine (`20-35`), detects HIGH-confidence same-stay duplicate registrations. |
| **Data Onboarding & Formatting** | `src/h3_readmission/onboarding.py`, `/api/v1/onboarding/*`, `/api/v1/integrations/discharges` | Guided individual discharge registration, bulk CSV & Excel (`.xlsx`) upload with synonym auto-mapping, manual overrides, validation error report CSVs, and documented HIS/EHR REST API. |
| **Feature Pipeline** | `src/h3_readmission/features.py` | Builds `95` strictly discharge-time features across utilization, comorbidity flags, procedures, admission/discharge, labs (with informative missingness), demographics, and interactions. |
| **Calibrated ML Engine** | `src/h3_readmission/engine.py`, `phase2_calibration.py`, `phase2_finalize.py` | `CatBoostClassifier` (`h3_prod_v1.1.0`, depth `4`, `700` trees, lr `0.03`, L2 `10`) + 5-fold patient-disjoint **first-stay OOF Platt calibration** (`first_stay_oof_platt`), plus HIGH-confidence duplicate risk harmonization. |
| **Explainability & Call List** | `src/h3_readmission/patient_intelligence.py`, `prioritization.py`, `call_list.py` | Batch TreeSHAP log-odds attributions translated into nurse-actionable English with original discharge values; separates recorded clinical facts from non-causal statistical drivers across UI, CSV, and 1-page PDF exports. |
| **Workload & Safety Guardrails** | `configs/cds_config.yaml`, `interventions.py`, `safety.py`, `workflow.py` | Enforces weekly 50-patient outreach cap, per-nurse (`22`/wk) and per-pharmacist (`15`/wk) limits, never reassigns pharmacist tasks to nurses (`DEFERRED-PHARMACIST*`), requires human approval, and logs SHA-256 hash-chained audit events. |
| **Fairness & Scenario Impact** | `src/h3_readmission/impact_and_fairness.py`, `phase2_fairness_and_stress.py` | Audits age bands, sex, and payer groups out-of-sample; compares allocation mitigations (`floor5_u40`, `floor8_u40`, `proportional_age_quotas`); calculates transparent scenario impact without double-counting. |
| **Hospital Web Workbench & Cloud** | `src/h3_readmission/api/`, `frontend/`, `FULL_CODE/Dockerfile` | FastAPI v1.1.0 (`PBKDF2-SHA256` password auth, HMAC JWT RBAC, SQLite persistence, AWS App Runner/ECS Docker & env support) + React 19 / TypeScript / Tailwind v4 / Recharts light-mode clinical workbench (`Add patients`, 8-step Care Journey, Hardware Monitor). |
| **Wearable & Agent Extension** | `src/h3_readmission/wearables/`, `patient_app/` | Toggleable via `H3_ENABLE_WEARABLES=1` (core HC-03 works identically at `=0`). Native Kotlin Android patient app (Fire-Boltt `FB BSW052` BLE + Health Connect), isolated `hardware_test` live monitor (`GET /api/v1/wearables/diagnostics`), separate operational recovery priority indicator, and deterministic 13-tool orchestrator with staff-aware replanning. |

---

## 2. Calibration Finding & Model Selection (`h3_prod_v1.0.0` -> `h3_prod_v1.1.0`)

- **Root Cause Identified:** Training data (`train.csv`, `13.51%` unplanned 30d) contains repeat stays of the same patient, where readmission stays become subsequent rows. Sampling a **random stay** per patient inside a closed window over-selects terminal non-readmitting stays (`5.7–7.6%`), previously pulling `h3_prod_v1.0.0` (`mean_pred = 0.0632`) down by ~2x relative to the organizer README's `~0.12` prevalence and test covariates (`baseline E[p] = 0.1309`).
- **Evidence-Based Replacement (`h3_prod_v1.1.0`):** On the unbiased patient-disjoint **26-week test-scale first-stay validation cohort** (`n=5,474`, `observed prevalence=0.1182`), switching to 5-fold grouped OOF Platt calibration on earliest stay per entity (`first_stay_oof_platt`) raised:
  - **Primary Score:** `0.424559` (`v1.0.0`) -> **`0.515330`** (`v1.1.0`) vs `0.445503` (official baseline)
  - **10-Bin ECE:** `0.056549` (`v1.0.0`) -> **`0.011163`** (`v1.1.0`, **-80.3%**)
  - **Brier Score:** `0.097927` -> **`0.093253`** (`cal_intercept: -0.0145`, `cal_slope: 0.9664`)
  - **Official Submission (`submission/H3_predictions.csv`):** `5,486` rows, `mean = 0.12431`, `median = 0.084965`, `min = 0.007364`, `max = 0.82393`.
- *(Hidden test labels remain unseen; sensitivity across plausible prevalences `0.065–0.135` is documented in `FULL_CODE/reports/phase2_calibration.json`.)*

---

## 3. Setup, Reproducibility & Verification Commands

### Prerequisites
- Python 3.11+ (tested on 3.14) and Node.js 20+
- Official organizer pack placed at `H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk/` (git-ignored)

### Setup
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r FULL_CODE\requirements-lock.txt

cd FULL_CODE\frontend
npm ci
npm run build
cd ..\..
```

### Reconstruct Production Model & Submission CSV
```powershell
$env:PYTHONPATH = "FULL_CODE\src"
.\.venv\Scripts\python.exe -m h3_readmission.phase2_finalize
```

### Run Offline Demonstration
- **Local interactive demo (enables loopback demo role switcher via `H3_LOCAL_DEMO_MODE=1`):**
  ```powershell
  FULL_CODE\launch_demo.bat
  ```
- **Hardened API server (password strictly required on `/api/v1/auth/login` for all accounts including `admin`):**
  ```powershell
  $env:PYTHONPATH = "FULL_CODE\src"
  .\.venv\Scripts\python.exe -m uvicorn h3_readmission.api.app:create_app --factory --host 127.0.0.1 --port 8011
  ```
  Demo credentials (local prototype only): `coordinator` / `coord-demo-26`, `nurse1` / `nurse-demo-26`, `pharmacist1` / `pharm-demo-26`, `reviewer` / `review-demo-26`, `admin` / `admin-demo-26`.

### Complete Test, Evaluation & Preflight Suite
```powershell
# Full backend, ML, security, explainability, workload & agent tests
.\.venv\Scripts\python.exe -m pytest FULL_CODE\tests -v

# Calibration, fairness/stress, impact/call-list, and production verification gate
$env:PYTHONPATH = "FULL_CODE\src"
.\.venv\Scripts\python.exe -m h3_readmission.phase3_verify_gate
.\.venv\Scripts\python.exe -m h3_readmission.phase2_fairness_and_stress
.\.venv\Scripts\python.exe -m h3_readmission.impact_and_fairness

# Frontend typecheck, unit tests & production build
cd FULL_CODE\frontend ; npx tsc --noEmit ; npm run test ; npm run build ; cd ..\..

# Android unit tests & debug APK
cd FULL_CODE\patient_app ; .\gradlew.bat testDebugUnitTest assembleDebug ; cd ..\..

# Official evaluator format check & submission preflight
python H3_30Day_Readmission_Risk\H3_30Day_Readmission_Risk\evaluate.py --submission submission\H3_predictions.csv --truth H3_30Day_Readmission_Risk\H3_30Day_Readmission_Risk\data\train_labels.csv --out FULL_CODE\reports\format_check.json
.\.venv\Scripts\python.exe FULL_CODE\scripts\submission_preflight.py
```

---

## 4. Key Documentation
- **Traceability Matrix:** [`FULL_CODE/docs/REQUIREMENTS_TRACEABILITY_MATRIX.md`](FULL_CODE/docs/REQUIREMENTS_TRACEABILITY_MATRIX.md)
- **Competition Preparation & Strategy Pack:** `FULL_CODE/docs/competition_pack/` (`FINAL_COMPETITION_READINESS_REPORT.md`, `FINAL_MODEL_EVIDENCE_AND_REPRODUCIBILITY.md`, `AGENTIC_AND_WEARABLE_ARCHITECTURE.md`, `CLINICAL_SAFETY_FAIRNESS_AND_IMPACT.md`, `JURY_QA_AND_MOCK_SIMULATION.md`, `PRESENTATION_AND_LIVE_DEMO_PLAYBOOK.md`, teammate briefings)
- **Hardware Compatibility & Third-Party Licensing:** [`FULL_CODE/docs/DEVICE_COMPATIBILITY_AND_LICENSING.md`](FULL_CODE/docs/DEVICE_COMPATIBILITY_AND_LICENSING.md)
- **Troubleshooting:** [`FULL_CODE/docs/TROUBLESHOOTING_GUIDE.md`](FULL_CODE/docs/TROUBLESHOOTING_GUIDE.md)
