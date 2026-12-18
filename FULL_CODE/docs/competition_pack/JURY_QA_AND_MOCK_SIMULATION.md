# HC-03 — Master Jury Question Bank, Mock Jury Rounds & Revision Cheat Sheet

---

## Part A: Concise Master Jury Question Bank (All 37 Questions)

### Machine Learning & Validation
1. **Why CatBoost?** Native ordered handling of high-cardinality clinical categoricals (`primary_dx_cat3`, `department`, `payer_type`) and missingness without OHE bloat; scored highest strict calibrated dev primary (`0.481044`) across 7 benchmarked families. *Limitation:* Slightly slower fit (`36s`) than LightGBM (`1.2s`), immaterial for periodic retraining.
2. **Why not a neural network?** On `20,044` tabular healthcare rows with ~15% sparse missingness and mixed categoricals, shallow GBDTs (`depth=4`) calibrate better, train faster on CPU, and yield exact TreeSHAP values.
3. **Target variable?** `unplanned_30d` (`1` only when `readmission_type == 'unplanned'`, `0` otherwise). Planned returns (`chemo`, staged procedures) equal `0` per `evaluate.py`.
4. **Class imbalance handling?** Kept natural class weights paired with proper scoring metrics (`AUC-PR` + `Recall@50`) + post-hoc index-prior log-odds calibration (`ECE 0.014651`) instead of SMOTE, which distorts predicted probabilities.
5. **Why AUC-PR important?** With ~`6.3%` index unplanned base rate, PR precision vs recall focuses cleanly on the rare positive minority without being inflated by abundant true negatives.
6. **Why accuracy not sufficient?** Predicting `0` everywhere achieves ~`93.7%` accuracy while missing 100% of readmissions (`Recall@50 = 0`).
7. **What does Recall@50 mean?** Fraction of each week's actual unplanned readmissions caught inside the top `50` highest-risk encounters (averaged across weeks).
8. **What does calibration mean?** A `20%` predicted risk means roughly `20` out of `100` similar patients experience an unplanned readmission; measured via 10-bin `ECE`.
9. **Why calibration improved?** Shifting log-odds intercept (`intercept_index_prior`) corrected the mismatch between 18-month encounter training prior (`13.51%`) and test index prior (`~6.31%`), reducing locked holdout ECE ~`64.8%` (`0.041620 -> 0.014651`).
10. **How did you prevent leakage?** Entity-grouped splits (`entity_patient_id`) + strict temporal boundaries + zero post-discharge features in the 95-column schema (`engine.py`).
11. **Was locked holdout truly independent?** *Honest answer: No—it is semi-independent* because earlier Phase 1 aggregate audits touched that cohort (`n=2,850`).
12. **What is your hidden-test score?** **Unknown.** Hidden test labels remain confidential with organizers until grading.
13. **How do you know the model is reproducible?** `python -m h3_readmission.phase2_finalize` deterministically rebuilds `production_model.joblib` (`seed=42`) and reproduces all `5,486` submission probabilities with `max_abs_diff = 0.0`.
14. **How does TreeSHAP work?** Exact polynomial-time Shapley attribution over CatBoost tree paths in raw log-odds units (`shap_log_odds_raw_model`).
15. **Are SHAP values causal?** **No.** They reflect statistical feature associations inside synthetic data, explicitly labeled non-causal in UI & API.

### Wearables, Integration & Responsibility
16. **Why not feed wearables into CatBoost?** CatBoost trained on discharge-only features; mixing live wearable streams without paired outcome labels causes distribution shift and fabricated probabilities.
17. **Does `priority_indicator` represent medical risk?** **No.** It is an unvalidated operational ranking indicator measured in **`pts`** (combining base risk points + longitudinal review signals), never a clinical severity or probability.
18. **How do wearables influence actual decisions?** Drift/check-in evidence triggers `agent_orchestrator` proposals (`escalate_wearable_review` / `prioritize_outreach_addition`), which update operational priority and—when approved by `reviewer` (`apply_to_worklist=True`)—sync into the hospital call list within the `50`-slot cap.
19. **Can every smartwatch connect?** **No.** We directly verified Fire-Boltt `FB BSW052` (`MOY-OYX3-2.0.4`), provide limited standard SIG GATT (`0x180D`) & Android Health Connect adapters, and explicitly block unverified claims (continuous watch HR & watch sleep staging remain unverified).
20. **How accurate is your smartwatch?** Consumer fitness optical sensors are **not medical-grade** and are unvalidated for clinical triage; we treat them strictly as review triggers requiring human clinician verification.
21. **What if patients don't own wearables?** Baseline CatBoost ranking + nurse/pharmacist care preserves full standard outreach (`fairness_allocation_audit` monitors wearable vs non-wearable rates).
22. **How does agent differ from ordinary scripts?** Persistent SQLite task state (`agent_tasks`), event deduplication, bounded tool retries, 13 typed read/check/propose tools, human approval gates, and reactive replanning (`replan_for_environment_change`) when resources change—all executed deterministically offline without claiming generative LLM autonomy.
23. **What if the agent fails or errs?** Transient tool errors retry within `max_retries` and persist as explicit `failed` state with trace; clinical proposals always pause in `awaiting_approval` until a human `clinical_reviewer` approves/defers/rejects.
24. **Can the agent prescribe medication?** **Never.** Hard-prohibited by scope, RBAC, and missing-tool boundaries.
25. **What if the pharmacist is unavailable?** Triggered live in `/config`: agent replans polypharmacy proposals cleanly to `DEFERRED-PHARMACIST`, never reassigning medication reconciliation to ineligible nurses.
26. **How is the 50-patient limit maintained?** Deduplicated unique patient entity counting, worklist cap checks (`409 Conflict` if full when `apply_to_worklist=True`), and non-displacement of approved patients.
27. **What when wearable data is missing?** `RecoveryEngine` separates missing windows from `0` values, flags stale telemetry (`>24h`), and warns clinicians instead of fabricating reassurance.

