# Fresh-Clone Reconstruction Evidence — ZENITH'26 HC-03

- **Isolation Directory:** `C:\Users\Manas\AppData\Local\Temp\hc03_fresh_clone`
- **Method:** `git clone` from project root (`commit 881f7b0`), copying **only** official `data/` (no `.venv`, `node_modules`, `models/`, or `.db`).
- **Frontend Build:** `npm ci` + `tsc -b && vite build` succeeded (`3.81s`).
- **Python Environment:** Fresh `.venv` + `pip install -r FULL_CODE\requirements-lock.txt` succeeded cleanly.
- **Full Model & Calibration Reconstruction:** `python -m h3_readmission.phase2_finalize` retrained `CatBoostClassifier` (`h3_prod_v1.0.0`), reconstructed index-prior calibration, and generated `submission/H3_predictions.csv` (`5,486` rows).
- **Numerical Comparison vs Frozen Submission:** `FRESH_CLONE_ROWS: 5486`, `MAX_ABS_DIFF: 0.0`.
- **Fresh-Clone Automated Tests:** `pytest FULL_CODE\tests\test_phase6.py -v` -> `4 passed`.
