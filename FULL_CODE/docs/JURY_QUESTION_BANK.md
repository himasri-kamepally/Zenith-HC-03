# Jury Question Bank — ZENITH'26 HC-03

1. **Q: How do you prevent data leakage?**
   - **A:** All 95 features are strictly discharge-time (`admit_date` through `discharge_date`). Future outcomes (`readmitted_30d`, `readmission_type`) and post-discharge encounters are excluded. Patient entities are grouped across splits with a 30-day outcome maturity buffer (`validation.py`), and calibration is fitted only on development data.
2. **Q: Why is your locked holdout called "semi-independent"?**
   - **A:** Because Phase 1 aggregate OOF and six-month development comparisons exposed some historical records. We disclose this honestly (`PHASE2_OPTIMIZATION_AND_SELECTION_REPORT.md`) and treat the organizers' hidden test as the only fully independent final evaluation.
3. **Q: Why did you choose CatBoost over LightGBM or an ensemble?**
   - **A:** CatBoost (`depth=4`, `l2_leaf_reg=10`, `lr=0.03`, `700` iterations) delivered the best combination of primary score (`0.492326`), calibration (`ECE=0.014651` after index-prior intercept calibration), native categorical/missing handling, and reproducibility without ensemble complexity.
4. **Q: Does SHAP prove what caused a patient's readmission?**
   - **A:** No. TreeSHAP values are displayed in raw log-odds space and explicitly labeled as statistical model associations, never causal proof or medical diagnoses.
5. **Q: What happens if the pharmacist is unavailable?**
   - **A:** Medication reconciliation tasks are routed to `DEFERRED-PHARMACIST` (`27/27` verified in QA), never reassigned to nurses.
6. **Q: Are your impact numbers observed hospital outcomes?**
   - **A:** No. They are transparent scenario-based estimates (`sum(risk) × contact_success_prob × assumed_RRR`) with conservative, moderate, optimistic, and custom assumptions.
