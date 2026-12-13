# Product & Impact Briefing — Manaswi

## Role & Ownership
- Chandrapuri District Hospital resource constraint framing (2 nurses + 1 pharmacist, 50 patients/week), Monday Morning Call List UX, staff workload balancing, scenario-based impact estimation, and jury narrative.

## Key Product Highlights
1. **Actionable Workbench:** Built around the Monday Morning Call List (`/call-list`) with 1-page landscape PDF and CSV exports, waitlist visibility (`15` reserve patients), and an integrated Patient Intelligence Drawer.
2. **Workload Clarity:** Distinguishes unique patients selected (`<= 50`) from total intervention tasks and tracks pending review, approved, deferred, and simulated completed actions.
3. **Honest Impact Formula:** `Estimated readmissions averted = sum(calibrated_risk) × P(contact_success) × assumed_RRR`, with conservative, moderate, optimistic, and custom scenarios—explicitly labeled as hypothetical projections, not observed outcomes.
4. **Configurable Operations:** Capacity (`default=50`), nurse count, and pharmacist availability can be adjusted in Configuration (`/config`) without altering already-approved historical worklists.
