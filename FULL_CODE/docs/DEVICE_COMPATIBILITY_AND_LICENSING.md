# HC-03 Wearable Device Compatibility Matrix & Licensing Attribution

## 1. Framework Selection Rationale (Android Patient App)
The patient mobile app (`FULL_CODE/patient_app/`) was implemented in **Native Kotlin + Jetpack Compose + WorkManager + AndroidX Health Connect (`1.1.0`)** rather than React Native:
- Direct deterministic control over Android's `BluetoothGattCallback` sequential handshake (`requestMtu(247)`, CCCD `0x2902` descriptor writes, split-frame reassembly, and Android 12+ `BLUETOOTH_SCAN`/`BLUETOOTH_CONNECT` runtime permissions).
- Reliable OS-compliant background synchronization via `WorkManager` (`PeriodicWorkRequest` >= 15 min, network/battery constraints).
- First-party Apache-2.0 AndroidX Health Connect client without Node/Metro/native-bridge complexity.

---

## 2. Device & Adapter Compatibility Matrix

| Adapter (`WearableAdapter`) | Target Devices / Platforms | Verified Capabilities | Explicitly Unsupported / Unverified Capabilities | Provenance Tag |
| :--- | :--- | :--- | :--- | :--- |
| **`MoyoungBleAdapter`** | Fire-Boltt `FB BSW052` ("Hulk", firmware `MOY-OYX3-2.0.4`) & compatible `0xFEEA` (`MOYOUNG-V2`) watches | Dynamic BLE discovery (`0xFEEA`, `0xF0EF`, name prefix, bonded/connected MoYoung watches), GATT connect (`TRANSPORT_LE`), MTU 247, Battery (`0x2A19`), Live Steps/Past Steps (`0xFEE1`, `0x26`, `0x33 01`, `0x59`), 5-min Auto-HR History (`0x35 00..07`), Spot HR (`0xAB 00`), Spot SpO2 (`0xAB 02`), On-demand SpO2 (`0x6B 00`), disconnect recovery | Continuous live HR streaming (`0x68`/`0x2A37`), on-demand HR (`0x6D` returned 0 in 20s), non-empty sleep parsing (`0x32`/`0x33 03-04` empty), V2 workouts (`0xB2`), Stress (`0xBB 11 03`); general-fitness workouts (`0x37`) & calories deliberately excluded from clinical ingestion | `hardware_test` (diagnostic only) |
| **`StandardBleSigAdapter`** | Standard Bluetooth SIG health peripherals exposing `0x180D`, `0x1822`, `0x1810`, `0x180F` | Dynamic GATT service inspection; reads Battery (`0x2A19`) and live HR (`0x2A37`) **only** when exposed by the connected peripheral | Does not claim compatibility with proprietary-protocol watches that do not populate standard `0x2A37` | `hardware_test` |
| **`HealthConnectAdapter`** | Android Health Connect store populated by companion apps (e.g., Gadgetbridge, Samsung Health, Fitbit, Da Fit) | Availability detection, minimal read permissions (`Steps`, `HeartRate`, `RestingHeartRate`, `OxygenSaturation`, `SleepSession`), original `dataOrigin` & timestamp preservation | Cannot assume every vendor app writes all record types; depends on companion app export & OS permissions | `hardware_test` |
| **`SyntheticTelemetryAdapter`** | Software-generated 7-day recovery scenarios (`stable_recovery`, `cardiorespiratory_drift`) | Full 7-day HR (quiet vs mixed), SpO2, steps, movement-estimated sleep, and check-ins for CDS testing | Strictly isolated from physical hardware diagnostics | `synthetic` |
| **`HealthKitContractStub`** | Future iOS Apple HealthKit parity | Interface contract (`WearableAdapter`) prepared; explicitly reports unavailable on Android | Not implemented on Android | Planned |

---

## 3. Open-Source Licensing & Attribution

| Component / Reference | License | Usage in HC-03 | Attribution & Compliance |
| :--- | :--- | :--- | :--- |
| **OpenWrist** (`github.com/realranjan/OpenWrist`) | **MIT** | `FE EA` V1/V2 packet framing & split-notification reassembly logic adapted into `MoyoungProtocol.kt` | MIT copyright notice (`Copyright (c) 2026 WatchGesture Contributors`) preserved in `MoyoungProtocol.kt`. |
| **AndroidX Health Connect (`androidx.health.connect:connect-client:1.1.0`)** | **Apache-2.0** | Direct Android Health Connect SDK used in `HealthConnectAdapter.kt` | Apache-2.0 compliant. |
| **Gadgetbridge** (`codeberg.org/Freeyourgadget/Gadgetbridge`) | **AGPL-3.0** | **Not embedded or linked.** Inspected only for compatibility verification; interoperable externally via Android Health Connect. | Zero AGPL-3.0 code copied into HC-03 patient app or backend. |
| **Gadgetbridge-MT863** & **open-health-sync** | **AGPL-3.0** | **Not embedded or linked.** Inspected for architectural & protocol comparison only. | Zero AGPL-3.0 code copied. |
| **DaFit_open** (`github.com/Megh-Rana/DaFit_open`) | **No License** | **Not copied.** Observed behavior verified independently against physical hardware. | Zero code copied from unlicensed repository. |
| **react-native-health-connect** (`github.com/matinzd/react-native-health-connect`) | **MIT** | Evaluated during architecture selection; native AndroidX SDK chosen instead for BLE reliability. | N/A |
