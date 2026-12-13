# Fairness Metric Verification — ZENITH'26 HC-03

## 1. Policy Simulation Recall Audit
In `FULL_CODE/src/h3_readmission/impact_and_fairness.py`, the `floor5_u40` counterfactual allocation policy reserves 5 slots per week for `<40` patients and fills the remaining `45` slots by calibrated risk.
- **Verified Code Behavior:** Subgroup recall (`floor5_u40_recall50`) is recalculated directly from the counterfactual selection mask `sel_floor`: `(sel_floor[m] * y_h[m]).sum() / npos`.
- **Why `<40` Recall Remained `0.2683` on Holdout:** The additional `<40` patients brought onto the call list by the floor-5 rule (increasing `<40` call-list share from `0.0708` to `0.1062`) happened to be true negatives (`unplanned_30d == 0`).

## 2. Regression Test Proof (`test_phase6.py`)
`test_fairness_allocation_recall_recalculates_from_selected_patients` constructs a 4-patient manually verifiable fixture (`E1`–`E4`) where `<40` positive `E2` sits below the top-2 threshold and `75+` positive `E3` sits above it:
- Top-2 policy: `<40` recall = `0.0`, `75+` recall = `1.0`.
- Floor-2 `<40` policy: `<40` recall = `1.0`, `75+` recall = `0.0`.
This proves the allocation recall calculation responds accurately to newly selected positive patients.

## 3. Clinical & Fairness Boundaries
- Official risk probabilities are **not** modified to force demographic parity.
- Fairness mitigation remains an operational allocation policy trade-off documented transparently in the Fairness Observatory.
