# Submission Preflight Report — ZENITH'26 HC-03

Generated from `FULL_CODE/scripts/submission_preflight.py` (`FULL_CODE/reports/phase6_submission_preflight.json`):

- **Required Files:** `README.md` (True), `.gitignore` (True), `submission/H3_predictions.csv` (True), `FULL_CODE/` (True), `FULL_CODE/frontend/dist/index.html` (True), `models/production/production_model.joblib` (True), `models/production/manifest.json` (True).
- **`.gitignore` Exclusions:** `data/` (True), `models/` (True), `.env` (True), `.venv/` (True), `node_modules/` (True).
- **`submission/H3_predictions.csv` Integrity:**
  - `rows`: `5,486` (`expected_rows`: `5,486`)
  - `columns`: `["encounter_id", "risk_score"]`
  - `nan_count`: `0`
  - `min_prob`: `0.00312`, `max_prob`: `0.674113`
  - `exact_id_match`: `True`
  - `max_abs_diff_vs_frozen_engine`: `0.0`
- **Action Item Before Final Zip:** `git_initialized: false`. Run `git init`, verify `git status` shows no ignored artifacts (`data/`, `models/`, `.env`, `.venv/`, `node_modules/`), commit, and package from a fresh `git clone` per official instructions.
