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

## Verification results

- Android API 36 emulator installed and launched the signed debug APK. Verified synthetic invitation redemption against the HC-03 API, the linked discharge record, the Day 7 Home screen, and a check-in captured without Wi-Fi or mobile data. After reconnection, the API accepted the queued check-in and the app displayed it in history.
- The Android debug and unsigned release builds completed. Android SDK signature verification passed for the debug APK. The release manifest disables cleartext traffic and Android backup.
- Across runs, all 45 backend tests passed. The first full run passed 41 and ran out of space during four wearable tests. After reclaiming temporary space, the wearable suite passed all 5 cases. The new synthetic patient test verified invite reissue, consent, retry deduplication, staff publication, task recording, callback status, report endpoints and unchanged discharge prediction.
- Four Android JUnit protocol tests and four hospital frontend tests passed. TypeScript checking and the production frontend build passed. Vite reported a large-chunk warning.
- A headless browser test published an update from the staff care-plan panel and moved a synthetic concern into review. The patient API returned both changes.
- The frozen model reproduced all 5,486 submission scores with a maximum absolute difference of `0.0`.
- Signed debug APK SHA-256 `e219de0486e5ded0a6e0fa4c12d2a3b64095846fdf128a02a289fd0bfe08697d`.
- Unsigned release APK SHA-256 `531b86d9aa275e543c54b7e887d876ccb8aa754acaf6fa1123adb71d3c85aa76`.
- In the Android app, verified task completion, callback receipt and request status, privacy saving, and the daily and weekly report views. The verification database held one check-in, one completed task response, and one callback for the emulator test.
- The API 36 capture set includes enrollment, discharge, Home, Health, device setup, Care, Messages, contact, check-in history, reports and Settings. The Health screen showed an explicit empty state because the emulator had no physical readings.
- Physical Android testing, Fire-Boltt FB BSW052 pairing and real device-to-hospital telemetry, Health Connect import with a real provider, and timing of Android reminders still need a hardware pass.
- The app restored the patient session after a confirmed cold start. The emulator lost its ADB connection during the last sign-out step when the host drive filled again. Sign-out completion and notification delivery were not verified.
- The emulator ran with a temporary read-only overlay. Lossless NTFS compression was applied to its existing RAM snapshot and disk image to recover host space.
