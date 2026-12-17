# Lumera patient app delivery

Lumera is a native Kotlin and Jetpack Compose patient app for the 30-day post-discharge program. It uses the HC-03 patient API and leaves the frozen discharge-time prediction in the hospital workflow.

## Deliverables

| Artifact | Location |
| --- | --- |
| Android source | `FULL_CODE/patient_app` |
| Debug-signed APK for local verification | `FULL_CODE/patient_app/app/build/outputs/apk/debug/app-debug.apk` |
| Unsigned release APK | `FULL_CODE/patient_app/app/build/outputs/apk/release/app-release-unsigned.apk` |
| Patient API regression | `FULL_CODE/tests/test_lumera_patient.py` |
| Staff publishing and request tracking | Recovery monitoring → Enrolled patients → Lumera care plan and patient requests |

## Feature matrix

| Area | Implemented | Verification and limitations |
| --- | --- | --- |
| Hospital invitation and profile | Single-use hospital code, linked discharge record, consent, optional wearable sharing and reissued invitations that preserve the care history | Synthetic enrollment, consent, recovered sign-in and old-token rejection covered by API regression. The hospital publishes patient display name, team and telephone where available. |
| Home and navigation | Home, Health, Care and Messages, dated recovery journey, daily checklist, appointment, updates, contact and reports | Journey measures elapsed days from discharge. An older or incomplete record can show elapsed or unavailable dates. |
| Check-ins | Feeling, energy, pain, sleep, medication, symptoms, notes, confirmation and history | WorkManager sends an app-private outbox when connected. Server-side request IDs deduplicate retries. Prior-day check-ins retain the recorded date. |
| Wearables | Existing Fire-Boltt/MoYoung, standard BLE and Health Connect integrations. Discovery, permissions, identity, capabilities, battery, sync, timestamps, history, and explicit missing-data states | Requires a real phone/watch for physical protocol and genuine-reading verification. First device registration requires a connection to the backend. Existing-device collection can buffer locally. Physical diagnostics retain diagnostic provenance and stay isolated from clinical prioritization. |
| Care plan and medication | Approved staff publication of instructions, repeating care tasks, medication schedules, appointments and hospital messages. Patient task completion, adherence history and recorded medication counts | Structured medication and appointment details appear when the hospital publishes them. Staff and patient API regression covers publication and task response. Care responses require a connection. |
| Reports | Daily and rolling seven-day views of available readings, check-ins, recorded adherence, care tasks, appointments and updates | Reports show missing information and recorded reading times. Summaries use available evidence. |
| Communication | Hospital contact details, callbacks, concern reporting, status tracking, hospital messages and approved review status | Patient requests appear in the staff workflow. The API regression checks retry deduplication and staff status changes. Contact requests require a connection. |
| Settings and reminders | Profile, privacy controls, device permissions, Android accessibility settings, help, sign-out and notification preferences | Notifications are best-effort WorkManager notifications. Medication and appointment alerts depend on a published date and time. Local sign-out clears the device cache and unsent check-ins. |
| Cloud configuration | Editable hospital endpoint before enrollment, authenticated requests, HTTPS release builds, debug-only HTTP on local addresses | No cloud resources were provisioned. The debug APK is for local verification. The release APK requires production signing and an HTTPS endpoint. |

## Local verification and handoff

Build from `FULL_CODE/patient_app` with JDK 17 or later and Android SDK 36.

```powershell
.\gradlew.bat --offline :app:assembleDebug :app:testDebugUnitTest :app:assembleRelease
```

Start HC-03 against an isolated database and issue the invitation from a synthetic discharge encounter. Use `adb reverse tcp:8011 tcp:<backend-port>` so the debug APK can reach its default loopback address. Use the hospital staff panel to publish a care plan before redeeming the invitation. The app opens the linked discharge record first. Later launches open Home.

For the physical check, install the debug APK on a test Android phone and use a separate diagnostic enrollment. Scan for the FB BSW052, record which capabilities the device returns, read a measurement, disconnect and reconnect, and verify the same timestamped reading in the hospital hardware diagnostics view. Repeat the Health Connect permission and import flow using an installed data provider. Verify large text, TalkBack, Android notification delivery and the Bluetooth permission denial path on the test phone.

## AWS readiness

The Android app can use a configured HTTPS HC-03 endpoint without code changes. Production readiness still requires a deployed endpoint with a trusted certificate, managed signing keys and application secrets, a hospital identity and access model, persistent database storage and backups, and validation of the deployed system. The existing staff authentication uses prototype identities. Release distribution and testing with real patient data remain separate from the synthetic verification in this phase.
