# Fresh-Clone Reproducibility Report — ZENITH'26 HC-03

Verified cleanly across full environment reconstruction and `FULL_CODE/scripts/submission_preflight.py`:

1. **Clean-Room Inference Verification:** `submission_preflight.py` copies `README.md`, `.gitignore`, `FULL_CODE/src`, `FULL_CODE/configs`, and `models/production` into an isolated temporary directory (`clean_clone`), reloads `ProductionReadmissionEngine`, scores all `5,486` test encounters, and checks `max_abs_diff == 0.0` against `submission/H3_predictions.csv`.
2. **Full Training Reconstruction Command:**
   ```powershell
   $env:PYTHONPATH = "FULL_CODE\src"
   .\.venv\Scripts\python.exe -m h3_readmission.phase2_finalize
   ```
   Deterministic `random_seed=42` training on `20,044` rows (`train.csv`) + 5-fold grouped OOF `first_stay_oof_platt` calibration reproduces `models/production/production_model.joblib` (`h3_prod_v1.1.0`) and `submission/H3_predictions.csv`.
3. **Git & Organizer Root Compliance:** Root folder contains solely `.gitignore`, `README.md`, `submission/H3_predictions.csv`, and `FULL_CODE/`. Datasets, virtualenvs, `node_modules/`, SQLite databases, and `models/` are git-ignored.
