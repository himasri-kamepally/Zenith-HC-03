# Healthcare & Responsible AI Briefing — Laasya

## Role & Ownership
- Clinical framing of 30-day unplanned readmission (`unplanned_30d`; planned readmissions count as negatives), literature-informed intervention rules, clinical safety layer, fairness audit, and human-in-the-loop oversight.

## Key Principles to Defend
1. **Decision-Support, Never Autonomous Care:** The system never prescribes, discontinues medication, diagnoses, or replaces emergency triage. Low readmission risk does not mean low clinical urgency.
2. **Evidence-Grounded Rules (`interventions.py`):** Polypharmacy -> Pharmacist medication reconciliation; absent follow-up -> Appointment coordination; missing follow-up -> Verification (not assumed absent); missing labs -> Data-quality warning (not confirmed abnormality). All rules are labeled literature-informed and require independent clinician validation.
3. **Role Safety:** Pharmacist unavailability defers medication tasks (`DEFERRED-PHARMACIST`) instead of assigning them to nurses.
4. **Fairness (`impact_and_fairness.py`):** Subgroup metrics audited across age bands (`<40`, `40-59`, `60-74`, `75+`), sex, and payer. Counterfactual `floor5_u40` increased `<40` share (`0.0708` -> `0.1062`) without altering official risk probabilities.
