# Fresh-Clone Reproducibility Report — ZENITH'26 HC-03

Verified by `FULL_CODE/scripts/submission_preflight.py` (`FULL_CODE/reports/phase6_submission_preflight.json`):

1. **Clean-Room Isolation Test:** Copied `README.md`, `.gitignore`, `FULL_CODE/src`, `FULL_CODE/configs`, and `models/production` into a fresh temporary directory (`clean_clone`).
2. **Offline Model Load & Batch Scoring:** Loaded `ProductionReadmissionEngine` inside the isolated directory and scored all `5,486` official test encounters (`test.csv`).
3. **Bitwise/Float Equivalence:** `max_abs_diff = 0.0` compared against `submission/H3_predictions.csv` (`SHA-256: e13f86062118b378ede48b06370467cd79d1393cebbe30471bd951e9dfdeefae`).
4. **Git Repository Advisory:** `git status` reported `fatal: not a git repository`. Initialize Git and commit tracked files (verifying `data/`, `models/`, `.env`, `.venv/`, `node_modules/` remain ignored) before creating the final fresh-clone submission zip.
