"""Phase 6 offline disaster-recovery and surprise-challenge verification script."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pandas as pd

from h3_readmission.api.service import H3ApplicationService
from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.impact_and_fairness import estimate_scenario_impact
from h3_readmission.prioritization import build_operational_weekly_call_list


def main() -> None:
    paths = get_paths()
    results: dict = {"disaster_recovery": {}, "surprise_scenarios": {}}

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)

        # 1. Missing model artifact
        empty_model_dir = tmp_path / "empty_models"
        empty_model_dir.mkdir(parents=True)
        try:
            ProductionReadmissionEngine.load(empty_model_dir, icd10_csv=paths.icd10_csv)
            results["disaster_recovery"]["missing_model"] = {"passed": False}
        except FileNotFoundError as exc:
            results["disaster_recovery"]["missing_model"] = {"passed": True, "error": str(exc)}

        # 2. Corrupted checksum
        corrupt_dir = tmp_path / "corrupt_model"
        shutil.copytree(paths.project_root / "models" / "production", corrupt_dir)
        m_path = corrupt_dir / "manifest.json"
        m = json.loads(m_path.read_text(encoding="utf-8"))
        m["artifact_sha256"] = "0" * 64
        m_path.write_text(json.dumps(m), encoding="utf-8")
        try:
            ProductionReadmissionEngine.load(corrupt_dir, icd10_csv=paths.icd10_csv)
            results["disaster_recovery"]["corrupted_checksum"] = {"passed": False}
        except ValueError as exc:
            results["disaster_recovery"]["corrupted_checksum"] = {"passed": True, "error": str(exc)}

        # 3. Missing test.csv in H3ApplicationService
        bad_paths = ProjectPaths(
            project_root=paths.project_root,
            full_code_root=paths.full_code_root,
            pack_dir=paths.pack_dir,
            train_csv=paths.train_csv,
            train_labels_csv=paths.train_labels_csv,
            test_csv=tmp_path / "missing_test.csv",
            icd10_csv=paths.icd10_csv,
            official_evaluator=paths.official_evaluator,
            official_baseline=paths.official_baseline,
            reports_dir=paths.reports_dir,
            figures_dir=paths.figures_dir,
            docs_dir=paths.docs_dir,
            submission_csv=paths.submission_csv,
        )
        svc_bad = H3ApplicationService(paths=bad_paths, db_path=tmp_path / "bad.db")
        try:
            svc_bad.initialize()
            results["disaster_recovery"]["missing_dataset"] = {"passed": False}
        except FileNotFoundError as exc:
            results["disaster_recovery"]["missing_dataset"] = {"passed": True, "error": str(exc)}

        # 4. H3_PORT check in launch_app.py / run_backend.py
        launch_text = (paths.full_code_root / "scripts" / "launch_app.py").read_text(encoding="utf-8")
        backend_text = (paths.full_code_root / "scripts" / "run_backend.py").read_text(encoding="utf-8")
        results["disaster_recovery"]["h3_port_supported"] = ("H3_PORT" in launch_text) or ("H3_PORT" in backend_text)

        # Surprise scenarios via real service
        svc = H3ApplicationService(paths=paths, db_path=tmp_path / "surprise.db")
        svc.initialize()

        # A: Capacity 35 & 75
        wl35 = svc.generate_worklist("2025-11-24", capacity=35, mode="operational", actor="qa")
        wl75 = svc.generate_worklist("2025-11-24", capacity=75, mode="operational", actor="qa")
        results["surprise_scenarios"]["A_capacity_change"] = {
            "cap35": len(wl35["selected"]),
            "cap75": len(wl75["selected"]),
        }

        # B: Pharmacist unavailable via config update -> safe deferral
        svc.update_config(actor="qa", actor_role="admin", pharmacist_available=False, preview_only=False)
        wl_nopharm = svc.generate_worklist("2025-11-17", capacity=50, mode="operational", actor="qa")
        pharm_tasks = [x for x in wl_nopharm["selected"] if "Pharmacist" in x.get("primary_intervention", "")]
        results["surprise_scenarios"]["B_pharmacist_unavailable"] = {
            "pharmacist_tasks": len(pharm_tasks),
            "deferred_or_pending_count": sum(1 for x in pharm_tasks if "DEFERRED" in x.get("assigned_staff_slot", "").upper()),
        }

        # C/D: Unseen dept + all labs missing
        sample = svc.raw_test_df.iloc[[0]].copy()
        sample["department"] = "Tele-Oncology-Surprise"
        sample["primary_dx_code"] = "Z99.89"
        for c in ["hb_g_dl", "creatinine_mg_dl", "sodium_mmol_l", "potassium_mmol_l", "albumin_g_dl", "hba1c_pct", "wbc_10e9_l"]:
            sample[c] = None
        preds = svc.engine.predict_batch(sample, harmonize_duplicates=False)
        results["surprise_scenarios"]["C_D_unseen_and_missing_labs"] = {
            "risk_score": float(preds["risk_score"].iloc[0]),
            "finite": bool(pd.notna(preds["risk_score"].iloc[0])),
        }

        # G: Capacity exceeding eligible
        wl_over = svc.generate_worklist("2025-11-24", capacity=500, mode="operational", actor="qa")
        results["surprise_scenarios"]["G_capacity_exceeds_eligible"] = {
            "selected": len(wl_over["selected"]),
            "waitlist": len(wl_over["waitlist"]),
        }

        # H: Custom impact
        imp = estimate_scenario_impact([x["calibrated_risk_score"] for x in wl35["selected"]], 0.65, 0.22, "custom_surprise")
        results["surprise_scenarios"]["H_custom_impact"] = imp

    out_path = paths.reports_dir / "phase6_disaster_and_surprise.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
