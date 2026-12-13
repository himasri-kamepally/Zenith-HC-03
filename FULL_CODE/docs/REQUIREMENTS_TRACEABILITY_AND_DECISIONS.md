# ZENITH'26 HC-03 — Official Requirements Traceability Checklist & Decision Log

---

## 1. Official Requirements Traceability Checklist

| Requirement / Constraint | Source | Phase 0 Status | Evidence / Artifact |
|---|---|---|---|
| Predict `unplanned_30d` (planned = 0) | Official README / `evaluate.py` | Verified & Enforced | `data_audit_summary.json`, `test_label_alignment` |
| Do not modify original datasets or `evaluate.py` | Problem Guidelines | Verified | `H3_30Day_Readmission_Risk/` untouched |
| `README.md` at project root | Official Submission Spec | Complete | Root `README.md` |
| `FULL_CODE/` containing all code | Official Submission Spec | Complete | `FULL_CODE/src/h3_readmission/`, `tests/`, `scripts/` |
| `submission/H3_predictions.csv` (5,486 rows, `[0,1]`) | Official Submission Spec | Verified | `submission/H3_predictions.csv` passes `evaluate.py` |
| `.gitignore` excluding `data/`, `models/`, `.env`, `.venv/`, `node_modules/` while keeping `submission/` | Official Submission Spec | Complete | `.gitignore` |
| Offline inference, no external AI APIs, no real patient data | Problem Statement | Enforced | 100% local Python stack |
| Reproduce official baseline OOF (0.444042) & temporal val (0.380277) | Phase 0 Objective | Complete | `baseline_reproduction.json` (exact 6-decimal match) |
| Calibrated probabilities (ECE 10 equal-mass bins) | `evaluate.py` / Rubric | Framework Ready | `experiment_framework.py` (`sigmoid`/`isotonic`) |
| Per-patient nurse-actionable risk drivers | Problem Statement | Planned (Phase 1+) | Feature plan maps meds, follow-up, prior admits |
| Bias audit across `age_band`, `sex`, `payer_type` | Problem Statement (Required) | Baseline Audited | Subgroup tables in `baseline_repro.py` & `evaluate.py` |
| One-page "Monday morning call list" (50/week) + averted estimate | Problem Statement | Planned (Phase 2) | Weekly capacity `K_PER_WEEK=50` tracked |
| **Stretch:** Specific intervention mapping (pharmacist vs home visit vs appt) | Problem Statement | Planned (Phase 2) | Feature interactions designed for intervention routing |

---

## 2. Key Technical Decisions Log (Phase 0)

1. **Isolated `.venv` with Python 3.14 + `scikit-learn`, `pandas`, `numpy`, `scipy`, `matplotlib`, `seaborn`, `pytest`, `pyyaml`, `ruff`:** Ensures reproducible, offline-capable local execution without polluting global Python.
2. **100% Deterministic ICD-10 Normalization:** Combined WHO `icd10_reference.csv` with dotless recovery, legacy WHO mapping (`A90`→`A97.9`, `A91`→`A97.1`), description disambiguation, and 157 clinical abbreviations—achieving 100.00% mapping across all 25,530 train+test encounters.
3. **Rule-Based Lab Unit Normalization + Missingness Flags:** Preserved `*_is_missing` flags before any imputation (capturing strong informative missingness in `albumin_g_dl` and `days_since_last_discharge`), and deterministically converted g/L, µmol/L, IFCC mmol/mol, cells/µL, and slipped-decimal Na+/K+ values.
4. **Conservative Union-Find Deduplication (`entity_patient_id`):** Required exact `(admit_date, discharge_date, sex, department, primary_dx_norm)` + zero conflicting labs, preventing false merges of unrelated patients while catching 454 train and 142 test duplicate pairs.
5. **Strict Entity-Separated Temporal Validation + Protected Holdout:** Addressed the 14-entity duplicate leakage and 30-day outcome availability window missing from the naive 6-month split, locking `2025-03-03`..`2025-06-01` (2,848 encounters) as a Protected Final Holdout.
