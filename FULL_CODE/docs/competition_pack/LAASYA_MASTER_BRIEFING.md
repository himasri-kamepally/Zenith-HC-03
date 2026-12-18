# Teammate Master Briefing — Laasya (Hardware, BLE & Responsible AI, ECE)

> **How to use this document:** Upload this file into an AI study chat and say: *"Teach me Bluetooth LE GATT, our smartwatch findings, clinical safety boundaries, and fairness/human-oversight principles from beginner level with quizzes."*  
> **Ownership:** Wearable Hardware & Sensor Capabilities, BLE Communication Basics, Measurement Limitations, Clinical Safety & Escalation, Fairness & Responsible AI, Human Oversight.

---

## 1. Your Exact Role & Story
You explain **how physical hardware works honestly** (without overselling consumer smartwatches as medical monitors) and **how responsible clinical AI protects patients** (human-in-the-loop, non-diagnostic framing, missing-data safety, fairness across demographics & non-wearable patients).

---

## 2. Core Technical Concepts From Beginner Level
1. **How BLE GATT Works (Plain Language):**  
   Bluetooth Low Energy uses a **GATT** (Generic Attribute Profile) dictionary: a watch advertises **Services** (UUID folders like `0x180F` Battery or `0xFEEA` proprietary MoYoung service) containing **Characteristics** (fields like `0x2A19` battery %, `0xFEE2` write commands, `0xFEE3` notify streams). Our Android app negotiates packet size (**MTU = 247** bytes), enables notifications (**CCCD `0x2902`**), sends compact byte commands, and reassembles split multi-packet frames (`MoyoungProtocol.kt`).
2. **What Was Actually Verified on Fire-Boltt `FB BSW052` (Hulk, `MOY-OYX3-2.0.4`) vs. What Was NOT:**
   - **Verified Live:** BLE discovery (`0xFEEA` + bonded devices), `TRANSPORT_LE` connection, firmware & battery (`0x2A19`), today's/yesterday's steps (`0xFEE1`, `0x26`, `0x33 01`, `0x59`), 5-minute periodic HR history (`0x35`), stored spot HR/SpO2 (`0xAB 00`/`02`), experimental on-demand SpO2 (`0x6B 00`), clean disconnect/reconnect, incremental deduplication (`32` hardware-test records synced during Android validation).
   - **Explicitly Unverified / NOT Claimed:** Continuous live second-by-second HR streaming (`0x68`/`0x2A37`), non-empty watch sleep stage parsing (`0x32` returned empty), clinical sleep staging / arrhythmia diagnosis.
   - **Real-world constraint discovered:** Watch stops BLE advertising while actively linked to vendor app (`Da Fit`).
3. **Clinical Measurement Caveats Built Into `recovery_engine.py`:**
   - **Missing != Zero:** Missing steps/SpO2 must be flagged as *"absent sensor window"*, NOT `0 steps` (which falsely looks like immobilization!).
   - **Quiet vs. Mixed HR:** Watch HR recorded during walking cannot be treated as resting heart rate (`ambulatory_hr_bpm` vs `resting_hr_bpm`).
   - **Movement Sleep != Polysomnography:** Sleep estimates include explicit disclaimer against clinical sleep staging.
   - **Non-Emergency Positioning:** Patient app displays *"Follow-up support only — NOT an emergency service"* on every screen.
4. **Hard Isolation of Personal Measurements:**  
   `hardware_test` records from our physical smartwatch NEVER enter the `25k` synthetic dataset, CatBoost training, `submission/H3_predictions.csv`, clinical agent tasks (`agent_result = None`), or the hospital operational queue (`/wearables/priority-queue`).
5. **Responsible AI & Fairness (`impact_and_fairness.py`):**
   - Required audit across **age, sex, payer type**. Calibration greatly lowered overprediction error (`75+` ECE `0.148 -> 0.036` dev), though small payer strata (`CGHS/ESIS`, `Employer/Corporate`) retain wide uncertainty intervals.
   - Simulated `<40` call-list quota (`floor5`) raised `<40` share (`7.08% -> 10.62%`) but failed to raise `<40` recall (`26.83%`).
   - **Wearable Equity Rule:** Patients without a smartwatch or smartphone retain 100% of standard CatBoost discharge prioritization—wearable access never penalizes non-wearable patients.

---

## 3. Exact Files Connected to Your Ownership
- Hardware Protocol & Compatibility: `FULL_CODE/patient_app/app/src/main/java/com/hc03/patient/wearable/MoyoungProtocol.kt`, `MoyoungBleAdapter.kt`, `FULL_CODE/docs/DEVICE_COMPATIBILITY_AND_LICENSING.md`
- Recovery Guardrails & Safety: `FULL_CODE/src/h3_readmission/wearables/recovery_engine.py`, `FULL_CODE/src/h3_readmission/safety.py`
- Licensing Transparency: OpenWrist **MIT** copyright notice preserved in `MoyoungProtocol.kt`; **zero** AGPL-3.0 (`Gadgetbridge`) or unlicensed (`DaFit_open`) code copied.

---

## 4. Tough Jury Questions for Laasya
- *Q: How accurate is a ₹1,500–₹2,000 smartwatch SpO2 or HR sensor for hospital care?* -> "Consumer fitness watches are NOT medical-grade pulse oximeters and lack regulatory clearance. That is why every output is gated as an **unvalidated operational review signal** requiring human clinician verification, never an autonomous diagnosis or emergency alert."
- *Q: What if the patient takes the watch off or leaves it uncharged?* -> "`coverage` detects stale data (`>24h`), low battery, and missing days explicitly as verification prompts rather than assuming normal status."
- *Q: Can our system be hacked into connecting any smartwatch on the market?* -> "No—and we never claim it. Our `WearableAdapter` explicitly restricts direct BLE support to verified MoYoung `0xFEEA` watches and standard GATT health services (`0x180D`), plus OS-mediated Android Health Connect."
