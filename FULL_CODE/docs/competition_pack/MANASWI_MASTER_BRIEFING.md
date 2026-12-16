# Teammate Master Briefing — Manaswi (Mobile, Workflow & Impact Lead, ECE)

> **How to use this document:** Upload this file into an AI study chat and say: *"Teach me how our Android patient app works, how hospital capacity & staff eligibility rules prevent chaos, and how our impact estimates are computed."*  
> **Ownership:** Android Patient Application, Offline Sync & Enrollment Flow, Hospital Operational Workflow (`50/week` cap, `2` nurses, `1` pharmacist), Scenario Impact Math, Usability & Live Demo Coordination.

---

## 1. Your Exact Role & Story
You bridge **patient usability on the Android phone** with **operational reality inside Chandrapuri District Hospital** (`50` contacts/week, `2` nurses, `1` pharmacist) and explain the **hypothetical impact arithmetic** without exaggerating real-world results.

---

## 2. Mobile App & Synchronization Architecture (Beginner-Friendly)
1. **Why Native Kotlin + Jetpack Compose (instead of React Native)?**  
   Bluetooth GATT timing (`requestMtu`, descriptor writes, split-frame notifications) and OS background sync (`WorkManager`) are far more deterministic natively in Android Kotlin without extra Node/Metro bridge bugs. Plus Google's `androidx.health.connect:connect-client:1.1.0` SDK is native Apache-2.0 Kotlin.
2. **Simple 5-Tab Patient Experience (`MainActivity.kt`):**  
   Designed with large controls, zero hospital jargon, and permanent non-emergency safety header:
   - **Home:** Shows enrolled status, last watch battery/sync summary, recent steps/SpO2/HR, and care-plan reminders.
   - **Watch:** Choose `MoYoung BLE`, `Standard BLE Health`, `Health Connect`, or isolated `Synthetic Demo Stream`; grant permissions; scan & sync. (`HealthKitContractStub` documents iOS roadmap only.)
   - **Check-in:** 30-second daily symptom score (`1–5`), medication checkbox, and **"Request Callback"** button.
   - **Reports:** Grounded daily & weekly recovery summaries in plain English.
   - **Privacy:** Local connection URL (`http://127.0.0.1:8011` over `adb reverse`), 8-char enrollment code redemption (`HC3-XXXX-YYYY`), granular metric sharing toggles, pause/disconnect monitoring.
3. **Offline Resilience & Deduplication (`LocalTelemetryStore.kt` + `BackgroundSyncWorker.kt`):**  
   If phone Wi-Fi/tunnel drops, telemetry buffers locally in Android SQLite (`UNIQUE(source_adapter, measurement_type, measured_at, source_record_id, provenance)`) and uploads automatically via `WorkManager` periodic jobs without creating duplicate records.

---

## 3. Hospital Workflow, Capacity & Replanning You Coordinate
1. **How `50/week` Works Without Waste or Double-Counting:**
   - **Duplicates Collapsed:** Official encounter ranking vs Operational unique-patient call list (`206` unique people out of `210` week `2025-11-24` encounters -> duplicate stays never waste two phone calls!).
   - **One Patient = One Slot:** A polypharmacy high-risk patient may have 3 intervention tasks (pharmacist med rec + nurse outreach + instruction clarification), counted cleanly as **1** unique outreach slot out of 50!
2. **Why `Nurse` Never Does `Pharmacist` Work (`DEFERRED-PHARMACIST`):**  
   If an `admin` marks `pharmacist_available = false` in `Configuration` (demonstrated live in Scene 7), pending pharmacist medication reconciliations defer cleanly (`DEFERRED-PHARMACIST`) rather than illegally reassigning prescribing/medication reconciliation tasks to a ward nurse.
3. **Wearable Worklist Sync:** When `reviewer` clicks **"Approve & Sync Call List"** (`apply_to_worklist=True`), the backend enforces `< 50` slots (returning `409` if full) before updating the active weekly outreach list.

---

## 4. Hypothetical Impact Formula (`impact_and_fairness.py` / `phase3_cds_summary.json`)
Over `26` test discharge weeks × `50` unique outreach patients/week = **`1,300` patients contacted**:
- Sum of frozen calibrated unplanned readmission probabilities across those `1,300` selected patients = **`212.018` expected readmissions**.
- **Formula:**
  $$\text{Potentially Averted} = 212.018 \times P(\text{Successful Contact}) \times \text{Assumed Relative Risk Reduction (RRR)}$$
  - **Conservative** (`65%` contact × `12%` RRR) = **`16.537`** (~`16.54`) potentially averted (`0.636/week`)
  - **Moderate** (`75%` contact × `18%` RRR) = **`28.622`** (~`28.62`) potentially averted (`1.101/week`)
  - **Optimistic** (`85%` contact × `25%` RRR) = **`45.054`** (~`45.05`) potentially averted (`1.733/week`)
- **Crucial Honesty:** These are **hypothetical mathematical estimates**, NOT proven clinical trial outcomes, and wearables do NOT inflate this number.

---

## 5. Relevant Files & Revision Notes
- Mobile App: `FULL_CODE/patient_app/app/src/main/java/com/hc03/patient/` (`MainActivity.kt`, `PatientViewModel.kt`, `LocalTelemetryStore.kt`, `BackgroundSyncWorker.kt`)
- Workflow & Impact Frontend: `PriorityPatientsPage.tsx`, `TeamWorkloadPage.tsx`, `InsightsPage.tsx`, `RecoveryMonitoringPage.tsx`
- **Surprise Challenge Role:** Adjust `K` weekly capacity / staff slot counts in `Configuration`, update Android UI/check-in fields if organizer adds new patient symptoms/questions, run `./gradlew.bat testDebugUnitTest assembleDebug` + phone sync check!
