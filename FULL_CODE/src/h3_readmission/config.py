"""Configuration and path resolution for H3 Readmission Risk."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

FULL_CODE_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = FULL_CODE_ROOT.parent


@dataclass(frozen=True)
class ProjectPaths:
    project_root: Path
    full_code_root: Path
    pack_dir: Path
    train_csv: Path
    train_labels_csv: Path
    test_csv: Path
    icd10_csv: Path
    official_evaluator: Path
    official_baseline: Path
    reports_dir: Path
    figures_dir: Path
    docs_dir: Path
    submission_csv: Path


def load_config(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (FULL_CODE_ROOT / "configs" / "phase0_config.yaml")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_paths(config: dict[str, Any] | None = None) -> ProjectPaths:
    cfg = config or load_config()
    p = cfg["paths"]
    return ProjectPaths(
        project_root=PROJECT_ROOT,
        full_code_root=FULL_CODE_ROOT,
        pack_dir=(FULL_CODE_ROOT / p["pack_dir"]).resolve(),
        train_csv=(FULL_CODE_ROOT / p["train_csv"]).resolve(),
        train_labels_csv=(FULL_CODE_ROOT / p["train_labels_csv"]).resolve(),
        test_csv=(FULL_CODE_ROOT / p["test_csv"]).resolve(),
        icd10_csv=(FULL_CODE_ROOT / p["icd10_csv"]).resolve(),
        official_evaluator=(FULL_CODE_ROOT / p["official_evaluator"]).resolve(),
        official_baseline=(FULL_CODE_ROOT / p["official_baseline"]).resolve(),
        reports_dir=(FULL_CODE_ROOT / p["reports_dir"]).resolve(),
        figures_dir=(FULL_CODE_ROOT / p["figures_dir"]).resolve(),
        docs_dir=(FULL_CODE_ROOT / p["docs_dir"]).resolve(),
        submission_csv=(PROJECT_ROOT / "submission" / "H3_predictions.csv").resolve(),
    )
