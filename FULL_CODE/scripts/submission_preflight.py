"""Submission preflight & clean-room reproducibility verification for ZENITH'26 HC-03."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from h3_readmission.config import get_paths
from h3_readmission.engine import ProductionReadmissionEngine, sha256_file

FROZEN_SUBMISSION_SHA256 = "6467c9a42d27ae3cab3b959647f4817ed71b5f54ee4d8bf6ba15d6bad700dab2"
FROZEN_SUBMISSION_LF_SHA256 = "3c7e70a2da887776bc5bf4748087723886a094b493a664b01bc95c5f36506b21"
OFFICIAL_EVALUATOR_SHA256 = "85aa5ffbd6c48e58c98b146f2dd62085fc8eca5f35473b1ae707a49c84ffbe63"
FROZEN_MODEL_SHA256 = "305e9ceae6c50e142613f7fcacff69c810954e1bbde8e3a4f1cf920257adc986"


def main() -> int:
    paths = get_paths()
    root = paths.project_root
    checks: dict[str, object] = {}

    # 1. Required files
    req_paths = {
        "readme": root / "README.md",
        "gitignore": root / ".gitignore",
        "submission_csv": paths.submission_csv,
        "full_code_dir": paths.full_code_root,
        "frontend_dist": paths.full_code_root / "frontend" / "dist" / "index.html",
        "model_joblib": root / "models" / "production" / "production_model.joblib",
        "model_manifest": root / "models" / "production" / "manifest.json",
    }
    checks["required_files"] = {k: p.exists() for k, p in req_paths.items()}

    # 2. .gitignore rules
    gi = req_paths["gitignore"].read_text(encoding="utf-8") if req_paths["gitignore"].exists() else ""
    checks["gitignore_patterns"] = {
        pat: (pat in gi) for pat in ["data/", "models/", ".env", ".venv/", "node_modules/"]
    }

    # 3. Submission CSV validation & exact match against frozen model
    sub_df = pd.read_csv(paths.submission_csv, dtype={"encounter_id": str})
    test_df = pd.read_csv(paths.test_csv, dtype={"encounter_id": str})
    engine = ProductionReadmissionEngine.load(root / "models" / "production", icd10_csv=paths.icd10_csv)
    if list(sub_df.columns) != ["encounter_id", "risk_score"]:
        raise SystemExit("The submission must have encounter_id and risk_score columns in that order.")
    valid_ids = (
        len(sub_df) == len(test_df) == 5486
        and sub_df["encounter_id"].is_unique
        and set(sub_df["encounter_id"]) == set(test_df["encounter_id"])
    )
    scores = pd.to_numeric(sub_df["risk_score"], errors="coerce")
    valid_scores = bool(scores.notna().all() and scores.between(0.0, 1.0).all())
    if not valid_ids or not valid_scores:
        raise SystemExit("Invalid submission IDs or score values.")
    preds = engine.predict_batch(test_df, harmonize_duplicates=True)

    merged = sub_df.merge(
        preds[["encounter_id", "risk_score"]], on="encounter_id", suffixes=("_sub", "_live")
    )
    max_diff = (
        float(np.max(np.abs(merged["risk_score_sub"] - merged["risk_score_live"])))
        if len(merged) == len(test_df)
        else -1.0
    )
    checks["submission_validation"] = {
        "rows": len(sub_df),
        "expected_rows": len(test_df),
        "columns": list(sub_df.columns),
        "nan_count": int(sub_df.isna().sum().sum()),
        "min_prob": float(sub_df["risk_score"].min()),
        "max_prob": float(sub_df["risk_score"].max()),
        "exact_id_match": valid_ids,
        "max_abs_diff_vs_frozen_engine": max_diff,
        "submission_sha256": sha256_file(paths.submission_csv),
        "model_sha256": sha256_file(req_paths["model_joblib"]),
        "evaluate_sha256": sha256_file(paths.official_evaluator),
    }

    integrity = checks["submission_validation"]
    integrity["submission_matches_frozen_sha256"] = integrity["submission_sha256"] == FROZEN_SUBMISSION_SHA256
    csv_normalized = paths.submission_csv.read_bytes().replace(b"\r\n", b"\n")
    integrity["submission_content_matches_frozen"] = (
        hashlib.sha256(csv_normalized).hexdigest() == FROZEN_SUBMISSION_LF_SHA256
    )
    integrity["model_matches_frozen_sha256"] = integrity["model_sha256"] == FROZEN_MODEL_SHA256
    integrity["official_evaluator_matches_sha256"] = integrity["evaluate_sha256"] == OFFICIAL_EVALUATOR_SHA256

    # 4. Git status & permitted root structure check
    git_proc = subprocess.run(
        ["git", "status", "--short"], cwd=root, capture_output=True, text=True, check=False
    )
    checks["git_initialized"] = git_proc.returncode == 0
    checks["git_note"] = git_proc.stderr.strip() if git_proc.returncode != 0 else "Git repository active"

    permitted_roots = {"README.md", ".gitignore", "submission", "FULL_CODE", "LICENSE"}
    ls_proc = subprocess.run(
        ["git", "ls-tree", "--name-only", "HEAD"], cwd=root, capture_output=True, text=True, check=False
    )
    tracked_roots = (
        {line.strip() for line in ls_proc.stdout.splitlines() if line.strip()}
        if ls_proc.returncode == 0
        else set()
    )
    unexpected_roots = sorted(tracked_roots - permitted_roots)
    checks["root_structure_compliant"] = {
        "tracked_roots": sorted(tracked_roots),
        "unexpected_roots": unexpected_roots,
        "passed": len(unexpected_roots) == 0
        and {"README.md", ".gitignore", "submission", "FULL_CODE"}.issubset(tracked_roots),
    }

    # 5. Clean-room isolated directory reproducibility test
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        clean_root = Path(tmp) / "clean_clone"
        clean_root.mkdir(parents=True)
        shutil.copy2(root / "README.md", clean_root / "README.md")
        shutil.copy2(root / ".gitignore", clean_root / ".gitignore")
        shutil.copytree(paths.full_code_root / "src", clean_root / "FULL_CODE" / "src")
        shutil.copytree(paths.full_code_root / "configs", clean_root / "FULL_CODE" / "configs")
        shutil.copytree(root / "models" / "production", clean_root / "models" / "production")

        clean_engine = ProductionReadmissionEngine.load(
            clean_root / "models" / "production", icd10_csv=paths.icd10_csv
        )
        clean_preds = clean_engine.predict_batch(test_df, harmonize_duplicates=True)
        clean_diff = float(
            np.max(
                np.abs(
                    sub_df.sort_values("encounter_id")["risk_score"].to_numpy()
                    - clean_preds.sort_values("encounter_id")["risk_score"].to_numpy()
                )
            )
        )
        checks["clean_room_reproducibility"] = {
            "passed": clean_diff < 1e-12,
            "max_abs_diff": clean_diff,
            "rows_predicted": len(clean_preds),
        }

    out_path = paths.reports_dir / "phase6_submission_preflight.json"
    out_path.write_text(json.dumps(checks, indent=2), encoding="utf-8")
    print(json.dumps(checks, indent=2))
    passed = (
        all(checks["required_files"].values())
        and integrity["submission_content_matches_frozen"]
        and integrity["official_evaluator_matches_sha256"]
        and 0.0 <= max_diff < 1e-12
        and checks["root_structure_compliant"]["passed"]
        and checks["clean_room_reproducibility"]["passed"]
    )
    if not passed:
        print("Submission preflight failed. Review the checks above.", file=sys.stderr)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
