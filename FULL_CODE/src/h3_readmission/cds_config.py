"""Configuration loader for Phase 3 Clinical Decision Support (CDS)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from h3_readmission.config import FULL_CODE_ROOT


def load_cds_config(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (FULL_CODE_ROOT / "configs" / "cds_config.yaml")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)
