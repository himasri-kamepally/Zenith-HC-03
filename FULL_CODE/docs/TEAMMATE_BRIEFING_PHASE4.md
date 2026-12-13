# Teammate Briefing — ZENITH'26 HC-03 (End of Phase 4: Production Backend Ready)

Our FastAPI backend is live, tested, and connects every single ML & clinical decision-support module we built in Phases 0–3! Here is how to run it and connect the Phase 5 frontend.

---

## 1. Quick Start (Local & 100% Offline)
```powershell
$env:PYTHONPATH = "FULL_CODE/src"
.\.venv\Scripts\python.exe FULL_CODE/scripts/init_db.py
.\.venv\Scripts\python.exe FULL_CODE/scripts/run_backend.py
```
- API base URL: `http://127.0.0.1:8000`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`
- Health check: `GET http://127.0.0.1:8000/api/v1/health`

---

## 2. Demo Roles (Prototype Auth)
Log in via `POST /api/v1/auth/login`:
- `coordinator` / `coord-demo-26` (`care_coordinator`) — generate worklists, assign staff, run impact
- `reviewer` / `review-demo-26` (`clinical_reviewer`) — approve worklists & interventions, view audit log
- `nurse1` / `nurse-demo-26` (`nurse`) — record outreach attempts & complete nurse tasks
- `pharmacist1` / `pharm-demo-26` (`pharmacist`) — approve & complete pharmacist med reconciliation
- `admin` / `admin-demo-26` (`admin`) — full access including `/api/v1/config/update` and `/api/v1/demo/reset`

---

## 3. What Makes This Backend Real
- **Zero mock data:** All 5,486 test discharges are scored by `h3_prod_v1.0.0` (CatBoost + index-prior calibration) and indexed in SQLite (`FULL_CODE/data/h3_app.db`).
- **Fast lazy TreeSHAP:** Explanations compute in ~389 ms on first view and ~17 ms from cache.
- **Safety & RBAC enforced server-side:** Pharmacist tasks cannot be assigned to nurses when the pharmacist is unavailable; workflow state transitions are validated; every action is logged in a SHA-256 hash-chained audit log.
