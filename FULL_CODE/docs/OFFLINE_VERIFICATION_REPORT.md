# Offline Verification & Disaster Recovery Report — ZENITH'26 HC-03

Verified by `FULL_CODE/scripts/phase6_disaster_and_surprise.py` (`FULL_CODE/reports/phase6_disaster_and_surprise.json`):

1. **Offline Inference & Frontend Assets:** After installation, both FastAPI backend (`uvicorn`) and built React/Vite bundle (`FULL_CODE/frontend/dist/`) run locally on `127.0.0.1` with zero external AI APIs or internet dependencies.
2. **Missing Model Artifact:** Raises `FileNotFoundError` clearly identifying the missing `production_model.joblib` path; `H3ApplicationService.initialize()` includes the reconstruction command (`python -m h3_readmission.phase2_finalize`).
3. **Corrupted Checksum:** `ProductionReadmissionEngine.load()` detects `manifest.json` mismatch and raises `ValueError("Model artifact SHA-256 checksum mismatch!")`.
4. **Missing Dataset (`test.csv`):** `H3ApplicationService.initialize()` raises `FileNotFoundError: Required dataset missing: test.csv ...`.
5. **Port-Occupied Recovery:** `launch_app.py` and `run_backend.py` support `H3_PORT` environment variable override (used to run QA cleanly on port `8011` while port `8000` was occupied).
