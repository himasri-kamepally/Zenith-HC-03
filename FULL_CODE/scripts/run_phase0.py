"""Single reproducible entry point for ZENITH'26 HC-03 Phase 0."""

from __future__ import annotations

import json
from pathlib import Path

from h3_readmission.baseline_repro import reproduce_baseline
from h3_readmission.config import get_paths
from h3_readmission.data_audit import run_data_audit
from h3_readmission.validation import summarize_validation_splits


def main() -> None:
    paths = get_paths()
    print("[1/3] Running comprehensive EDA & data quality audit...")
    audit = run_data_audit(paths)
    print(f"  -> Train: {audit['dimensions']['train_rows']} rows, Test: {audit['dimensions']['test_rows']} rows")

    print("[2/3] Reproducing official baseline & test-like validation...")
    base = reproduce_baseline(paths)
    print(f"  -> OOF Primary Score: {base['grouped_oof']['primary_score']:.6f}")
    print(f"  -> Temporal Val Primary Score: {base['organizer_test_like_val']['primary_score']:.6f}")

    print("[3/3] Generating validation split statistics...")
    val = summarize_validation_splits(paths)
    print(f"  -> Strict Holdout entities: {val['strict_entity_temporal_with_holdout']['protected_holdout']['n_encounters']}")
    print("Phase 0 pipeline complete. Reports saved under FULL_CODE/reports/.")


if __name__ == "__main__":
    main()
