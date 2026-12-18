# HC-03 — Clinical Safety, Fairness Audit & Scenario Impact Report

## 1. Clinical Responsibility & Hard Safety Boundaries

- **Positioning:** Strictly **clinician-assisting decision support** (`"Clinical Decision Support Only"`), NOT autonomous diagnosis, prescribing, or emergency triage.
- **Explicit Guardrails:**
  - Every prediction carries confidence/limitations warnings and highlights missing labs or missing follow-up documentation.
  - Escalation safety flags (`LAMA / DAMA`, `WBC > 20` / critical labs, missed discharge follow-up) route to human review.
  - Patient Android app displays a permanent non-emergency banner and excludes unverified live continuous HR streaming or clinical sleep staging.
  - **Not Hospital-Ready:** Built solely on ZENITH'26 synthetic data; lacks clinical trials, hospital EHR SSO, HIPAA/DISHA certification, and prospective longitudinal validation.

---

## 2. Fairness Audit (`age_band`, `sex`, `payer_type`) & Mitigation Honesty

### Out-of-Sample Fairness Audit (`26w first_stay` OOS, `n=5,474`, `647` unplanned, `h3_prod_v1.1.0`)
- **Calibration Across Subgroups (`phase2_final_evaluation_and_production.json`):** `first_stay` OOF Platt calibration aligns mean predicted probability closely with observed outcomes across sex (`F`: `0.0900` obs vs `0.0877` pred, `ECE 0.0093`; `M`: `0.1632` obs vs `0.1567` pred, `ECE 0.0171`), age (`<40`: `0.0505` vs `0.0491`, `ECE 0.0126`; `40-59`: `0.1413` vs `0.1371`, `ECE 0.0341`; `60-74`: `0.1594` vs `0.1705`, `ECE 0.0278`; `75+`: `0.2291` vs `0.1970`, `ECE 0.0414`), and large payer strata (`PM-JAY`: `ECE 0.0216`; `Self-pay`: `ECE 0.0131`).
- **Residual Disparities & Small Sample Uncertainty (`phase2_fairness_and_stress.json`):** Smaller payer groups (`CGHS/ESIS` `n=180`, `16` unplanned; `Employer/Corporate` `n=231`, `19` unplanned; `Private insurance` `n=256`, `18` unplanned) show wider 95% bootstrap CIs and higher ECE (`0.0511` / `0.0287` / `0.0305`).
- **Transparent Allocation Policy Comparison (`phase3_cds_summary.json`):**
  - `unconstrained_top50`: `53.28%` weekly mean `Recall@50` (`338.0` unplanned readmissions reached out of `647`), `<40` recall `25.42%` (`7.85%` call share).
  - `floor5_u40` (min `5` `<40`/week): raised `<40` recall to **`31.36%`** (`10.69%` share) and `340.0` total reached (`+2.0`, `53.60%` weekly mean).
  - `floor8_u40` (min `8` `<40`/week): raised `<40` recall to **`40.68%`** (`16.00%` share) and `342.0` total reached (`+4.0`, `54.01%` weekly mean).
  - `proportional_age_quotas` (demographic parity): raised `<40` recall to `60.17%` (`42.62%` share) **at a severe cost of `-39.0` overall unplanned readmissions reached (`299.0` vs `338.0`, weekly mean `47.00%`)** because `<40` encounters have a `5.05%` base rate vs `22.91%` in `75+`. Official `submission/H3_predictions.csv` uses unmodified calibrated probabilities (`unconstrained_top50` fairness baseline preserved).
- **Wearable Access Inclusion:**
  - Patients without wearables, with poor connectivity, or who decline monitoring retain full CatBoost + nurse/pharmacist standard prioritization (`worklists` official & operational rankings are untouched by wearable enrollment). `/wearables/priority-queue` audits `wearable_top_rate` vs `non_wearable_top_rate`.

---

## 3. Scenario-Based Impact Analysis (`phase3_cds_summary.json`, `h3_prod_v1.1.0`)

Across all `26` test discharge weeks (`50` unique patients/week = **`1,300` outreach selections**), the sum of calibrated discharge readmission probabilities (`h3_prod_v1.1.0`) is **`388.426` expected unplanned readmissions** within those 1,300 selected patients.

$$\text{Estimated Readmissions Averted} = \sum_{i \in \text{Selected}} \hat{p}_i \times P(\text{Successful Contact}) \times \text{Assumed RRR}$$

| Hypothetical Scenario (26 Weeks) | `P(Contact)` | Assumed `RRR` | Est. Readmissions Averted | Avg / Week |
| :--- | :---: | :---: | :---: | :---: |
| **Conservative** | `0.65` | `12%` (`0.12`) | **`30.297`** | `1.165` |
| **Moderate** | `0.75` | `18%` (`0.18`) | **`52.438`** | `2.017` |
| **Optimistic** | `0.85` | `25%` (`0.25`) | **`82.541`** | `3.175` |

*(Strict Disclaimers: These are transparent mathematical planning scenarios, NOT observed clinical outcomes. Secondary tasks on the same patient are never double-counted. Wearable recovery monitoring has **not** been clinically proven to increase `RRR` beyond these baseline assumptions.)*
