# Teammate Briefing — ZENITH'26 HC-03 (End of Phase 3: Care-Coordination Engine)

We turned our frozen CatBoost model (`h3_prod_v1.0.0`) into a complete, offline **Clinical Decision Support (CDS)** backend service layer! Here is what every module does and how Phase 4 (API + UI) will plug right into it.

---

## 1. What We Built in Phase 3
1. **Patient Intelligence & Explanations (`patient_intelligence.py`):**
   - Takes raw discharge CSVs/records and outputs a clean `PatientIntelligenceRecord` separating **observed facts**, **TreeSHAP risk contributors** (non-causal!), **missing/uncertain info**, and **care-coordination opportunities**.
2. **Evidence-Backed Intervention Rules (`interventions.py`):**
   - Deterministic rules (`RULE-INT-001`..`007`): e.g., `>=8` meds → **Pharmacist medication reconciliation**; no follow-up → **Follow-up coordination**; blank follow-up → **Verification/clarification** (never assumes no appointment exists!); LAMA/DAMA → **Clinician escalation**. Every rule requires human review.
3. **Clinical Safety Layer (`safety.py`):**
   - Independent of the ML score: flags critical labs (`Hb < 7.0`, `K+ > 5.5`, `Na+ < 125`, `Cr > 3.0`), LAMA/DAMA, ambiguous creatinine, and `MEDIUM`-confidence duplicate identities.
4. **Weekly Prioritization & 1-Page Call List (`prioritization.py` & `call_list.py`):**
   - **Operational mode** picks up to **50 unique patients/week** (collapsing `HIGH`-confidence duplicate stays so we don't waste a nurse's call!), assigns `Nurse-1`, `Nurse-2`, and `Pharmacist-1`, and exports a **1-page printable PDF + CSV**.
5. **Persistent Workflow & Audit Log (`workflow.py`):**
   - SQLite state machine (`pending_review` → `approved` → `assigned` → `contact_attempted` → `contact_completed` → `intervention_completed`) with a tamper-evident SHA-256 audit log.
6. **Impact & Fairness (`impact_and_fairness.py`):**
   - Scenario-based readmissions averted (`16.5` conservative / `28.6` moderate / `45.1` optimistic over 26 weeks) with zero double-counting.

---

## 2. Ready for Phase 4 (Backend API & Frontend UI)
All parameters live in `FULL_CODE/configs/cds_config.yaml`—if a hackathon-day surprise changes weekly capacity (`50` → `35`) or makes the pharmacist unavailable, changing 1 line in config adapts the entire system automatically!
