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

### Locked Holdout Calibration (`phase2_final_evaluation_and_production.json`, `n=2,850`) vs. Dev Audit (`phase2_fairness_and_stress.json`)
- **Calibration Improvements:** Index-prior calibration sharply reduced subgroup overprediction (`ECE` across sex: F `0.0554 -> 0.0109` on dev, `0.0139` on locked holdout; M `0.0318` locked holdout; age `75+` dev `0.148 -> 0.036`, locked `0.0575`; `Self-pay` dev `0.0505 -> 0.0149`, locked `0.0235`).
- **Residual Disparities & Small Sample Uncertainty:** Smaller groups (`CGHS/ESIS` `n=93` locked, `10` unplanned; `Employer/Corporate` `n=117`, `6` unplanned) show wide 95% bootstrap CIs (`Recall@50` CIs spanning `0.0–1.0` on small strata).
- **Honest Mitigation Result (`phase3_cds_summary.json`):**
  - Enforcing a simulated under-40 minimum outreach floor (`floor5`) increased `<40` share of the call list from **`7.08%`** to **`10.62%`**, **without improving `<40` recall (`26.83% -> 26.83%` unchanged)**!
  - **Key Insight:** Selection parity (quota share) is NOT equal to outcome recall because younger adults had lower base event rate (`3.27%` locked holdout) and displacing higher-risk older cohorts trades off overall unplanned events captured per 50 weekly calls. We report this transparently instead of claiming fairness "solved."
- **Wearable Access Inclusion:**
  - Patients without wearables, with poor connectivity, or who decline monitoring retain full CatBoost + nurse/pharmacist standard prioritization (`worklists` official & operational rankings are untouched by wearable enrollment). `/wearables/priority-queue` audits `wearable_top_rate` vs `non_wearable_top_rate`.

---

## 3. Scenario-Based Impact Analysis (`phase3_cds_summary.json`)

Across all `26` test discharge weeks (`50` unique patients/week = **`1,300` outreach selections**), the sum of calibrated discharge readmission probabilities is **`212.018` expected unplanned readmissions** within those 1,300 selected patients.

$$\text{Estimated Readmissions Averted} = \sum_{i \in \text{Selected}} \hat{p}_i \times P(\text{Successful Contact}) \times \text{Assumed RRR}$$

| Hypothetical Scenario (26 Weeks) | `P(Contact)` | Assumed `RRR` | Est. Readmissions Averted | Avg / Week |
| :--- | :---: | :---: | :---: | :---: |
| **Conservative** | `0.65` | `12%` (`0.12`) | **`16.537`** (~`16.54`) | `0.636` |
| **Moderate** | `0.75` | `18%` (`0.18`) | **`28.622`** (~`28.62`) | `1.101` |
| **Optimistic** | `0.85` | `25%` (`0.25`) | **`45.054`** (~`45.05`) | `1.733` |

*(Strict Disclaimers: These are transparent mathematical planning scenarios, NOT observed clinical outcomes. Secondary tasks on the same patient are never double-counted. Wearable recovery monitoring has **not** been clinically proven to increase `RRR` beyond these baseline assumptions.)*
