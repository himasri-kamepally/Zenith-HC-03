"""Independent verification script: load trained Phase 1 artifacts and run offline batch + single-patient inference."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from h3_readmission.config import get_paths
from h3_readmission.features import engineer_features
from h3_readmission.modeling import NativeBoosterWrapper
from h3_readmission.preprocessing import preprocess_dataframe


def predict_from_artifact(artifact_path: Path, raw_df: pd.DataFrame) -> np.ndarray:
    bundle = joblib.load(artifact_path)
    model = bundle["model"]
    fcols = bundle["feature_cols"]
    clean_df, _ = preprocess_dataframe(raw_df)
    feat_df = engineer_features(clean_df)
    if isinstance(model, NativeBoosterWrapper):
        probs = model.predict_proba(feat_df)[:, 1]
    else:
        probs = model.predict_proba(feat_df[fcols])[:, 1]
    return np.clip(probs, 0.0, 1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify trained H3 model artifact offline")
    parser.add_argument("--model", default="lightgbm", help="Model artifact stem under models/phase1/")
    args = parser.parse_args()

    paths = get_paths()
    artifact_path = paths.project_root / "models" / "phase1" / f"{args.model}.joblib"
    if not artifact_path.exists():
        raise FileNotFoundError(f"Model artifact not found: {artifact_path}. Run modeling.py first.")

    bundle = joblib.load(artifact_path)
    test_df = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})

    # 1. Batch inference on test.csv
    t0 = time.perf_counter()
    batch_probs = predict_from_artifact(artifact_path, test_df)
    dt_batch = (time.perf_counter() - t0) * 1000.0

    # 2. Single-patient synthetic inference (first row of test)
    single_row = test_df.iloc[[0]].copy()
    t1 = time.perf_counter()
    single_prob = predict_from_artifact(artifact_path, single_row)
    dt_single = (time.perf_counter() - t1) * 1000.0

    diff = float(abs(batch_probs[0] - single_prob[0]))
    report = {
        "model_name": bundle["model_name"],
        "n_features": len(bundle["feature_cols"]),
        "seed": bundle["seed"],
        "artifact_size_kb": round(artifact_path.stat().st_size / 1024.0, 1),
        "test_rows_predicted": int(len(batch_probs)),
        "batch_inference_ms": round(dt_batch, 2),
        "single_patient_inference_ms": round(dt_single, 2),
        "batch_vs_single_abs_diff": round(diff, 9),
        "prob_min": round(float(batch_probs.min()), 6),
        "prob_mean": round(float(batch_probs.mean()), 6),
        "prob_max": round(float(batch_probs.max()), 6),
        "all_finite_in_0_1": bool(np.isfinite(batch_probs).all() and (batch_probs >= 0).all() and (batch_probs <= 1).all()),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
