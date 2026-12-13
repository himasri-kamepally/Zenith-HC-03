# Surprise Challenge Readiness — ZENITH'26 HC-03

Verified by `FULL_CODE/scripts/phase6_disaster_and_surprise.py` & `FULL_CODE/tests/test_phase6.py`:

| Scenario | Test Evidence | Result |
|---|---|---|
| A. Capacity change (`35`, `75`, `0`) | `generate_worklist` & `build_operational_weekly_call_list` | Exact `35`, `75`, `0` rows; approved worklists immutable |
| B. Pharmacist unavailable | `update_config(pharmacist_available=False)` | `27/27` pharmacist tasks assigned `DEFERRED-PHARMACIST` (never reassigned to nurses) |
| C/D. Unseen dept/dx + all labs missing | `predict_batch` on `Tele-Oncology-Surprise` + `Z99.89` + all null labs | Finite probability `0.016609` |
| E. Duplicate registrations | 26-week prioritization audit | HIGH-confidence duplicates collapsed into 1 unique patient slot |
| F. Prevalence shift | Impact Simulator + index-prior calibration | Transparent scenario estimates & calibrated probabilities |
| G. Capacity > eligible (`500`) | `generate_worklist(..., capacity=500)` on `2025-11-24` | `206` selected, `0` waitlist, no error |
| H. Custom impact parameters | `estimate_scenario_impact(..., 0.65, 0.22)` | `0.99` averted; `0.0` for zero contact/RRR/empty |
| I. Mode switch (`operational` vs `official`) | `generate_worklist` & Monday Call List UI | Both modes preserved and explicitly distinguished |
| J. Offline cold-start | `launch_app.py` + local `frontend/dist` + `H3_PORT` | Runs offline with zero external APIs |
