# Teammate Briefing — ZENITH'26 HC-03 (Final Complete Product)

All 5 phases are complete! We now have a **single-command, 100% offline hospital care-coordination web application** powered by our frozen `h3_prod_v1.0.0` CatBoost model.

---

## 1. One-Command Offline Launch
From the project root (`Hc-03 MVP`):
```powershell
$env:PYTHONPATH = "FULL_CODE/src"
.\.venv\Scripts\python.exe FULL_CODE/scripts/launch_app.py
```
If port `8000` is busy on your machine, set `$env:H3_PORT = "8010"` first. The launcher checks datasets, verifies the model's SHA-256 checksum, initializes SQLite if needed, and opens the app in your browser.

---

## 2. Demo Logins (for Jury Walkthrough)
- **Coordinator:** `coordinator` / `coord-demo-26`
- **Clinical Reviewer:** `reviewer` / `review-demo-26`
- **Nurse:** `nurse1` / `nurse-demo-26`
- **Pharmacist:** `pharmacist1` / `pharm-demo-26`
- **Admin:** `admin` / `admin-demo-26`

---

## 3. Suggested 3-Minute Jury Demo Flow
1. **Overview (`/`):** Show real weekly volume (`206` unique patients), `50/50` capacity, and distribution charts.
2. **Monday Call List (`/call-list`):** Show operational unique-patient ranking (`4` duplicates collapsed), click a high-risk patient to open the **Patient Intelligence Drawer** (TreeSHAP raw log-odds + safety escalation + clinician-reviewed interventions), and download the **1-Page Printable PDF**.
3. **Model Laboratory (`/model-lab`):** Show the 7-model benchmark table, SHA-256 checksum, and run a **live synthetic prediction** offline.
4. **Fairness (`/fairness`), Impact (`/impact`), & Config (`/config`):** Show subgroup calibration, scenario arithmetic, and live surprise-challenge reconfiguration (e.g., `capacity=35` or `pharmacist unavailable`).
