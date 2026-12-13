# Jury Demo Rehearsal Guide — ZENITH'26 HC-03

1. **Launch Offline App (avoiding port 8000 if occupied):**
   ```powershell
   $env:PYTHONPATH="FULL_CODE\src"
   $env:H3_PORT="8011"
   .venv\Scripts\python.exe -m uvicorn h3_readmission.api.app:create_app --factory --host 127.0.0.1 --port 8011
   ```
   Open `http://127.0.0.1:8011`.
2. **2-Minute Core Clinical Flow:**
   - **Login (`/login`):** Select `Maya (Care Coordinator)` (`coordinator` / `coord-demo-26`).
   - **Monday Call List (`/call-list`):** Show the 50-patient weekly operational worklist (`HIGH duplicates collapsed: 4`), toggle `Waitlist (15)`, and demonstrate `1-Page PDF` & `CSV` export.
   - **Patient Intelligence Drawer:** Click row #1 (`IPD-6DJK3MO2`, `56.3%` risk) to show TreeSHAP log-odds contributions, observed clinical facts, missing lab warnings, and clinician-reviewed intervention recommendations.
   - **Model Laboratory (`/model-lab`):** Show SHA-256 `0684f7f5...`, locked holdout `0.492326` vs baseline `0.404629`, and run Live Synthetic Inference (change Age/Meds/Prior Admits to prove live offline CatBoost execution).
   - **Fairness Observatory & Impact Simulator:** Show `floor5_u40` counterfactual trade-off and scenario-based averted readmissions (`conservative`/`moderate`/`optimistic`).
   - **Admin Governance (`/config`, `/audit`):** Sign in as `admin` (`admin-demo-26`) to demonstrate safe pharmacist-unavailable deferral and hash-chained audit history.
