# ZENITH'26 HC-03 — Predicting 30-Day Readmission & Care Coordination Workbench

**Problem Statement:** HC-03 (H3): *Predicting the 30-Day Readmission — And Doing Something About It*  
**Clinical Context:** Fictional **Chandrapuri District Hospital** (two nurses and one pharmacist; weekly outreach capacity of **50 discharged patients per week**).  
**Prototype & Data Notice:** All data is official synthetic competition data. This software is a hackathon clinical decision-support prototype and has **not** undergone clinical regulatory approval or real hospital deployment.

---

## 1. Solution Overview & Architecture

1. **Data & Feature Pipeline (`FULL_CODE/src/h3_readmission/`):**
   - `20,044` labeled synthetic training encounters; `5,486` test encounters (`test.csv`).
   - Conservative ICD-10 normalization (`icd10.py`), lab unit-error flagging (`preprocessing.py`), and HIGH-confidence same-stay duplicate detection (`deduplication.py`).
   - `95` strictly discharge-time features (`features.py`) with zero post-discharge or target leakage.
2. **ML & Calibration Engine (`engine.py`, `phase2_finalize.py`):**
   - Benchmarked 7 model families across strict patient-separated temporal splits.
   - Selected **`CatBoostClassifier`** (`h3_prod_v1.0.0`, depth `4`, L2 leaf reg `10`, lr `0.03`, `700` iterations) with **index-prior intercept calibration** and **HIGH-confidence duplicate score harmonization**.
   - **Locked Holdout Metrics (semi-independent due to Phase 1 aggregate exposure):**
     - Official Baseline Primary Score: `0.404629`
     - Production Model Primary Score: **`0.492326`** (`AUC-PR: 0.228145`, `Recall@50: 0.575924`, `ECE: 0.014651`, `ROC-AUC: 0.778105`, `Brier: 0.064579`)
   - Hidden test score is unknown.
3. **Clinical Decision Support & Workflow (`prioritization.py`, `interventions.py`, `safety.py`, `impact_and_fairness.py`):**
   - **Dual Ranking Modes:** Official encounter-based top-50 vs Operational unique-patient top-50 (collapsing HIGH-confidence duplicates).
   - **Patient Explanations:** Raw log-odds TreeSHAP contributions paired with observed clinical facts and missing-information warnings (never causal claims).
   - **Clinician-Reviewed Interventions & Safety:** Literature-informed rules; pharmacist unavailability safely defers medication reconciliation (`DEFERRED-PHARMACIST`) rather than reassigning to nurses.
   - **Fairness & Scenario Impact:** Subgroup calibration/recall audited across age bands, sex, and payer; transparent scenario-based averted readmissions (`sum(risk) × P(contact) × assumed_RRR`).
4. **Local Application (`api/` & `frontend/`) & Wearable Ecosystem (`wearables/`, `patient_app/`):**
   - FastAPI backend + SQLite persistence (`CareAppDB`) with SHA-256 hash-chained audit logs + React/TypeScript/Vite hospital workbench (Monday morning 1-page PDF/CSV exports, interactive Model Laboratory, Recovery Monitoring, Agent Activity).
   - **Wearable & Agentic Extension (Modular & Toggleable):** Native Kotlin Android patient app (`FULL_CODE/patient_app/`, verified with Fire-Boltt `FB BSW052` BLE + Health Connect permissions), longitudinal recovery analytics (`Policy v1.0.0`), and offline deterministic 13-tool orchestrator supporting staff-aware replanning (`DEFERRED-PHARMACIST`) and capacity-checked worklist approval (`<= 50/week`).
   - **Core Resilience Flag:** Set `$env:H3_ENABLE_WEARABLES="0"` to run the core HC-03 platform independently without wearable routes.
   - **100% Offline Operation:** Zero external AI APIs or internet calls required after installation.

---

## 2. Installation & Reproducibility (Portable Paths)

### Prerequisites
- Python 3.14+ (or compatible Python 3.11+)
- Node.js 20+ and npm
- Official organizer resource pack extracted locally at `H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk/` (containing `data/`, `evaluate.py`, etc. — excluded from Git and the submission ZIP per organizer rules)

### Step 1: Python Environment
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r FULL_CODE\requirements-lock.txt
```

### Step 2: Frontend Production Build
```powershell
cd FULL_CODE\frontend
npm ci
npm run build
cd ..\..
```

### Step 3: Reconstruct Production Model & Regenerate `submission/H3_predictions.csv`
```powershell
$env:PYTHONPATH = "FULL_CODE\src"
.\.venv\Scripts\python.exe -m h3_readmission.phase2_finalize
```

### Step 4: Launch Offline Demonstration
- **One-Command Windows Launcher:** Double-click or run `FULL_CODE\launch_demo.bat`
- **Manual Fallback:**
  ```powershell
  $env:PYTHONPATH = "FULL_CODE\src"
  $env:H3_PORT = "8011"
  .\.venv\Scripts\python.exe -m uvicorn h3_readmission.api.app:create_app --factory --host 127.0.0.1 --port 8011
  ```
  Open `http://127.0.0.1:8011`. Demo accounts (prototype only): `coordinator` / `coord-demo-26`, `nurse1` / `nurse-demo-26`, `pharmacist1` / `pharm-demo-26`, `reviewer` / `review-demo-26`, `admin` / `admin-demo-26`.

---

## 3. Automated Testing, Deterministic Smoke Test & Submission Preflight

```powershell
# Backend & ML regression suite (40 tests: 35 core HC-03 + 5 wearable/agent/scope tests)
.\.venv\Scripts\python.exe -m pytest FULL_CODE\tests -v

# Fast core + wearable deterministic smoke test (~35s)
.\.venv\Scripts\python.exe -m pytest FULL_CODE\tests\test_wearables_and_agent.py -v

# Frontend unit tests (4 tests) & production bundle build
cd FULL_CODE\frontend ; npm run test ; npm run build ; cd ..\..

# Android unit tests (4 tests) & debug APK assembly
cd FULL_CODE\patient_app ; .\gradlew.bat testDebugUnitTest assembleDebug ; cd ..\..

# Submission preflight & clean-room check
$env:PYTHONPATH = "FULL_CODE\src"
.\.venv\Scripts\python.exe FULL_CODE\scripts\submission_preflight.py
```

---

## 4. Repository, Docs & Submission Structure
- `README.md` — Project overview and reproducible instructions
- `.gitignore` — Excludes `H3_30Day_Readmission_Risk/`, `data/`, `models/`, `.env`, `.venv/`, `node_modules/`, `FULL_CODE/frontend/dist/`, `.gradle/`, `.kotlin/`, `*.db`, and temp artifacts while preserving `submission/H3_predictions.csv`
- `submission/H3_predictions.csv` — Final `5,486`-row test predictions (`encounter_id`, `risk_score`)
- `FULL_CODE/` — Source code (`src/h3_readmission/`, `src/h3_readmission/wearables/`), configs, frontend (`frontend/`), Android app (`patient_app/`), scripts, tests, and documentation (`docs/`, `docs/competition_pack/`)

---

## 5. Limitations & Troubleshooting
- **Limitations:** Synthetic dataset; prototype local auth (not hospital SSO/HIPAA certified); locked holdout is semi-independent; literature-informed CDS rules require independent clinician validation.
- **Troubleshooting:** See `FULL_CODE/docs/TROUBLESHOOTING_GUIDE.md` (handles occupied port 8000 via `H3_PORT` or auto-fallback, missing model reconstruction, and missing `dist/index.html`).
