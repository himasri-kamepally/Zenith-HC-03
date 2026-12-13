"""Production-ready offline ML inference & grounded explanation engine for ZENITH'26 HC-03."""

from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap

from h3_readmission import __version__ as pkg_version
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.features import CATEGORICAL_FEATURES, engineer_features
from h3_readmission.icd10 import ICD10Normalizer
from h3_readmission.phase2_calibration import apply_calibrator
from h3_readmission.preprocessing import LAB_COLS, preprocess_dataframe

REQUIRED_INPUT_COLS = [
    "encounter_id",
    "patient_id",
    "admit_date",
    "discharge_date",
    "age",
    "sex",
    "payer_type",
    "admission_type",
    "department",
    "primary_dx_code",
    "secondary_dx_codes",
    "n_secondary_dx",
    "procedures",
    "length_of_stay_days",
    "prior_admissions_6m",
    "prior_admissions_12m",
    "prior_ed_visits_12m",
    "days_since_last_discharge",
    "discharge_disposition",
    "n_discharge_medications",
    "followup_scheduled",
    "hb_g_dl",
    "creatinine_mg_dl",
    "sodium_mmol_l",
    "potassium_mmol_l",
    "albumin_g_dl",
    "hba1c_pct",
    "wbc_10e9_l",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class CatBoostProdWrapper:
    """Top-level picklable CatBoost wrapper with deterministic column ordering."""

    def __init__(self, model: Any, num_cols: list[str], cat_cols: list[str]) -> None:
        self.model = model
        self.num_cols = num_cols
        self.cat_cols = cat_cols
        self.feature_cols = num_cols + cat_cols

    def _prepare_X(self, df: pd.DataFrame, fit: bool = False) -> pd.DataFrame:
        X = df[self.feature_cols].copy()
        for c in self.num_cols:
            X[c] = pd.to_numeric(X[c], errors="coerce").astype(float)
        for c in self.cat_cols:
            X[c] = X[c].fillna("MISSING").astype(str)
        return X

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        return self.model.predict_proba(self._prepare_X(df, fit=False))


@dataclass
class ProductionReadmissionEngine:
    """Offline calibrated readmission risk & grounded explanation engine."""

    components: list[dict[str, Any]]  # [{"name": str, "weight": float, "model": Any, "calibrator": Any, "feature_cols": list[str]}]
    version: str
    manifest: dict[str, Any]
    normalizer: ICD10Normalizer | None = None

    def save(self, artifact_dir: Path) -> Path:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        model_path = artifact_dir / "production_model.joblib"
        joblib.dump(
            {"components": self.components, "version": self.version, "manifest": self.manifest},
            model_path,
        )
        manifest = dict(self.manifest)
        manifest["artifact_sha256"] = sha256_file(model_path)
        manifest["artifact_size_bytes"] = model_path.stat().st_size
        manifest_path = artifact_dir / "manifest.json"
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        self.manifest = manifest
        return model_path

    @classmethod
    def load(cls, artifact_dir: Path, icd10_csv: Path | None = None) -> "ProductionReadmissionEngine":
        model_path = artifact_dir / "production_model.joblib"
        manifest_path = artifact_dir / "manifest.json"
        file_manifest = None
        if manifest_path.exists():
            file_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            expected_sha = file_manifest.get("artifact_sha256")
            if expected_sha and sha256_file(model_path) != expected_sha:
                raise ValueError("Model artifact SHA-256 checksum mismatch!")
        bundle = joblib.load(model_path)
        norm = ICD10Normalizer(icd10_csv) if icd10_csv else ICD10Normalizer()
        return cls(
            components=bundle["components"],
            version=bundle["version"],
            manifest=file_manifest or bundle["manifest"],
            normalizer=norm,
        )

    def validate_and_prepare(self, raw_df: pd.DataFrame) -> tuple[pd.DataFrame, list[list[str]]]:
        missing_cols = [c for c in REQUIRED_INPUT_COLS if c not in raw_df.columns]
        if missing_cols:
            raise ValueError(f"Input missing required columns: {missing_cols}")

        if len(raw_df) > 0:
            non_negative_cols = [
                "prior_admissions_6m",
                "prior_admissions_12m",
                "prior_ed_visits_12m",
                "n_discharge_medications",
                "n_secondary_dx",
                "age",
            ]
            for col in non_negative_cols:
                if col in raw_df.columns:
                    vals = pd.to_numeric(raw_df[col], errors="coerce")
                    if (vals < 0).any():
                        raise ValueError(f"Column '{col}' cannot contain negative values.")
            if "length_of_stay_days" in raw_df.columns:
                los_vals = pd.to_numeric(raw_df["length_of_stay_days"], errors="coerce")
                if (los_vals < 1).any():
                    raise ValueError("Column 'length_of_stay_days' must be >= 1.")

        norm = self.normalizer or ICD10Normalizer()
        clean_df, _ = preprocess_dataframe(raw_df, normalizer=norm)
        dedup_df, _ = detect_same_stay_duplicates(clean_df)
        feat_df = engineer_features(dedup_df)

        warnings_per_row: list[list[str]] = []
        for idx in range(len(feat_df)):
            row = feat_df.iloc[idx]
            w: list[str] = []
            for lab in ["hb", "creatinine", "sodium", "potassium", "hba1c", "wbc"]:
                if int(row.get(f"{lab}_unit_error_flag", 0)) == 1:
                    w.append(f"{lab} unit error auto-normalized")
            if int(row.get("creatinine_ambiguous_flag", 0)) == 1:
                w.append("creatinine in ambiguous range (20-35); treated as missing")
            if int(row.get("age", 50)) < 18 or int(row.get("age", 50)) > 105:
                w.append(f"age outside typical adult range: {row.get('age')}")
            if row.get("suspected_duplicate_confidence", "NONE") == "HIGH":
                w.append("suspected HIGH-confidence duplicate stay registration")
            warnings_per_row.append(w)
        return feat_df, warnings_per_row

    def predict_batch(self, raw_df: pd.DataFrame, harmonize_duplicates: bool = True) -> pd.DataFrame:
        feat_df, warnings_per_row = self.validate_and_prepare(raw_df)
        raw_blend = np.zeros(len(feat_df), dtype=float)
        cal_blend = np.zeros(len(feat_df), dtype=float)

        for comp in self.components:
            w = float(comp["weight"])
            model = comp["model"]
            fcols = comp["feature_cols"]
            cal = comp.get("calibrator")
            if hasattr(model, "_prepare_X"):
                p_raw = np.clip(model.predict_proba(feat_df)[:, 1], 0.0, 1.0)
            else:
                p_raw = np.clip(model.predict_proba(feat_df[fcols])[:, 1], 0.0, 1.0)
            p_cal = apply_calibrator(cal, p_raw) if cal is not None else p_raw
            raw_blend += w * p_raw
            cal_blend += w * p_cal

        out = pd.DataFrame({
            "encounter_id": feat_df["encounter_id"].astype(str),
            "raw_risk_score": np.round(raw_blend, 6),
            "risk_score": np.round(cal_blend, 6),
            "entity_patient_id": feat_df["entity_patient_id"].astype(str),
            "duplicate_confidence": feat_df["suspected_duplicate_confidence"].astype(str),
            "data_quality_warnings": ["; ".join(w) for w in warnings_per_row],
        })
        if harmonize_duplicates and len(out) > 1:
            # Harmonize HIGH-confidence duplicate stays by averaging calibrated risk_score
            high_mask = out["duplicate_confidence"] == "HIGH"
            if high_mask.any():
                harm = out.loc[high_mask].groupby("entity_patient_id")["risk_score"].transform("mean")
                out.loc[high_mask, "risk_score"] = np.round(harm, 6)
        return out

    def predict_single(self, patient_record: dict[str, Any]) -> dict[str, Any]:
        df = pd.DataFrame([patient_record])
        res = self.predict_batch(df, harmonize_duplicates=False).iloc[0]
        return {
            "encounter_id": str(res["encounter_id"]),
            "raw_risk_score": float(res["raw_risk_score"]),
            "risk_score": float(res["risk_score"]),
            "data_quality_warnings": [w for w in str(res["data_quality_warnings"]).split("; ") if w],
        }

    def explain_patient(self, patient_record: dict[str, Any], top_k: int = 5) -> dict[str, Any]:
        """Generate grounded, non-causal patient risk explanation separating facts, model associations, and clinician prompts."""
        df = pd.DataFrame([patient_record])
        feat_df, warnings_per_row = self.validate_and_prepare(df)
        pred = self.predict_batch(df, harmonize_duplicates=False).iloc[0]
        row = feat_df.iloc[0]

        # Compute weighted ensemble log-odds feature contributions across tree/linear components
        agg_contrib: dict[str, float] = {}
        for comp in self.components:
            w = float(comp["weight"])
            model = comp["model"]
            fcols = comp["feature_cols"]
            if hasattr(model, "_prepare_X"):
                X_p = model._prepare_X(feat_df, fit=False)
                exp = shap.TreeExplainer(model.model)
                sv = exp.shap_values(X_p)
                if isinstance(sv, list):
                    sv = sv[1]
                for c_name, val in zip(X_p.columns, sv[0]):
                    agg_contrib[c_name] = agg_contrib.get(c_name, 0.0) + w * float(val)
            else:
                # Linear pipeline: approximate contribution on standardized/OHE features grouped back
                prep = model.named_steps["prep"]
                clf = model.named_steps["clf"]
                X_t = prep.transform(feat_df[fcols])
                coefs = clf.coef_[0]
                names = prep.get_feature_names_out()
                for n, xt, co in zip(names, X_t[0], coefs):
                    base_feat = n.split("__", 1)[-1]
                    for fc in fcols:
                        if base_feat == fc or base_feat.startswith(fc + "_"):
                            agg_contrib[fc] = agg_contrib.get(fc, 0.0) + w * float(xt * co)
                            break

        sorted_pos = sorted([(k, v) for k, v in agg_contrib.items() if v > 0], key=lambda x: -x[1])[:top_k]
        sorted_neg = sorted([(k, v) for k, v in agg_contrib.items() if v < 0], key=lambda x: x[1])[:3]

        observed_facts = [
            f"Primary diagnosis: {row['primary_dx_norm']} ({row['primary_dx_chapter']})",
            f"Department: {row['department']} | Admission: {row['admission_type']} | LOS: {int(row['length_of_stay_days'])} days",
            f"Discharge disposition: {row['discharge_disposition']} | Follow-up scheduled: {row['followup_scheduled_clean']}",
            f"Discharge medications: {int(row['n_discharge_medications'])} | Prior admissions (6m/12m): {int(row['prior_admissions_6m'])}/{int(row['prior_admissions_12m'])}",
        ]

        missing_info = [col for col in LAB_COLS + ["days_since_last_discharge", "followup_scheduled"] if pd.isna(df.iloc[0].get(col))]

        suggestions = []
        if int(row["is_lama_dama"]) == 1:
            suggestions.append("Clinician review: LAMA/DAMA discharge — prioritize early nurse outreach call within 24–48h.")
        if int(row["n_discharge_medications"]) >= 8:
            suggestions.append(f"Clinician review: Polypharmacy ({int(row['n_discharge_medications'])} meds) — consider pharmacist medication reconciliation.")
        if str(row["followup_scheduled_clean"]) in ("N", "UNKNOWN"):
            suggestions.append("Clinician review: No confirmed follow-up appointment — consider scheduling outpatient follow-up.")
        if not suggestions:
            suggestions.append("Clinician review: Standard post-discharge care coordination per clinical judgment.")

        return {
            "encounter_id": str(pred["encounter_id"]),
            "raw_risk_score": float(pred["raw_risk_score"]),
            "calibrated_risk_score": float(pred["risk_score"]),
            "observed_patient_facts": observed_facts,
            "model_associations_not_causal": {
                "risk_increasing": [{"feature": k, "value": str(row.get(k)), "weighted_log_odds_contrib": round(v, 4)} for k, v in sorted_pos],
                "protective": [{"feature": k, "value": str(row.get(k)), "weighted_log_odds_contrib": round(v, 4)} for k, v in sorted_neg],
            },
            "clinician_reviewed_suggestions": suggestions,
            "missing_or_uncertain_information": missing_info + warnings_per_row[0],
            "disclaimer": "Decision-support only. Risk scores and associations are statistical estimates, not medical diagnoses or autonomous treatment orders.",
        }
