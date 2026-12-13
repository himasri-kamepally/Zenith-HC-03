# Browser E2E Test Report — ZENITH'26 HC-03

## 1. Execution Environment
- **Runner:** Standalone Playwright (`playwright` + `@axe-core/playwright`) against Chromium Headless (`FULL_CODE/frontend/e2e_phase6.mjs`).
- **Target:** Real FastAPI backend + built React/Vite bundle (`http://127.0.0.1:8011`).
- **Artifacts:** `FULL_CODE/reports/phase6_browser_e2e.json` and screenshots under `FULL_CODE/reports/phase6_screenshots/`.

## 2. All 12 Screens Verified
| # | Screen | Result | Notes |
|---|---|---|---|
| 1 | Login | PASS | Role select + password sign-in |
| 2 | Operations Overview | PASS | Renders 5,486 stays & real KPIs |
| 3 | Monday Morning Call List | PASS | 50-row worklist, mode selector, CSV/PDF buttons |
| 4 | Patient Intelligence Drawer | PASS | Opens on row click; shows calibrated risk, TreeSHAP, facts |
| 5 | Patient Registry | PASS | Paginated encounter table |
| 6 | Care Workflow | PASS | Persistent intervention queue |
| 7 | Staff & Workload | PASS | Nurse-1, Nurse-2, Pharmacist-1 |
| 8 | Impact Simulator | PASS | Scenario-based averted readmissions |
| 9 | Fairness Observatory | PASS | Age/sex/payer calibration & policy comparison |
| 10 | Model Laboratory | PASS | SHA-256 `0684f7f5...`, benchmark table, live playground (`23.4%` -> `13.1%`) |
| 11 | Configuration | PASS | Admin role verified |
| 12 | Audit History | PASS | Admin role verified |

## 3. Runtime & Responsive Summary
- **Console Errors:** `0`
- **Uncaught Page Errors:** `0`
- **Unexpected Failed Network Requests (`>= 400`):** `0`
- **Viewport Overflow Check (Monday Call List):**
  - `1920x1080`: `hasOverflow: false` (`1920/1920`)
  - `1440x900`: `hasOverflow: false` (`1440/1440`)
  - `1366x768`: `hasOverflow: false` (`1366/1366`)
  - `768x1024`: `hasOverflow: false` (`768/768`)
  - `390x844` (mobile): `hasOverflow: true` (`461/390`, `71px` horizontal scroll on dense clinical table/topbar; content remains legible).
