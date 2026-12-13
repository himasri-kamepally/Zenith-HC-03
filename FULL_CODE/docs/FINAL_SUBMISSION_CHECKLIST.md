# Final Submission Checklist — ZENITH'26 HC-03

- [x] `README.md` at project root with portable instructions
- [x] `.gitignore` excluding `H3_30Day_Readmission_Risk/`, `data/`, `models/`, `.env`, `.venv/`, `node_modules/`, `FULL_CODE/frontend/dist/`, `*.db`, `catboost_info/`, `FULL_CODE/reports/phase6_screenshots/`
- [x] `submission/H3_predictions.csv` (`5,486` rows, `0` NaNs, `min=0.00312`, `max=0.674113`, `0.0` diff vs frozen engine)
- [x] `FULL_CODE/` containing all source, configs, frontend, scripts, tests, and docs
- [x] Original `evaluate.py` (`85aa5ffb...`) and datasets preserved locally and untouched
- [x] Git repository initialized and clean commit created (permitted root structure: `README.md`, `.gitignore`, `submission/`, `FULL_CODE/`)
- [x] Genuine fresh-clone reconstruction verified (`MAX_ABS_DIFF: 0.0`)
- [x] Browser-level network isolation and proxy-based offline verification passed (`0` external requests)
- [x] Candidate submission archive built from fresh `git clone` and extraction-verified
