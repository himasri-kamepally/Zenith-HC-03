# Offline Demonstration Evidence — ZENITH'26 HC-03

- **Scope & Isolation Method:** Verified via **browser-level network isolation** and **proxy-based testing** (not complete operating-system network isolation):
  1. Backend launched with dead proxy environment variables (`HTTP_PROXY=http://127.0.0.1:9`, `HTTPS_PROXY=http://127.0.0.1:9`, `NO_PROXY=127.0.0.1,localhost`) on `127.0.0.1:8012`.
  2. Playwright `context.route('**/*', ...)` configured to abort any browser request outside `http://127.0.0.1:8012/*`, `data:`, or `blob:`.
- **Results (`FULL_CODE/reports/phase7_offline_e2e.json`):**
  - `externalRequestsAttempted`: `0`
  - `workflows`: `login: true`, `modelLabPrediction: true`, `patientExplanation: true`, `impactSimulator: true`
  - `mobile390x844`: `scrollWidth: 390`, `innerWidth: 390`, `hasOverflow: false`
  - `consoleErrors`: `0`, `pageErrors`: `0`
