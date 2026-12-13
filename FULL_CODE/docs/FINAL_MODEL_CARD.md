# Final Model Card — `h3_prod_v1.0.0` (ZENITH'26 HC-03)

- **Model Family:** `CatBoostClassifier` (`depth=4`, `l2_leaf_reg=10`, `learning_rate=0.03`, `iterations=700`)
- **Features:** `95` strictly discharge-time features (demographics, utilization history, normalized ICD-10 diagnoses, procedures, admission/discharge attributes, medication count, follow-up status, cleaned labs, missingness & unit-error flags).
- **Calibration:** Index-prior intercept calibration.
- **Post-Processing:** HIGH-confidence same-stay duplicate score harmonization (`harmonize_duplicates=True`).
- **Training Data:** `20,044` labeled synthetic encounters.
- **Locked Evaluation (Semi-Independent):** Primary `0.492326` (vs baseline `0.404629`), AUC-PR `0.228145`, Recall@50 `0.575924`, ECE `0.014651`, ROC-AUC `0.778105`, Brier `0.064579`.
- **Artifact SHA-256:** `0684f7f5f38fd3198e32f718fb006c382f9a0fbd4adaffce90659c4bf219ea7d`
- **Intended Use & Limitations:** Prototype clinical decision-support for Chandrapuri District Hospital (`50` patients/week). Not an emergency triage tool, not causal, and not approved for real patient care.
