# ZENITH'26 HC-03 — 10-Step End-to-End Jury Demonstration Script

Follow this continuous story to demonstrate the complete platform from new patient discharge ingestion to smartwatch monitoring and staff-aware agentic care coordination—using **synthetic clinical data exclusively** alongside isolated physical hardware verification.

## Pre-Demo Check
- Run `FULL_CODE\launch_demo.bat` (or `uvicorn h3_readmission.api.app:create_app --factory --host 127.0.0.1 --port 8011` with `H3_LOCAL_DEMO_MODE=1`).
- Keep `Fire-Boltt FB BSW052` disconnected from `Da Fit` companion app if demonstrating live physical Android BLE sync in Step 6.

## Continuous 10-Step Story

1. **Upload a New Synthetic Hospital Discharge Dataset (`/add-patients` -> Bulk CSV / Excel Import):**
   - Download or upload a messy hospital export CSV/Excel file with non-standard headers (`ipd_no`, `uhid`, `discharge_dt`, `sr_creatinine=185`, `hemoglobin=94`) plus an invalid row (`age=11`).
2. **Automatically Validate & Format Records:**
   - Observe automatic column-mapping suggestions, manual dropdown override, `DD/MM/YYYY` date normalization, µmol/L & g/L unit conversion alerts, missing-value preservation, and the downloadable **Validation Error Report CSV**.
3. **Generate Actual ML Predictions:**
   - Click **Predict & Import Valid Record(s)**. Real inference runs on `h3_prod_v1.1.0` (`CatBoostClassifier` + `first_stay_oof_platt`) without retraining, assigning each record to its discharge week.
4. **Explain Individual Patient Risk Factors (`/priority-patients` & Care Journey Drawer):**
   - Click any newly imported or prioritized patient row (or open `#1 IPD-6DJK3MO2`). Inspect the **8-Step Patient Care Journey**, recorded clinical facts, and diverging **TreeSHAP** risk contributors alongside explicit non-causal disclaimers.
5. **Generate the Weekly Call List (`/priority-patients` & `/team-workload`):**
   - Select the target week (e.g. `2025-11-24` or imported week), verify the exact `50`-patient cap, load-balanced `Nurse-1` / `Nurse-2` (`22`/wk) & `Pharmacist-1` (`15`/wk) limits, and export the 1-page Monday morning PDF/CSV call list.
6. **Connect the Physical Smartwatch (`Android Patient App` -> `FB BSW052`):**
   - Pair the Fire-Boltt `FB BSW052` in Android diagnostic mode (`provenance=hardware_test`), verifying dynamic BLE discovery, firmware `MOY-OYX3-2.0.4`, battery, and connection recovery.
7. **Demonstrate Genuine Measurement Synchronization (`/recovery-monitoring` -> `Live Hardware Monitor`):**
   - Trigger sync on the Android app and click **Manual Sync Refresh** in the hospital monitor. Show live HR history, SpO₂ readings, steps, battery percentage, data freshness badge, `New in Sync` vs `Historical` separation, and `sync_history` logs—strictly isolated from synthetic clinical queues.
8. **Switch to a Labelled Synthetic Recovery Scenario (`/recovery-monitoring` -> `Enrolled patients`):**
   - Select synthetic patient `IPD-CQI01G92` (`47.4%` frozen CatBoost risk) and trigger **Cardiorespiratory Drift (7-day synthetic scenario)** vs **Stable Recovery**, showing the operational indicator rising while the frozen CatBoost score stays `47.38%`.
9. **Demonstrate Agentic Replanning (`/configuration` -> Pharmacist Unavailable -> `/agent-activity`):**
   - Mark the hospital pharmacist unavailable in Configuration (with audit reason) and observe the deterministic 13-tool orchestrator automatically replanning and safely deferring pharmacist tasks (`DEFERRED-PHARMACIST`) rather than reassigning medication reconciliation to a nurse.
10. **Approve a Proposed Intervention (`/recovery-monitoring` or `/priority-patients` as `reviewer` -> `/audit`):**
    - Sign in as `Dr. Rao (Clinical Reviewer)` (`reviewer`), click **Approve & Sync Call List**, and inspect the SHA-256 hash-chained audit trail (`verify_audit_chain = valid`).
