# Troubleshooting Guide — ZENITH'26 HC-03

1. **Port 8000 Already Occupied:**
   - `launch_app.py` automatically falls back to `8010`/`8011`/`8012`/`8020` if `H3_PORT` is unset, or set `$env:H3_PORT="8011"` explicitly.
2. **Production Model Missing (`FileNotFoundError`):**
   - Reconstruct locally: `$env:PYTHONPATH="FULL_CODE\src"; .venv\Scripts\python.exe -m h3_readmission.phase2_finalize`
3. **Frontend Build Missing (`dist/index.html` not found):**
   - Run: `cd FULL_CODE/frontend && npm ci && npm run build`
4. **Checksum Mismatch (`Model artifact SHA-256 checksum mismatch!`):**
   - Do not use corrupted artifacts; re-run `phase2_finalize` to regenerate `production_model.joblib` and `manifest.json`.
5. **Dataset Missing (`test.csv`):**
   - Ensure official organizer datasets are placed under `H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk/data/`.
