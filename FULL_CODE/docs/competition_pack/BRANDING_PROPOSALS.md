# Product Identity & Branding Proposals (Requires Team Decision)

*(Per hackathon guidelines, no brand name is adopted unilaterally without team sign-off, and no name implies affiliation with a real hospital or clinical certification.)*

## Candidate Names

1. **WardBridge** *(Recommended for HC-03 Continuity Focus)*
   - **Reasoning:** Short, plain English, directly bridges inpatient discharge ("Ward") to home post-discharge care coordination ("Bridge") without overclaiming medical certification.
   - **Fit:** *Chandrapuri Hospital · Powered by WardBridge Prototype* (hospital web) / *WardBridge Recovery* (patient app).
2. **PulseSpan 30** *(Continuity + 30-Day Window)*
   - **Reasoning:** Explicitly anchors on the `30-day` unplanned readmission horizon and post-discharge monitoring span, though less focused on pharmacy/social care coordination than WardBridge.
3. **CareTriage 50** *(Constraint-Centered)*
   - **Reasoning:** Highlights the core `50 patients/week` operational constraint immediately in the name, memorable to judges, though slightly rigid if surprise constraints change `K=50`.

## Shared Visual Identity (Implemented Across Web & Android)
- **Palette:** Warm editorial clinical stone (`#F6F4EF` background, `#FFFFFF` elevated panels) + Deep Clinical Teal (`#135D54`) + Restraint Amber (`#8A4408` warnings) + Crisp Alert Crimson (`#B42318` safety escalation only). Zero decorative neon gradients.
- **Typography:** Clean geometric sans for workflow labels paired with tabular monospace (`tabular-nums`) for probabilities, ranks, SHA-256 audit hashes, and priority points (`pts`).
- **Consistency:** Android Compose theme (`PatientAppTheme.kt`) shares identical `PaperBg`, `DeepTeal`, `WarnAmber`, and `DangerRed` tokens with `clinical.css`, unifying both apps under one calm healthcare aesthetic.