### Fairness, Governance, Impact & Real-World Limits
28. **What is your fairness mitigation?** Index-prior calibration sharply reduced subgroup overprediction ECE across age (`75+` dev `0.148 -> 0.036`), sex, and payer; we also tested an `<40` allocation floor (`floor5`).
29. **Did mitigation improve `<40` recall?** **Honest answer: No.** Raising `<40` list share from `7.08% -> 10.62%` left `<40` Recall@50 unchanged at **`26.83%`** because lower base risk (`3.27%`) limits capture under fixed `50`-slot capacity.
30. **Have you proven readmissions are prevented?** **No.** Impact numbers (`16.54 / 28.62 / 45.05` across `212.018` expected events in `1,300` calls) are transparent hypothetical planning estimates, not clinical trial results.
31. **How would this work in a real hospital?** Would require ethics/regulatory approval, hospital HL7/FHIR EHR SSO, clinical validation of intervention rules, and prospective cohort labels linking wearables to 30-day outcomes before retraining any dynamic model.
32. **Privacy implications?** Hackathon uses synthetic data exclusively; personal `hardware_test` watch trials are hard-blocked from clinical agent tasks and outreach prioritization, and distributable logs/screenshots are scrubbed of MACs, tokens, and personal vitals.
33. **Needs internet access?** **Zero internet needed.** Backend, CatBoost, SHAP, SQLite, React dist, Android BLE, and local sync all run 100% offline.
34. **What if hardware fails on stage?** Setting `H3_ENABLE_WEARABLES=0` (or using synthetic scenarios in UI) cleanly demonstrates complete Core HC-03 without Bluetooth.
35. **Which parts used AI assistance?** Be candid about AI-assisted scaffolding/coding while demonstrating full team ownership of architecture, tests, metrics, hardware validation, and every line committed.
36. **What remains unvalidated?** Hidden test score, real-hospital clinical efficacy, continuous BLE HR streaming, non-empty watch sleep parsing, longitudinal ML retraining, and real-patient Health Connect export coverage across all vendors.
37. **Why should our solution win?** Strong calibrated ML (`0.492326` vs `0.404629`, exact zero-diff reproducibility), honest scientific disclosures, real physical BLE hardware working end-to-end with an installable Android app, genuine capacity-constrained agent replanning, and modular readiness for on-site surprise constraints.

---

## Part B: Mock Jury Simulation (6 Challenge Rounds)
- **ML Judge:** *"Why did `ECE` drop 64.8% while `AUC-PR` stayed ~0.228?"* -> Explain monotonic logit intercept shift preserves ordering (`AUC-PR`/`Recall@50`) while aligning marginal probability scale (`ECE`).
- **Healthcare Judge:** *"Show me where a nurse might think 90% SpO2 from a consumer watch is an emergency diagnosis."* -> Show prominent banner (`NOT an emergency service`), `"Unvalidated demonstration threshold"`, and reviewer gate.
- **SWE Judge:** *"What stops a patient token from reading another patient's chart or overflowing the 50 list?"* -> Show `auth_patient.py` enrollment-scoped `sub`/`jti` (`403` tested), `409 Conflict` worklist cap test, and `H3_ENABLE_WEARABLES=0` isolation test.
- **Hardware Judge:** *"How do I know your BLE sync wasn't hardcoded?"* -> Show live `FB BSW052` MAC scan/bonded discovery + `MoyoungProtocolTest` JUnit frame assembly/decoding + explicit unverified table (`0x68`/`0x32`).
- **Product Judge:** *"Why should a busy nurse click 5 tabs?"* -> Show `Home` (week status + next action), `Priority patients` (top 50), and single-page Monday morning PDF export; `Agent Activity` / `Model Lab` live cleanly under secondary governance nav.
- **Skeptical Judge:** *"You bolted an Android app and 'agent' onto a CSV challenge!"* -> Tie everything right back to HC-03's stated limitation (*"Post-discharge behavior is unobserved"*): wearables fill the blind spot via a separate unvalidated layer, deterministic agent replans staff bottlenecks (`DEFERRED-PHARMACIST`), and reviewer approval enforces the exact `50`-patient cap.

---

## Part C: Team 60-Second Revision Cheat Sheet
- **Data:** `20,044` train | `5,486` test (`26` wks) | `95` features | Target `unplanned_30d`.
- **Model:** CatBoost (`d=4, iter=700, lr=0.03, l2=10`) + index-prior cal + HIGH dup mean (`282` test rows).
- **Holdout:** Primary `0.404629 -> 0.492326` | AUC-PR `0.228145` | Recall@50 `0.575924` | ECE `0.014651` *(semi-independent; hidden test unknown)*.
- **Constraint:** `50` unique patients/wk | `2` nurses, `1` pharmacist | `DEFERRED-PHARMACIST` boundary | `409` on overflow.
- **Impact:** `212.018` sum risk -> `16.54 / 28.62 / 45.05` hypothetical averted over 26 wks.
- **Fairness:** `<40` floor `7.08%->10.62%` selection share, `26.83%` recall unchanged; non-wearable care preserved.
- **Hardware:** Fire-Boltt `FB BSW052` (`MOY-OYX3-2.0.4`) BLE (`0xFEEA`) verified; live continuous HR & sleep unverified; `hardware_test` isolated.
- **Checks:** `pytest` `40+` passed | Vitest `4` | Android JUnit `4` | `submission_preflight.py` `max_abs_diff = 0.0`.
