"""Core application service orchestrating ML inference, CDS, persistence, and reporting."""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import shap

from h3_readmission.api.storage import INTERVENTION_TRANSITIONS, CareAppDB, ConflictError
from h3_readmission.call_list import export_monday_morning_call_list
from h3_readmission.cds_config import load_cds_config
from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.engine import REQUIRED_INPUT_COLS, ProductionReadmissionEngine
from h3_readmission.impact_and_fairness import estimate_scenario_impact
from h3_readmission.patient_intelligence import (
    PatientIntelligenceRecord,
    _humanize_feature,
    build_patient_intelligence_batch,
)
from h3_readmission.prioritization import build_operational_weekly_call_list, select_official_top_k_encounters

# Operational display categories (NOT clinically validated diagnostic thresholds)
OPERATIONAL_RISK_BANDS = {
    "high": (0.20, 1.01),
    "moderate": (0.10, 0.20),
    "low": (0.0, 0.10),
}


class H3ApplicationService:
    """Reusable application service backing the FastAPI v1 endpoints."""

    def __init__(self, paths: ProjectPaths | None = None, db_path: Path | None = None) -> None:
        self.paths = paths or get_paths()
        self.db_path = db_path or (self.paths.full_code_root / "data" / "h3_app.db")
        self.db = CareAppDB(self.db_path)
        self.cfg: dict[str, Any] = {}
        self.engine: ProductionReadmissionEngine | None = None
        self.raw_test_df: pd.DataFrame | None = None
        self.feat_test_df: pd.DataFrame | None = None
        self.startup_stats: dict[str, Any] = {}
        self.ready: bool = False

    def initialize(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        # 1. Validate official datasets & paths
        for p_req, label in [(self.paths.test_csv, "test.csv"), (self.paths.icd10_csv, "icd10_reference.csv")]:
            if not p_req.exists():
                raise FileNotFoundError(f"Required dataset missing: {label} at {p_req}")

        prod_dir = self.paths.project_root / "models" / "production"
        if not (prod_dir / "production_model.joblib").exists() or not (prod_dir / "manifest.json").exists():
            raise FileNotFoundError(
                f"Production model artifact missing under {prod_dir}. "
                "Reconstruct via: python -m h3_readmission.phase2_finalize"
            )

        # 2. Load production model (verifies SHA-256 checksum) & CDS config
        self.engine = ProductionReadmissionEngine.load(prod_dir, icd10_csv=self.paths.icd10_csv)
        self.cfg = load_cds_config()
        self.raw_test_df = pd.read_csv(self.paths.test_csv, dtype={"encounter_id": str, "patient_id": str})
        missing_cols = [c for c in REQUIRED_INPUT_COLS if c not in self.raw_test_df.columns]
        if missing_cols:
            raise ValueError(f"test.csv missing required schema columns: {missing_cols}")

        # Prepare features in memory (fast, ~1.5s) for lazy SHAP & ad-hoc queries
        self.feat_test_df, _ = self.engine.validate_and_prepare(self.raw_test_df)

        # 3. Check cache validity: model_sha256 + config_version
        model_sha = self.engine.manifest.get("artifact_sha256", "")
        cfg_ver = str(self.cfg.get("version", "1.0.0"))
        cache_key = f"{model_sha}:{cfg_ver}"
        cached_key = self.db.get_meta("index_cache_key")

        warm_start = cached_key == cache_key and self._count_official_indexed() == len(self.raw_test_df)
        if not warm_start:
            self._rebuild_index_and_interventions(cache_key)
        else:
            with self.db._connect() as conn:
                if int(conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]) == 0:
                    self._sync_patients_table(conn)
                    conn.commit()

        self.ready = True
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.startup_stats = {
            "ready": True,
            "warm_start": warm_start,
            "startup_ms": dt_ms,
            "model_version": self.engine.version,
            "config_version": cfg_ver,
            "indexed_encounters": self._count_indexed(),
        }
        return self.startup_stats

    def _count_indexed(self) -> int:
        with self.db._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM encounters_index").fetchone()[0])

    def _count_official_indexed(self) -> int:
        with self.db._connect() as conn:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM encounters_index WHERE COALESCE(source_pathway, 'official_test_dataset') = 'official_test_dataset'"
                ).fetchone()[0]
            )

    def _rebuild_index_and_interventions(self, cache_key: str) -> None:
        assert self.engine is not None and self.raw_test_df is not None
        records, _, _ = build_patient_intelligence_batch(
            self.engine, self.raw_test_df, cfg=self.cfg, harmonize_duplicates=True, compute_shap=True
        )
        ts = datetime.now(timezone.utc).isoformat()
        model_sha = self.engine.manifest.get("artifact_sha256", "")
        with self.db._connect() as conn:
            conn.execute("DELETE FROM encounters_index WHERE COALESCE(source_pathway, 'official_test_dataset') = 'official_test_dataset'")
            enc_rows = []
            int_rows = []
            shap_rows = []
            for r in records:
                contrib_block = r.explanations["model_associated_risk_contributors"]
                shap_rows.append((
                    r.encounter_id,
                    model_sha,
                    json.dumps({
                        "risk_increasing": contrib_block["risk_increasing"],
                        "protective": contrib_block["protective"],
                    }),
                ))
                prim_cat = r.interventions[0]["category"] if r.interventions else "Nurse outreach"
                enc_rows.append((
                    r.encounter_id, r.patient_id, r.inferred_attributes["entity_patient_id"],
                    r.admit_date, r.discharge_date, r.discharge_week_start,
                    r.source_observations["age"], r.source_observations["sex"], r.source_observations["payer_type"],
                    self._raw_val(r.encounter_id, "admission_type"),
                    self._raw_val(r.encounter_id, "department"),
                    r.source_observations["primary_dx_code_raw"],
                    r.cleaned_values["primary_dx_norm"], r.cleaned_values["primary_dx_cat3"], r.cleaned_values["primary_dx_chapter"],
                    self._raw_val(r.encounter_id, "discharge_disposition"),
                    r.cleaned_values["followup_scheduled_clean"],
                    r.cleaned_values["n_discharge_medications"], r.cleaned_values["prior_admissions_6m"], r.cleaned_values["prior_admissions_12m"],
                    r.inferred_attributes["duplicate_confidence"],
                    r.model_predictions["raw_risk_score"], r.model_predictions["calibrated_unharmonized_score"],
                    r.model_predictions["calibrated_risk_score"], r.model_predictions["harmonization_delta"],
                    1 if r.safety["requires_clinician_escalation"] else 0,
                    prim_cat, r.model_predictions["model_version"], json.dumps(r.to_dict()),
                    "official_test_dataset", ts, None,
                ))
                for idx_rec, iv in enumerate(r.interventions):
                    rec_id = f"{r.encounter_id}:{iv['rule_id']}:{idx_rec}"
                    status = "deferred" if iv.get("deferred_reason") else "pending_review"
                    int_rows.append((
                        rec_id, r.encounter_id, r.inferred_attributes["entity_patient_id"], r.discharge_week_start,
                        iv["rule_id"], iv["rule_version"], iv["category"], 1 if iv["is_primary"] else 0,
                        iv["responsible_role"], None, status, iv["reason"],
                        json.dumps(iv["triggering_facts"]), json.dumps(iv["missing_info"]),
                        iv["evidence_source"], iv["limitations"], iv.get("deferred_reason"), "", 1, 1, ts,
                    ))
            conn.executemany(
                """
                INSERT OR REPLACE INTO encounters_index(
                    encounter_id, patient_id, entity_patient_id, admit_date, discharge_date, discharge_week_start,
                    age, sex, payer_type, admission_type, department, primary_dx_code_raw, primary_dx_norm,
                    primary_dx_cat3, primary_dx_chapter, discharge_disposition, followup_scheduled_clean,
                    n_discharge_medications, prior_admissions_6m, prior_admissions_12m, duplicate_confidence,
                    raw_risk_score, calibrated_unharmonized_score, calibrated_risk_score, harmonization_delta,
                    requires_escalation, primary_intervention, model_version, record_json,
                    source_pathway, prediction_timestamp, onboarding_batch_id
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                enc_rows,
            )
            conn.executemany(
                """
                INSERT OR IGNORE INTO interventions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                int_rows,
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO shap_cache(encounter_id, model_sha256, shap_json) VALUES (?, ?, ?)
                """,
                shap_rows,
            )
            self._sync_patients_table(conn)
            conn.commit()
        self.db.set_meta("index_cache_key", cache_key)

    def _sync_patients_table(self, conn: Any, entity_ids: list[str] | None = None) -> None:
        """Keep normalized patients registry table synced with 1-to-many encounters_index."""
        ts = datetime.now(timezone.utc).isoformat()
        where_clause = ""
        params: list[Any] = []
        if entity_ids:
            placeholders = ",".join("?" for _ in entity_ids)
            where_clause = f"WHERE e.entity_patient_id IN ({placeholders})"
            params.extend(entity_ids)
        conn.execute(
            f"""
            INSERT INTO patients(
                entity_patient_id, patient_id, sex, latest_age, payer_type,
                latest_encounter_id, encounter_count, created_at, updated_at
            )
            SELECT
                e.entity_patient_id,
                MAX(e.patient_id),
                MAX(e.sex),
                MAX(e.age),
                MAX(e.payer_type),
                (SELECT e2.encounter_id FROM encounters_index e2
                 WHERE e2.entity_patient_id = e.entity_patient_id
                 ORDER BY e2.discharge_date DESC, e2.encounter_id DESC LIMIT 1),
                COUNT(*),
                ?,
                ?
            FROM encounters_index e
            {where_clause}
            GROUP BY e.entity_patient_id
            ON CONFLICT(entity_patient_id) DO UPDATE SET
                patient_id = excluded.patient_id,
                sex = excluded.sex,
                latest_age = excluded.latest_age,
                payer_type = excluded.payer_type,
                latest_encounter_id = excluded.latest_encounter_id,
                encounter_count = excluded.encounter_count,
                updated_at = excluded.updated_at
            """,
            [ts, ts, *params],
        )

    def query_patient_registry(self, search: str | None = None, page: int = 1, page_size: int = 25) -> dict[str, Any]:
        clauses = ["1=1"]
        params: list[Any] = []
        if search and search.strip():
            q = f"%{search.strip()}%"
            clauses.append("(entity_patient_id LIKE ? OR patient_id LIKE ? OR latest_encounter_id LIKE ?)")
            params.extend([q, q, q])
        where_sql = " AND ".join(clauses)
        offset = (page - 1) * page_size
        with self.db._connect() as conn:
            total = int(conn.execute(f"SELECT COUNT(*) FROM patients WHERE {where_sql}", params).fetchone()[0])
            rows = conn.execute(
                f"""
                SELECT * FROM patients
                WHERE {where_sql}
                ORDER BY updated_at DESC, encounter_count DESC, entity_patient_id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
        return {"page": page, "page_size": page_size, "total": total, "items": [dict(r) for r in rows]}

    def get_patient_encounters(self, entity_patient_id: str) -> dict[str, Any]:
        with self.db._connect() as conn:
            pat = conn.execute("SELECT * FROM patients WHERE entity_patient_id = ?", (entity_patient_id,)).fetchone()
            encs = conn.execute(
                """
                SELECT encounter_id, patient_id, entity_patient_id, admit_date, discharge_date,
                       discharge_week_start, department, primary_dx_norm, calibrated_risk_score,
                       requires_escalation, primary_intervention, duplicate_confidence,
                       model_version, COALESCE(source_pathway, 'official_test_dataset') AS source_pathway,
                       prediction_timestamp
                FROM encounters_index
                WHERE entity_patient_id = ?
                ORDER BY discharge_date DESC, encounter_id DESC
                """,
                (entity_patient_id,),
            ).fetchall()
            if not pat and not encs:
                raise KeyError(f"Patient '{entity_patient_id}' not found.")
            docs = conn.execute(
                """
                SELECT document_id, draft_id, encounter_id, document_type, filename, page_count,
                       content_sha256, has_text_layer, status, uploaded_by, uploaded_at, confirmed_at
                FROM uploaded_documents
                WHERE entity_patient_id = ?
                ORDER BY uploaded_at DESC
                """,
                (entity_patient_id,),
            ).fetchall()
            enrs = conn.execute(
                """
                SELECT enrollment_id, encounter_id, discharge_week_start, status, consent_granted,
                       code_expires_at, code_redeemed_at, created_at, updated_at
                FROM monitoring_enrollments
                WHERE entity_patient_id = ?
                ORDER BY created_at DESC
                """,
                (entity_patient_id,),
            ).fetchall()
        return {
            "patient": dict(pat) if pat else {"entity_patient_id": entity_patient_id, "encounter_count": len(encs)},
            "encounters": [dict(r) for r in encs],
            "documents": [dict(d) for d in docs],
            "enrollments": [dict(e) for e in enrs],
        }

    def list_encounter_documents(self, encounter_id: str) -> dict[str, Any]:
        with self.db._connect() as conn:
            exists = conn.execute("SELECT 1 FROM encounters_index WHERE encounter_id = ?", (encounter_id,)).fetchone()
            if not exists:
                raise KeyError(f"Encounter not found: {encounter_id}")
            docs = conn.execute(
                """
                SELECT document_id, draft_id, encounter_id, entity_patient_id, document_type, filename,
                       content_sha256, byte_size, page_count, has_text_layer, status, warnings_json,
                       uploaded_by, uploaded_role, uploaded_at, confirmed_by, confirmed_at
                FROM uploaded_documents
                WHERE encounter_id = ?
                ORDER BY uploaded_at DESC
                """,
                (encounter_id,),
            ).fetchall()
            ext = conn.execute(
                "SELECT * FROM document_extractions WHERE encounter_id = ? ORDER BY created_at DESC LIMIT 1",
                (encounter_id,),
            ).fetchone()
        items = []
        for d in docs:
            dd = dict(d)
            dd["warnings"] = json.loads(dd.pop("warnings_json") or "[]")
            dd["has_text_layer"] = bool(dd["has_text_layer"])
            items.append(dd)
        extraction_summary = None
        if ext:
            extraction_summary = {
                "draft_id": ext["draft_id"],
                "status": ext["status"],
                "field_provenance": json.loads(ext["field_provenance_json"] or "{}"),
                "conflicts": json.loads(ext["conflicts_json"] or "[]"),
                "confirmed_by": ext["confirmed_by"],
                "confirmed_at": ext["confirmed_at"],
            }
        return {"encounter_id": encounter_id, "documents": items, "extraction": extraction_summary}

    def _raw_val(self, encounter_id: str, col: str) -> str:
        assert self.feat_test_df is not None
        # Fast lookup via cached dict if needed; build once lazily
        if not hasattr(self, "_raw_lookup"):
            self._raw_lookup = self.feat_test_df.set_index("encounter_id")[["admission_type", "department", "discharge_disposition"]].to_dict("index")
        return str(self._raw_lookup[encounter_id][col])

    # ---------------------------- Dashboard & Weeks ----------------------------
    def list_weeks(self) -> list[dict[str, Any]]:
        with self.db._connect() as conn:
            rows = conn.execute("""
                SELECT discharge_week_start AS week,
                       COUNT(*) AS n_encounters,
                       COUNT(DISTINCT entity_patient_id) AS n_unique_entities,
                       SUM(requires_escalation) AS n_escalations,
                       ROUND(AVG(calibrated_risk_score), 4) AS mean_calibrated_risk
                FROM encounters_index
                GROUP BY discharge_week_start
                ORDER BY discharge_week_start ASC
            """).fetchall()
        return [dict(r) for r in rows]

    def get_dashboard(self, discharge_week_start: str | None = None) -> dict[str, Any]:
        weeks = self.list_weeks()
        sel_week = discharge_week_start or (weeks[-1]["week"] if weeks else None)
        cap = int(self.cfg["prioritization"]["default_weekly_capacity"])
        with self.db._connect() as conn:
            tot_enc = int(conn.execute("SELECT COUNT(*) FROM encounters_index").fetchone()[0])
            tot_ent = int(conn.execute("SELECT COUNT(DISTINCT entity_patient_id) FROM encounters_index").fetchone()[0])
            wk_row = conn.execute(
                "SELECT COUNT(*) AS n_enc, COUNT(DISTINCT entity_patient_id) AS n_ent FROM encounters_index WHERE discharge_week_start = ?",
                (sel_week,),
            ).fetchone()
            wl = conn.execute(
                "SELECT * FROM worklists WHERE discharge_week_start = ? AND mode = 'operational' ORDER BY created_at DESC LIMIT 1",
                (sel_week,),
            ).fetchone()
            int_stats = conn.execute("""
                SELECT status, COUNT(*) AS cnt FROM interventions
                WHERE discharge_week_start = ?
                GROUP BY status
            """, (sel_week,)).fetchall()
            esc_pending = int(conn.execute(
                "SELECT COUNT(*) FROM encounters_index WHERE discharge_week_start = ? AND requires_escalation = 1",
                (sel_week,),
            ).fetchone()[0])
            case_stats = conn.execute("""
                SELECT status, COUNT(*) AS cnt FROM care_cases WHERE discharge_week_start = ? GROUP BY status
            """, (sel_week,)).fetchall()
            int_dist_rows = conn.execute("""
                SELECT primary_intervention AS category, COUNT(*) AS cnt FROM encounters_index
                WHERE discharge_week_start = ? GROUP BY primary_intervention ORDER BY cnt DESC
            """, (sel_week,)).fetchall()
            risk_bins_rows = conn.execute("""
                SELECT CASE
                    WHEN calibrated_risk_score < 0.05 THEN '0-5%'
                    WHEN calibrated_risk_score < 0.10 THEN '5-10%'
                    WHEN calibrated_risk_score < 0.20 THEN '10-20%'
                    WHEN calibrated_risk_score < 0.35 THEN '20-35%'
                    ELSE '35%+' END AS bin,
                    COUNT(*) AS cnt
                FROM encounters_index WHERE discharge_week_start = ?
                GROUP BY bin
                ORDER BY MIN(calibrated_risk_score) ASC
            """, (sel_week,)).fetchall()

        int_map = {r["status"]: int(r["cnt"]) for r in int_stats}
        case_map = {r["status"]: int(r["cnt"]) for r in case_stats}
        selected_count = 0
        expected_readm_selected = 0.0
        staff_workload: dict[str, Any] = {}
        if wl:
            payload = json.loads(wl["payload_json"])
            selected_count = len(payload["selected"])
            expected_readm_selected = round(sum(s["calibrated_risk_score"] for s in payload["selected"]), 3)
            staff_workload = payload["staff_workload"]
        else:
            # Preview top-K sum from index without creating persistent worklist
            with self.db._connect() as conn:
                top_r = conn.execute(
                    "SELECT MAX(calibrated_risk_score) AS r FROM encounters_index WHERE discharge_week_start = ? GROUP BY entity_patient_id ORDER BY r DESC LIMIT ?",
                    (sel_week, cap),
                ).fetchall()
                selected_count = len(top_r)
                expected_readm_selected = round(sum(float(x["r"]) for x in top_r), 3)

        mod = self.cfg["impact_scenarios"]["moderate"]
        est_averted_mod = round(expected_readm_selected * mod["contact_success_prob"] * mod["relative_risk_reduction"], 3)

        return {
            "total_discharge_encounters": tot_enc,
            "unique_inferred_entities": tot_ent,
            "selected_week": sel_week,
            "weekly_patient_volume": int(wk_row["n_ent"]) if wk_row else 0,
            "weekly_encounter_volume": int(wk_row["n_enc"]) if wk_row else 0,
            "weekly_outreach_capacity": cap,
            "selected_patient_count": selected_count,
            "remaining_capacity": max(0, cap - selected_count),
            "pending_review_interventions": int_map.get("pending_review", 0),
            "approved_interventions": int_map.get("approved", 0),
            "assigned_interventions": int_map.get("assigned", 0) + int_map.get("reassigned", 0),
            "deferred_interventions": int_map.get("deferred", 0),
            "simulated_contact_attempts": int_map.get("contact_attempted", 0) + case_map.get("contact_attempted", 0),
            "completed_simulated_interventions": int_map.get("completed", 0),
            "pending_escalations": esc_pending,
            "staff_workload": staff_workload,
            "intervention_distribution": [dict(r) for r in int_dist_rows],
            "risk_distribution": [dict(r) for r in risk_bins_rows],
            "workflow_status_distribution": [{"status": k, "count": v} for k, v in int_map.items()],
            "expected_readmissions_among_selected_predicted": expected_readm_selected,
            "scenario_moderate_readmissions_averted_estimate": est_averted_mod,
            "data_distinction_notice": "Probabilities are calibrated model predictions; workflow/contact counts are simulated prototype actions; test outcomes are unobserved.",
        }

    # ---------------------------- Patient Management ----------------------------
    def query_patients(
        self,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        week: str | None = None,
        department: str | None = None,
        min_risk: float | None = None,
        max_risk: float | None = None,
        risk_band: str | None = None,
        intervention_type: str | None = None,
        review_status: str | None = None,
        assigned_staff: str | None = None,
        sort_desc: bool = True,
    ) -> dict[str, Any]:
        clauses = ["1=1"]
        params: list[Any] = []
        if search:
            like = f"%{search.strip()}%"
            clauses.append("(e.encounter_id LIKE ? OR e.patient_id LIKE ? OR e.entity_patient_id LIKE ?)")
            params.extend([like, like, like])
        if week:
            clauses.append("e.discharge_week_start = ?")
            params.append(week)
        if department:
            clauses.append("e.department = ?")
            params.append(department)
        if min_risk is not None:
            clauses.append("e.calibrated_risk_score >= ?")
            params.append(min_risk)
        if max_risk is not None:
            clauses.append("e.calibrated_risk_score <= ?")
            params.append(max_risk)
        if risk_band and risk_band.lower() in OPERATIONAL_RISK_BANDS:
            lo, hi = OPERATIONAL_RISK_BANDS[risk_band.lower()]
            clauses.append("(e.calibrated_risk_score >= ? AND e.calibrated_risk_score < ?)")
            params.extend([lo, hi])
        if intervention_type:
            clauses.append("e.primary_intervention = ?")
            params.append(intervention_type)
        if review_status:
            clauses.append("EXISTS (SELECT 1 FROM interventions i WHERE i.encounter_id = e.encounter_id AND i.status = ?)")
            params.append(review_status)
        if assigned_staff:
            clauses.append("EXISTS (SELECT 1 FROM interventions i WHERE i.encounter_id = e.encounter_id AND i.assigned_staff = ?)")
            params.append(assigned_staff)

        where_sql = " AND ".join(clauses)
        order_sql = "DESC" if sort_desc else "ASC"
        offset = (max(1, page) - 1) * page_size

        with self.db._connect() as conn:
            total = int(conn.execute(f"SELECT COUNT(*) FROM encounters_index e WHERE {where_sql}", params).fetchone()[0])
            rows = conn.execute(
                f"""
                SELECT e.encounter_id, e.patient_id, e.entity_patient_id, e.admit_date, e.discharge_date,
                       e.discharge_week_start, e.age, e.sex, e.payer_type, e.department,
                       e.primary_dx_norm, e.discharge_disposition, e.followup_scheduled_clean,
                       e.n_discharge_medications, e.prior_admissions_6m, e.duplicate_confidence,
                       e.calibrated_risk_score, e.requires_escalation, e.primary_intervention,
                       COALESCE(e.source_pathway, 'official_test_dataset') AS source_pathway,
                       e.prediction_timestamp
                FROM encounters_index e
                WHERE {where_sql}
                ORDER BY e.calibrated_risk_score {order_sql}, e.encounter_id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()

        return {
            "page": page,
            "page_size": page_size,
            "total": total,
            "operational_risk_band_definitions": OPERATIONAL_RISK_BANDS,
            "items": [dict(r) for r in rows],
        }

    def get_patient_detail(self, encounter_id: str, *, include_wearables: bool = True) -> dict[str, Any]:
        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM encounters_index WHERE encounter_id = ?", (encounter_id,)).fetchone()
            if not row:
                raise KeyError(f"Encounter not found: {encounter_id}")
            rec = json.loads(row["record_json"])
            related = conn.execute(
                "SELECT encounter_id, patient_id, discharge_date, calibrated_risk_score, duplicate_confidence FROM encounters_index WHERE entity_patient_id = ? AND encounter_id != ?",
                (row["entity_patient_id"], encounter_id),
            ).fetchall()
            ivs = conn.execute(
                "SELECT * FROM interventions WHERE encounter_id = ? ORDER BY is_primary DESC",
                (encounter_id,),
            ).fetchall()
            wl_rows = conn.execute(
                "SELECT worklist_id, status, payload_json FROM worklists WHERE discharge_week_start = ? ORDER BY created_at DESC LIMIT 3",
                (row["discharge_week_start"],),
            ).fetchall()
            enr_row = conn.execute(
                "SELECT * FROM monitoring_enrollments WHERE encounter_id = ? ORDER BY created_at DESC LIMIT 1",
                (encounter_id,),
            ).fetchone()
            batch_ref = row["onboarding_batch_id"] if "onboarding_batch_id" in row.keys() else None
            audit_rows = conn.execute(
                """
                SELECT seq, timestamp_utc, actor, actor_role, action, previous_state, updated_state, reason
                FROM audit_log
                WHERE target_id IN (?, ?, COALESCE(?, '__NONE__'))
                   OR target_id IN (SELECT recommendation_id FROM interventions WHERE encounter_id = ?)
                   OR target_id IN (SELECT enrollment_id FROM monitoring_enrollments WHERE encounter_id = ?)
                ORDER BY seq DESC LIMIT 15
                """,
                (encounter_id, row["entity_patient_id"], batch_ref, encounter_id, encounter_id),
            ).fetchall()

        iv_list = [dict(r) for r in ivs]
        in_worklist = False
        for wl in wl_rows:
            payload = json.loads(wl["payload_json"])
            if any(
                s.get("primary_encounter_id") == encounter_id
                or encounter_id in (s.get("source_encounter_ids") or [])
                or s.get("entity_patient_id") == row["entity_patient_id"]
                for s in payload.get("selected", [])
            ):
                in_worklist = True
                break

        any_reviewed = any(iv["status"] in ("approved", "assigned", "reassigned", "contact_attempted", "contact_completed", "follow_up_arranged", "escalated", "completed", "deferred") for iv in iv_list)
        any_completed = any(iv["status"] in ("completed", "contact_completed", "follow_up_arranged") for iv in iv_list)
        wearable_summary = None
        enr_active = False
        if enr_row:
            enr_dict = dict(enr_row)
            enr_active = enr_dict["status"] == "active"
            ws = self._get_wearable_service() if include_wearables else None
            if ws is not None:
                try:
                    wearable_summary = ws.get_patient_portal_dashboard(enr_dict["enrollment_id"])
                except Exception:
                    wearable_summary = {"enrollment": enr_dict}

        src_pathway = str(row["source_pathway"] or "official_test_dataset") if "source_pathway" in row.keys() else "official_test_dataset"
        pred_ts = row["prediction_timestamp"] if "prediction_timestamp" in row.keys() else None
        care_journey_steps = [
            {"key": "registered", "label": "Registered / Imported", "completed": True, "detail": src_pathway.replace("_", " ")},
            {"key": "validated", "label": "Validated", "completed": True, "detail": f"ICD-10 {row['primary_dx_norm']}"},
            {"key": "risk_predicted", "label": "Risk Predicted", "completed": True, "detail": f"{round(float(row['calibrated_risk_score']) * 100, 1)}% ({row['model_version']})"},
            {"key": "priority_assigned", "label": "Priority Assigned", "completed": in_worklist or any_reviewed, "detail": row["primary_intervention"] if in_worklist else "Indexed in weekly cohort"},
            {"key": "discharged", "label": "Discharged", "completed": True, "detail": row["discharge_date"]},
            {"key": "recovery_enrolled", "label": "Recovery Monitoring", "completed": enr_active, "detail": "Enrolled" if enr_row else "Optional (not enrolled)"},
            {"key": "staff_reviewed", "label": "Staff Reviewed", "completed": any_reviewed, "detail": iv_list[0]["status"] if iv_list else "pending_review"},
            {"key": "followup_completed", "label": "Follow-up Completed", "completed": any_completed, "detail": "Completed" if any_completed else "Pending"},
        ]

        rec["related_encounters"] = [dict(r) for r in related]
        rec["persisted_interventions"] = iv_list
        rec["source_pathway"] = src_pathway
        rec["prediction_timestamp"] = pred_ts
        rec["care_journey_steps"] = care_journey_steps
        rec["wearable_summary"] = wearable_summary
        with self.db._connect() as conn_docs:
            doc_rows = conn_docs.execute(
                "SELECT document_id, draft_id, document_type, filename, page_count, status, uploaded_at, confirmed_at FROM uploaded_documents WHERE encounter_id = ? ORDER BY uploaded_at DESC",
                (encounter_id,),
            ).fetchall()
        rec["documents"] = [dict(d) for d in doc_rows]
        rec["activity_history"] = [dict(a) for a in audit_rows]
        return rec

    # ---------------------------- Lazy TreeSHAP Explanation ----------------------------
    def get_patient_explanation(self, encounter_id: str) -> dict[str, Any]:
        assert self.engine is not None and self.feat_test_df is not None
        detail = self.get_patient_detail(encounter_id)
        model_sha = self.engine.manifest["artifact_sha256"]

        with self.db._connect() as conn:
            cached = conn.execute(
                "SELECT shap_json FROM shap_cache WHERE encounter_id = ? AND model_sha256 = ?",
                (encounter_id, model_sha),
            ).fetchone()
            if cached:
                shap_data = json.loads(cached["shap_json"])
            else:
                feat_row_df = self.feat_test_df[self.feat_test_df["encounter_id"] == encounter_id]
                if feat_row_df.empty:
                    with self.db._connect() as c2:
                        raw_onb = c2.execute(
                            "SELECT raw_row_json FROM onboarded_raw_encounters WHERE encounter_id = ?",
                            (encounter_id,),
                        ).fetchone()
                    if not raw_onb:
                        raise KeyError(f"Encounter not in feature cache: {encounter_id}")
                    onb_df = pd.DataFrame([json.loads(raw_onb["raw_row_json"])])
                    feat_row_df, _ = self.engine.validate_and_prepare(onb_df)
                feat_row = feat_row_df.iloc[0]
                comp = self.engine.components[0]
                X_p = comp["model"]._prepare_X(feat_row_df, fit=False)
                explainer = shap.TreeExplainer(comp["model"].model)
                sv = explainer.shap_values(X_p)
                if isinstance(sv, list):
                    sv = sv[1]
                sv0 = sv[0]
                pos, neg = [], []
                for j in np.argsort(-sv0):
                    if sv0[j] > 0 and len(pos) < 5:
                        fname = str(X_p.columns[j])
                        pos.append({"feature": fname, "readable": _humanize_feature(fname, feat_row), "shap_log_odds_raw_model": round(float(sv0[j]), 4)})
                for j in np.argsort(sv0):
                    if sv0[j] < 0 and len(neg) < 3:
                        fname = str(X_p.columns[j])
                        neg.append({"feature": fname, "readable": _humanize_feature(fname, feat_row), "shap_log_odds_raw_model": round(float(sv0[j]), 4)})
                shap_data = {"risk_increasing": pos, "protective": neg}
                conn.execute(
                    "INSERT OR REPLACE INTO shap_cache(encounter_id, model_sha256, shap_json) VALUES (?, ?, ?)",
                    (encounter_id, model_sha, json.dumps(shap_data)),
                )
                conn.commit()

        exp = detail["explanations"]
        exp["model_associated_risk_contributors"]["risk_increasing"] = shap_data["risk_increasing"]
        exp["model_associated_risk_contributors"]["protective"] = shap_data["protective"]
        if "ai_clinical_notes" not in exp:
            from h3_readmission.patient_intelligence import build_ai_clinical_notes

            exp["ai_clinical_notes"] = build_ai_clinical_notes(
                calibrated_risk_score=float(detail["model_predictions"]["calibrated_risk_score"]),
                raw_risk_score=float(detail["model_predictions"]["raw_risk_score"]),
                model_version=self.engine.version,
                calibration_method=str(self.engine.manifest.get("calibration_method", "first_stay_oof_platt")),
                pos_contribs=shap_data["risk_increasing"],
                neg_contribs=shap_data["protective"],
                observed_facts=exp.get("observed_patient_facts", []),
            )
        return {
            "encounter_id": encounter_id,
            "model_version": self.engine.version,
            "calibration_method": self.engine.manifest.get("calibration_method", "first_stay_oof_platt"),
            "raw_risk_score": detail["model_predictions"]["raw_risk_score"],
            "calibrated_unharmonized_score": detail["model_predictions"]["calibrated_unharmonized_score"],
            "calibrated_risk_score": detail["model_predictions"]["calibrated_risk_score"],
            "harmonization_delta": detail["model_predictions"]["harmonization_delta"],
            "explanation_method_and_limitations": (
                "TreeSHAP attributions in raw uncalibrated CatBoost log-odds paired with recorded discharge facts; "
                "final probability applies 5-fold grouped OOF Platt scaling. Statistical associations only — never causal medical diagnoses."
            ),
            "safety_warnings": detail["safety"],
            "explanations": exp,
        }

    # ---------------------------- Predictions ----------------------------
    def predict_single_encounter(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.engine is not None
        t0 = time.perf_counter()
        res = self.engine.predict_single(payload)
        exp = self.engine.explain_patient(payload)
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            **res,
            "model_version": self.engine.version,
            "inference_ms": dt_ms,
            "duplicate_context_disclosure": "Standalone single-encounter inference cannot apply batch-level HIGH-confidence duplicate harmonization.",
            "explanation": exp,
        }

    def predict_batch_records(self, raw_df: pd.DataFrame) -> dict[str, Any]:
        assert self.engine is not None
        t0 = time.perf_counter()
        preds = self.engine.predict_batch(raw_df, harmonize_duplicates=True)
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "model_version": self.engine.version,
            "n_records": len(preds),
            "inference_ms": dt_ms,
            "predictions": preds.to_dict("records"),
        }

    # ---------------------------- Hospital Data Onboarding ----------------------------
    def _existing_encounter_ids(self) -> set[str]:
        with self.db._connect() as conn:
            return {str(r[0]) for r in conn.execute("SELECT encounter_id FROM encounters_index").fetchall()}

    def _persist_onboarded_dataframe(
        self,
        formatted_df: pd.DataFrame,
        *,
        source_pathway: str,
        batch_id: str,
        filename: str,
        total_rows: int,
        invalid_rows: int,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        assert self.engine is not None
        if formatted_df.empty:
            raise ValueError("No valid records to predict and persist.")

        t0 = time.perf_counter()
        records, _, _ = build_patient_intelligence_batch(
            self.engine, formatted_df, cfg=self.cfg, harmonize_duplicates=True, compute_shap=True
        )
        ts = datetime.now(timezone.utc).isoformat()
        model_sha = self.engine.manifest.get("artifact_sha256", "")
        cfg_ver = str(self.cfg.get("version", "1.1.0"))
        raw_lookup = formatted_df.set_index("encounter_id").to_dict("index")

        enc_rows = []
        raw_rows = []
        int_rows = []
        shap_rows = []
        items_out = []
        weeks_touched: set[str] = set()

        for r in records:
            weeks_touched.add(r.discharge_week_start)
            contrib_block = r.explanations["model_associated_risk_contributors"]
            shap_rows.append((
                r.encounter_id,
                model_sha,
                json.dumps({
                    "risk_increasing": contrib_block["risk_increasing"],
                    "protective": contrib_block["protective"],
                }),
            ))
            prim_cat = r.interventions[0]["category"] if r.interventions else "Nurse outreach"
            raw_rec = raw_lookup.get(r.encounter_id, {})
            enc_rows.append((
                r.encounter_id,
                r.patient_id,
                r.inferred_attributes["entity_patient_id"],
                r.admit_date,
                r.discharge_date,
                r.discharge_week_start,
                r.source_observations["age"],
                r.source_observations["sex"],
                r.source_observations["payer_type"],
                str(raw_rec.get("admission_type", "Emergency")),
                str(raw_rec.get("department", "General Medicine")),
                r.source_observations["primary_dx_code_raw"],
                r.cleaned_values["primary_dx_norm"],
                r.cleaned_values["primary_dx_cat3"],
                r.cleaned_values["primary_dx_chapter"],
                str(raw_rec.get("discharge_disposition", "Home")),
                r.cleaned_values["followup_scheduled_clean"],
                r.cleaned_values["n_discharge_medications"],
                r.cleaned_values["prior_admissions_6m"],
                r.cleaned_values["prior_admissions_12m"],
                r.inferred_attributes["duplicate_confidence"],
                r.model_predictions["raw_risk_score"],
                r.model_predictions["calibrated_unharmonized_score"],
                r.model_predictions["calibrated_risk_score"],
                r.model_predictions["harmonization_delta"],
                1 if r.safety["requires_clinician_escalation"] else 0,
                prim_cat,
                r.model_predictions["model_version"],
                json.dumps(r.to_dict()),
                source_pathway,
                ts,
                batch_id,
            ))
            raw_clean = {k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v)) for k, v in raw_rec.items()}
            raw_rows.append((r.encounter_id, batch_id, source_pathway, ts, json.dumps(raw_clean), ts))

            for idx_rec, iv in enumerate(r.interventions):
                rec_id = f"{r.encounter_id}:{iv['rule_id']}:{idx_rec}"
                status = "deferred" if iv.get("deferred_reason") else "pending_review"
                int_rows.append((
                    rec_id, r.encounter_id, r.inferred_attributes["entity_patient_id"], r.discharge_week_start,
                    iv["rule_id"], iv["rule_version"], iv["category"], 1 if iv["is_primary"] else 0,
                    iv["responsible_role"], None, status, iv["reason"],
                    json.dumps(iv["triggering_facts"]), json.dumps(iv["missing_info"]),
                    iv["evidence_source"], iv["limitations"], iv.get("deferred_reason"), "", 1, 1, ts,
                ))

            items_out.append({
                "encounter_id": r.encounter_id,
                "patient_id": r.patient_id,
                "entity_patient_id": r.inferred_attributes["entity_patient_id"],
                "discharge_date": r.discharge_date,
                "discharge_week_start": r.discharge_week_start,
                "department": str(raw_rec.get("department", "")),
                "primary_dx_norm": r.cleaned_values["primary_dx_norm"],
                "raw_risk_score": r.model_predictions["raw_risk_score"],
                "calibrated_risk_score": r.model_predictions["calibrated_risk_score"],
                "requires_escalation": bool(r.safety["requires_clinician_escalation"]),
                "primary_intervention": prim_cat,
                "observed_clinical_facts": r.explanations["observed_patient_facts"],
                "risk_increasing_drivers": contrib_block["risk_increasing"],
                "protective_drivers": contrib_block["protective"],
                "model_version": r.model_predictions["model_version"],
                "prediction_timestamp": ts,
            })

        dups_cnt = sum(1 for r in records if r.inferred_attributes.get("duplicate_confidence") in ("HIGH", "MEDIUM"))
        batch_summary = {
            "batch_id": batch_id,
            "source_pathway": source_pathway,
            "filename": filename,
            "total_rows": total_rows,
            "valid_rows": len(records),
            "invalid_rows": invalid_rows,
            "duplicates_detected": dups_cnt,
            "weeks_touched": sorted(weeks_touched),
            "model_version": self.engine.version,
            "prediction_timestamp": ts,
        }

        with self.db._connect() as conn:
            conn.executemany(
                """
                INSERT INTO encounters_index(
                    encounter_id, patient_id, entity_patient_id, admit_date, discharge_date, discharge_week_start,
                    age, sex, payer_type, admission_type, department, primary_dx_code_raw, primary_dx_norm,
                    primary_dx_cat3, primary_dx_chapter, discharge_disposition, followup_scheduled_clean,
                    n_discharge_medications, prior_admissions_6m, prior_admissions_12m, duplicate_confidence,
                    raw_risk_score, calibrated_unharmonized_score, calibrated_risk_score, harmonization_delta,
                    requires_escalation, primary_intervention, model_version, record_json,
                    source_pathway, prediction_timestamp, onboarding_batch_id
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                enc_rows,
            )
            conn.executemany(
                "INSERT OR REPLACE INTO onboarded_raw_encounters VALUES (?,?,?,?,?,?)",
                raw_rows,
            )
            conn.executemany(
                "INSERT OR IGNORE INTO interventions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                int_rows,
            )
            conn.executemany(
                "INSERT OR REPLACE INTO shap_cache(encounter_id, model_sha256, shap_json) VALUES (?, ?, ?)",
                shap_rows,
            )
            conn.execute(
                "INSERT INTO onboarding_batches VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    batch_id, source_pathway, filename, actor, actor_role,
                    total_rows, len(records), invalid_rows, dups_cnt,
                    self.engine.version, json.dumps(batch_summary), ts,
                ),
            )
            self._sync_patients_table(conn, [r.inferred_attributes["entity_patient_id"] for r in records])
            self.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="PATIENTS_ONBOARDED",
                target_type="onboarding_batch",
                target_id=batch_id,
                previous_state=None,
                updated_state=f"valid={len(records)},weeks={','.join(sorted(weeks_touched))}",
                reason=f"Onboarded {len(records)} synthetic record(s) via {source_pathway} ({filename})",
                config_version=cfg_ver,
                model_version=self.engine.version,
                conn=conn,
            )
            conn.commit()

        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.startup_stats["indexed_encounters"] = self._count_indexed()
        return {
            **batch_summary,
            "inference_ms": dt_ms,
            "patients": items_out,
        }

    def _get_wearable_service(self):
        import os

        if os.environ.get("H3_ENABLE_WEARABLES", "1").strip().lower() in ("0", "false", "no"):
            return None
        if not hasattr(self, "wearable_service") or self.wearable_service is None:
            from h3_readmission.wearables.service import WearableCareService

            self.wearable_service = WearableCareService(self)
        return self.wearable_service

    def register_single_patient(self, payload: dict[str, Any], actor: str, actor_role: str) -> dict[str, Any]:
        from datetime import date as _date

        from h3_readmission.onboarding import format_and_validate_upload

        assert self.engine is not None
        enc_id = (payload.get("encounter_id") or "").strip() or f"ONB-{uuid.uuid4().hex[:8].upper()}"
        pat_id = (payload.get("patient_id") or "").strip() or f"UHID-{enc_id}"
        adm = _date.fromisoformat(str(payload["admit_date"]).strip())
        dis = _date.fromisoformat(str(payload["discharge_date"]).strip())
        if dis < adm:
            raise ValueError(f"discharge_date ({dis}) cannot precede admit_date ({adm}).")
        los = payload.get("length_of_stay_days") or max(1, (dis - adm).days)
        sec_codes = payload.get("secondary_dx_codes") or ""
        n_sec = payload.get("n_secondary_dx")
        if n_sec is None:
            tokens = [t.strip() for t in str(sec_codes).replace(";", ",").split(",") if t.strip()]
            n_sec = len(tokens)
        p6 = int(payload.get("prior_admissions_6m") or 0)
        p12 = int(payload.get("prior_admissions_12m") if payload.get("prior_admissions_12m") is not None else p6)
        if p12 < p6:
            p12 = p6

        row = {
            **payload,
            "encounter_id": enc_id,
            "patient_id": pat_id,
            "length_of_stay_days": int(los),
            "n_secondary_dx": int(n_sec),
            "prior_admissions_6m": p6,
            "prior_admissions_12m": p12,
        }
        enroll_req = bool(row.pop("enroll_for_recovery", False))
        fmt_res = format_and_validate_upload(
            pd.DataFrame([row]),
            existing_encounter_ids=self._existing_encounter_ids(),
            normalizer=self.engine.normalizer,
        )
        if fmt_res["invalid_count"] > 0:
            err_msg = "; ".join(f"{e['column']}: {e['reason']}" for e in fmt_res["error_rows"])
            raise ValueError(f"Validation failed: {err_msg}")

        batch_id = f"ONB-REG-{uuid.uuid4().hex[:8]}"
        res = self._persist_onboarded_dataframe(
            fmt_res["formatted_df"],
            source_pathway="individual_registration",
            batch_id=batch_id,
            filename="guided_form",
            total_rows=1,
            invalid_rows=0,
            actor=actor,
            actor_role=actor_role,
        )
        res["derived_fields_applied"] = {
            "encounter_id": enc_id,
            "patient_id": pat_id,
            "length_of_stay_days": int(los),
            "n_secondary_dx": int(n_sec),
            "prior_admissions_12m": p12,
        }
        res["cleaning_summary"] = fmt_res["cleaning_summary"]
        if enroll_req:
            ws = self._get_wearable_service()
            if ws is not None:
                res["recovery_enrollment_code"] = ws.generate_enrollment_code_for_encounter(
                    encounter_id=enc_id, actor=actor, actor_role=actor_role, ttl_minutes=120
                )
        return res

    def preview_onboarding_upload(
        self,
        raw_bytes: bytes,
        filename: str,
        column_mapping: dict[str, str | None] | None = None,
    ) -> dict[str, Any]:
        from h3_readmission.onboarding import format_and_validate_upload, parse_tabular_upload

        assert self.engine is not None
        raw_df = parse_tabular_upload(raw_bytes, filename)
        if raw_df.empty:
            raise ValueError("Uploaded dataset contains 0 data rows.")
        res = format_and_validate_upload(
            raw_df,
            column_mapping=column_mapping,
            existing_encounter_ids=self._existing_encounter_ids(),
            normalizer=self.engine.normalizer,
        )
        res.pop("formatted_df", None)
        return {"filename": filename, **res}

    def commit_onboarding_upload(
        self,
        raw_bytes: bytes,
        filename: str,
        column_mapping: dict[str, str | None] | None = None,
        *,
        skip_invalid: bool = True,
        source_pathway: str = "bulk_import",
        actor: str = "system",
        actor_role: str = "care_coordinator",
    ) -> dict[str, Any]:
        from h3_readmission.onboarding import format_and_validate_upload, parse_tabular_upload

        assert self.engine is not None
        raw_df = parse_tabular_upload(raw_bytes, filename)
        if raw_df.empty:
            raise ValueError("Uploaded dataset contains 0 data rows.")
        res = format_and_validate_upload(
            raw_df,
            column_mapping=column_mapping,
            existing_encounter_ids=self._existing_encounter_ids(),
            normalizer=self.engine.normalizer,
        )
        if res["invalid_count"] > 0 and not skip_invalid:
            raise ValueError(f"{res['invalid_count']} row(s) failed validation; download error report or enable skip_invalid=true.")
        if res["valid_count"] == 0:
            raise ValueError("Zero valid rows remain after validation; cannot onboard batch.")

        batch_id = f"ONB-BULK-{uuid.uuid4().hex[:8]}"
        persisted = self._persist_onboarded_dataframe(
            res["formatted_df"],
            source_pathway=source_pathway,
            batch_id=batch_id,
            filename=filename,
            total_rows=res["total_rows"],
            invalid_rows=res["invalid_count"],
            actor=actor,
            actor_role=actor_role,
        )
        return {
            **persisted,
            "cleaning_summary": res["cleaning_summary"],
            "duplication_summary": res["duplication_summary"],
            "error_rows": res["error_rows"],
            "validation_error_report_csv": res["validation_error_report_csv"],
        }

    def ingest_hospital_discharges(
        self,
        records: list[dict[str, Any]],
        *,
        source_system: str,
        column_mapping: dict[str, str | None] | None,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        from h3_readmission.onboarding import format_and_validate_upload

        assert self.engine is not None
        raw_df = pd.DataFrame(records)
        res = format_and_validate_upload(
            raw_df,
            column_mapping=column_mapping,
            existing_encounter_ids=self._existing_encounter_ids(),
            normalizer=self.engine.normalizer,
        )
        if res["valid_count"] == 0:
            raise ValueError("All API discharge records failed schema validation.")

        batch_id = f"ONB-HIS-{uuid.uuid4().hex[:8]}"
        persisted = self._persist_onboarded_dataframe(
            res["formatted_df"],
            source_pathway="hospital_api",
            batch_id=batch_id,
            filename=source_system,
            total_rows=res["total_rows"],
            invalid_rows=res["invalid_count"],
            actor=actor,
            actor_role=actor_role,
        )
        return {
            **persisted,
            "source_system": source_system,
            "integration_boundary_note": "Authenticated HIS/EHR REST ingestion endpoint active; not pre-connected to an external live hospital EHR.",
            "error_rows": res["error_rows"],
        }

    def list_onboarding_batches(self, limit: int = 25) -> list[dict[str, Any]]:
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM onboarding_batches ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["summary"] = json.loads(d.pop("summary_json") or "{}")
            out.append(d)
        return out

    def extract_pdf_draft(
        self,
        files: list[tuple[str, bytes, str]],
        *,
        patient_id: str | None = None,
        encounter_id: str | None = None,
        actor: str = "system",
        actor_role: str = "registration_officer",
    ) -> dict[str, Any]:
        from h3_readmission.pdf_ingestion import parse_pdf_documents_to_draft

        assert self.engine is not None
        draft = parse_pdf_documents_to_draft(
            files,
            patient_id_hint=patient_id,
            encounter_id_hint=encounter_id,
            existing_encounter_ids=self._existing_encounter_ids(),
            normalizer=self.engine.normalizer,
        )
        ts = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            for d in draft["documents"]:
                conn.execute(
                    """
                    INSERT INTO uploaded_documents(
                        document_id, draft_id, encounter_id, entity_patient_id, patient_id_hint,
                        document_type, filename, content_sha256, byte_size, page_count, has_text_layer,
                        status, warnings_json, uploaded_by, uploaded_role, uploaded_at
                    ) VALUES (?, ?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, 'parsed_pending_confirmation', ?, ?, ?, ?)
                    """,
                    (
                        d["document_id"], draft["draft_id"], patient_id, d["document_type"],
                        d["filename"], d["content_sha256"], d["byte_size"], d["page_count"],
                        1 if d["has_text_layer"] else 0, json.dumps(d["warnings"]), actor, actor_role, ts,
                    ),
                )
            conn.execute(
                """
                INSERT INTO document_extractions(
                    draft_id, encounter_id, entity_patient_id, status, extracted_fields_json,
                    field_provenance_json, conflicts_json, missing_mandatory_json,
                    missing_optional_json, validation_json, created_by, created_at
                ) VALUES (?, NULL, NULL, 'pending_confirmation', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft["draft_id"],
                    json.dumps(draft["extracted_fields"]),
                    json.dumps(draft["field_provenance"]),
                    json.dumps(draft["conflicts"]),
                    json.dumps(draft["missing_mandatory_fields"]),
                    json.dumps(draft["missing_optional_fields"]),
                    json.dumps(draft["validation"]),
                    actor,
                    ts,
                ),
            )
            self.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="PDF_EXTRACTION_DRAFT_CREATED",
                target_type="document_draft",
                target_id=draft["draft_id"],
                previous_state=None,
                updated_state="pending_confirmation",
                reason=f"Extracted {len(draft['documents'])} PDF file(s); conflicts={len(draft['conflicts'])}",
                config_version=str(self.cfg.get("version", "1.0.0")),
                model_version=self.engine.version,
                conn=conn,
            )
            conn.commit()
        return draft

    def get_pdf_draft(self, draft_id: str) -> dict[str, Any]:
        with self.db._connect() as conn:
            ext = conn.execute("SELECT * FROM document_extractions WHERE draft_id = ?", (draft_id,)).fetchone()
            if not ext:
                raise KeyError(f"PDF extraction draft '{draft_id}' not found.")
            docs = conn.execute(
                "SELECT * FROM uploaded_documents WHERE draft_id = ? ORDER BY uploaded_at ASC",
                (draft_id,),
            ).fetchall()
        doc_items = []
        for d in docs:
            dd = dict(d)
            dd["warnings"] = json.loads(dd.pop("warnings_json") or "[]")
            dd["has_text_layer"] = bool(dd["has_text_layer"])
            doc_items.append(dd)
        return {
            "draft_id": ext["draft_id"],
            "status": ext["status"],
            "encounter_id": ext["encounter_id"],
            "entity_patient_id": ext["entity_patient_id"],
            "documents": doc_items,
            "extracted_fields": json.loads(ext["extracted_fields_json"] or "{}"),
            "field_provenance": json.loads(ext["field_provenance_json"] or "{}"),
            "conflicts": json.loads(ext["conflicts_json"] or "[]"),
            "missing_mandatory_fields": json.loads(ext["missing_mandatory_json"] or "[]"),
            "missing_optional_fields": json.loads(ext["missing_optional_json"] or "[]"),
            "validation": json.loads(ext["validation_json"] or "{}"),
            "created_by": ext["created_by"],
            "created_at": ext["created_at"],
            "confirmed_by": ext["confirmed_by"],
            "confirmed_at": ext["confirmed_at"],
        }

    def confirm_pdf_draft(
        self,
        *,
        draft_id: str,
        confirm: bool,
        fields: dict[str, Any],
        resolved_conflicts: dict[str, Any],
        enroll_for_recovery: bool,
        note: str,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if not confirm:
            raise ValueError("Explicit staff confirmation (confirm=true) is required before persistence.")

        draft = self.get_pdf_draft(draft_id)
        if draft["status"] == "confirmed":
            raise ConflictError(f"PDF draft '{draft_id}' has already been confirmed.")

        merged_fields = dict(fields)
        for k, v in resolved_conflicts.items():
            merged_fields[k] = v

        # Every detected cross-document conflict must be explicitly resolved by staff
        unresolved = [c["field"] for c in draft["conflicts"] if c["field"] not in resolved_conflicts]
        if unresolved:
            raise ValueError(f"Explicitly resolve extracted document conflicts in resolved_conflicts before confirmation: {unresolved}")

        merged_fields["enroll_for_recovery"] = enroll_for_recovery
        onboarded = self.register_single_patient(merged_fields, actor=actor, actor_role=actor_role)
        confirmed_pat = onboarded["patients"][0]
        enc_id = confirmed_pat["encounter_id"]
        ent_id = confirmed_pat["entity_patient_id"]
        ts = datetime.now(timezone.utc).isoformat()
        assert self.engine is not None

        with self.db._connect() as conn:
            conn.execute(
                "UPDATE encounters_index SET source_pathway = 'pdf_document_import' WHERE encounter_id = ?",
                (enc_id,),
            )
            conn.execute(
                "UPDATE onboarded_raw_encounters SET source_pathway = 'pdf_document_import' WHERE encounter_id = ?",
                (enc_id,),
            )
            conn.execute(
                "UPDATE onboarding_batches SET source_pathway = 'pdf_document_import' WHERE batch_id = ?",
                (onboarded["batch_id"],),
            )
            conn.execute(
                """
                UPDATE uploaded_documents
                SET status = 'confirmed', encounter_id = ?, entity_patient_id = ?, confirmed_by = ?, confirmed_at = ?
                WHERE draft_id = ?
                """,
                (enc_id, ent_id, actor, ts, draft_id),
            )
            conn.execute(
                """
                UPDATE document_extractions
                SET status = 'confirmed', encounter_id = ?, entity_patient_id = ?,
                    confirmed_record_json = ?, confirmation_note = ?, confirmed_by = ?, confirmed_at = ?
                WHERE draft_id = ?
                """,
                (enc_id, ent_id, json.dumps(merged_fields), note, actor, ts, draft_id),
            )
            self.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="PDF_DRAFT_CONFIRMED_AND_ONBOARDED",
                target_type="document_draft",
                target_id=draft_id,
                previous_state="pending_confirmation",
                updated_state=f"confirmed:{enc_id}",
                reason=note or f"Confirmed PDF extraction and predicted risk for {enc_id}",
                config_version=str(self.cfg.get("version", "1.0.0")),
                model_version=self.engine.version,
                conn=conn,
            )
            conn.commit()

        onboarded["source_pathway"] = "pdf_document_import"
        onboarded["draft_id"] = draft_id
        onboarded["linked_documents"] = [d["document_id"] for d in draft["documents"]]
        return onboarded

    def export_onboarded_json(
        self,
        *,
        week: str | None = None,
        batch_id: str | None = None,
        source_pathway: str | None = None,
        limit: int = 500,
    ) -> dict[str, Any]:
        clauses = ["COALESCE(source_pathway, 'official_test_dataset') != 'official_test_dataset'"]
        params: list[Any] = []
        if week:
            clauses.append("discharge_week_start = ?")
            params.append(week)
        if batch_id:
            clauses.append("onboarding_batch_id = ?")
            params.append(batch_id)
        if source_pathway:
            clauses.append("source_pathway = ?")
            params.append(source_pathway)
        where_sql = " AND ".join(clauses)
        with self.db._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT encounter_id, patient_id, entity_patient_id, admit_date, discharge_date,
                       discharge_week_start, department, primary_dx_norm, calibrated_risk_score,
                       requires_escalation, primary_intervention, model_version, source_pathway,
                       prediction_timestamp, onboarding_batch_id, record_json
                FROM encounters_index
                WHERE {where_sql}
                ORDER BY prediction_timestamp DESC, calibrated_risk_score DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            rec = json.loads(d.pop("record_json") or "{}")
            d["explanations"] = rec.get("explanations", {})
            d["interventions"] = rec.get("interventions", [])
            items.append(d)
        return {"count": len(items), "items": items}

    # ---------------------------- Worklists & Exports ----------------------------
    def generate_worklist(
        self,
        discharge_week_start: str,
        capacity: int = 50,
        waitlist_size: int = 15,
        mode: str = "operational",
        forced_entity_ids: dict[str, str] | None = None,
        excluded_entity_ids: dict[str, str] | None = None,
        actor: str = "system",
        actor_role: str = "care_coordinator",
    ) -> dict[str, Any]:
        assert self.engine is not None
        with self.db._connect() as conn:
            rows = conn.execute(
                "SELECT record_json FROM encounters_index WHERE discharge_week_start = ?",
                (discharge_week_start,),
            ).fetchall()
        if not rows:
            raise KeyError(f"No encounters found for discharge week: {discharge_week_start}")

        recs = [PatientIntelligenceRecord(**json.loads(r["record_json"])) for r in rows]
        cfg_ver = str(self.cfg.get("version", "1.0.0"))

        if mode == "official":
            df_wk = pd.DataFrame([{"encounter_id": r.encounter_id, "risk_score": r.model_predictions["calibrated_risk_score"], "discharge_week_start": r.discharge_week_start} for r in recs])
            top_df = select_official_top_k_encounters(df_wk, k=capacity)
            payload = {
                "discharge_week_start": discharge_week_start,
                "mode": "official",
                "capacity": capacity,
                "n_week_encounters": len(recs),
                "selected": top_df.to_dict("records"),
                "waitlist": [],
                "staff_workload": {},
            }
        else:
            payload = build_operational_weekly_call_list(
                recs, discharge_week_start, capacity=capacity, waitlist_size=waitlist_size,
                cfg=self.cfg, forced_entity_ids=forced_entity_ids, excluded_entity_ids=excluded_entity_ids,
            )
            payload["mode"] = "operational"

        wl_id = f"WL-{discharge_week_start}-{mode}-{uuid.uuid4().hex[:8]}"
        ts = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            conn.execute(
                "INSERT INTO worklists VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (wl_id, discharge_week_start, mode, capacity, waitlist_size, cfg_ver, self.engine.version, "draft", None, None, ts, json.dumps(payload)),
            )
            self.db.append_audit(
                actor, actor_role, "WORKLIST_GENERATED", "worklist", wl_id,
                None, "draft", f"week={discharge_week_start}, mode={mode}, cap={capacity}",
                cfg_ver, self.engine.version, conn=conn,
            )
            conn.commit()
        return {"worklist_id": wl_id, "status": "draft", "config_version": cfg_ver, "model_version": self.engine.version, "created_at": ts, **payload}

    def list_worklists(self, week: str | None = None) -> list[dict[str, Any]]:
        with self.db._connect() as conn:
            if week:
                rows = conn.execute(
                    "SELECT worklist_id, discharge_week_start, mode, capacity, waitlist_size, config_version, model_version, status, approved_by, approved_at, created_at FROM worklists WHERE discharge_week_start = ? ORDER BY created_at DESC",
                    (week,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT worklist_id, discharge_week_start, mode, capacity, waitlist_size, config_version, model_version, status, approved_by, approved_at, created_at FROM worklists ORDER BY created_at DESC LIMIT 50"
                ).fetchall()
        return [dict(r) for r in rows]

    def get_worklist(self, worklist_id: str) -> dict[str, Any]:
        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM worklists WHERE worklist_id = ?", (worklist_id,)).fetchone()
            if not row:
                raise KeyError(f"Worklist not found: {worklist_id}")
        payload = json.loads(row["payload_json"])
        return {
            "worklist_id": row["worklist_id"],
            "status": row["status"],
            "approved_by": row["approved_by"],
            "approved_at": row["approved_at"],
            "config_version": row["config_version"],
            "model_version": row["model_version"],
            "created_at": row["created_at"],
            **payload,
        }

    def approve_worklist(self, worklist_id: str, actor: str, actor_role: str, note: str) -> dict[str, Any]:
        assert self.engine is not None
        ts = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM worklists WHERE worklist_id = ?", (worklist_id,)).fetchone()
            if not row:
                raise KeyError(f"Worklist not found: {worklist_id}")
            prev = row["status"]
            conn.execute(
                "UPDATE worklists SET status = 'approved', approved_by = ?, approved_at = ? WHERE worklist_id = ?",
                (actor, ts, worklist_id),
            )
            self.db.append_audit(
                actor, actor_role, "WORKLIST_APPROVED", "worklist", worklist_id,
                prev, "approved", note, row["config_version"], self.engine.version, conn=conn,
            )
            conn.commit()
        return self.get_worklist(worklist_id)

    def export_worklist_files(self, worklist_id: str) -> tuple[Path, Path]:
        wl = self.get_worklist(worklist_id)
        if wl.get("mode") != "operational":
            raise ValueError("Printable 1-page call list export is supported for operational worklists.")
        out_dir = self.paths.reports_dir / "exports"
        return export_monday_morning_call_list(
            wl, out_csv=out_dir / f"{worklist_id}.csv", out_pdf=out_dir / f"{worklist_id}.pdf",
            hospital_name=self.cfg["hospital_name"],
        )

    # ---------------------------- Interventions & Staff ----------------------------
    def list_interventions(self, week: str | None = None, status: str | None = None, role: str | None = None, page: int = 1, page_size: int = 50) -> dict[str, Any]:
        clauses = ["1=1"]
        params: list[Any] = []
        if week:
            clauses.append("discharge_week_start = ?")
            params.append(week)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if role:
            clauses.append("responsible_role = ?")
            params.append(role)
        where_sql = " AND ".join(clauses)
        offset = (max(1, page) - 1) * page_size
        with self.db._connect() as conn:
            total = int(conn.execute(f"SELECT COUNT(*) FROM interventions WHERE {where_sql}", params).fetchone()[0])
            rows = conn.execute(
                f"SELECT * FROM interventions WHERE {where_sql} ORDER BY is_primary DESC, updated_at DESC LIMIT ? OFFSET ?",
                [*params, page_size, offset],
            ).fetchall()
        return {"page": page, "page_size": page_size, "total": total, "items": [dict(r) for r in rows]}

    def act_on_intervention(
        self,
        recommendation_id: str,
        action: str,
        actor: str,
        actor_role: str,
        assigned_staff: str | None = None,
        reason: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        assert self.engine is not None
        action_to_status = {
            "approve": "approved",
            "reject": "rejected",
            "assign": "assigned",
            "reassign": "reassigned",
            "defer": "deferred",
            "contact_attempted": "contact_attempted",
            "contact_completed": "contact_completed",
            "contact_unsuccessful": "contact_unsuccessful",
            "follow_up_arranged": "follow_up_arranged",
            "escalate": "escalated",
            "complete": "completed",
            "close": "closed",
        }
        target_status = action_to_status[action]
        cfg_ver = str(self.cfg.get("version", "1.0.0"))
        pharm_avail = bool(self.cfg["staff"]["roles"]["pharmacist"]["available"])

        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM interventions WHERE recommendation_id = ?", (recommendation_id,)).fetchone()
            if not row:
                raise KeyError(f"Intervention not found: {recommendation_id}")
            prev_status = row["status"]
            if target_status not in INTERVENTION_TRANSITIONS.get(prev_status, set()):
                raise ValueError(f"Invalid intervention transition: {prev_status} -> {target_status}")

            # Safeguard: never assign pharmacist-only task to a nurse or when pharmacist is unavailable
            if target_status in ("assigned", "reassigned"):
                if not assigned_staff:
                    raise ValueError("assigned_staff is required for assign/reassign.")
                if row["responsible_role"] == "pharmacist":
                    if not pharm_avail:
                        raise ValueError("Pharmacist is currently unavailable; pharmacist medication reconciliation must be deferred, not assigned.")
                    if not assigned_staff.lower().startswith("pharmacist"):
                        raise ValueError("Pharmacist-specific intervention cannot be assigned to non-pharmacist staff.")

            if target_status in ("rejected", "closed", "deferred") and not (reason or note):
                raise ValueError(f"Action '{action}' requires a documented reason.")

            new_staff = assigned_staff if assigned_staff is not None else row["assigned_staff"]
            new_def = reason if target_status == "deferred" else row["deferred_reason"]
            new_notes = (row["notes"] + "\n" + note).strip() if note else row["notes"]
            ts = datetime.now(timezone.utc).isoformat()
            cur = conn.execute(
                """
                UPDATE interventions
                SET status = ?, assigned_staff = ?, deferred_reason = ?, notes = ?, version = version + 1, updated_at = ?
                WHERE recommendation_id = ? AND version = ?
                """,
                (target_status, new_staff, new_def, new_notes, ts, recommendation_id, row["version"]),
            )
            if cur.rowcount == 0:
                raise ConflictError("Concurrent modification detected on intervention record.")
            self.db.append_audit(
                actor, actor_role, f"INTERVENTION_{action.upper()}", "intervention", recommendation_id,
                prev_status, target_status, reason or note, cfg_ver, self.engine.version, conn=conn,
            )
            conn.commit()
            updated = dict(conn.execute("SELECT * FROM interventions WHERE recommendation_id = ?", (recommendation_id,)).fetchone())
        return updated

    def get_staff_summary(self, week: str | None = None) -> dict[str, Any]:
        roles_cfg = self.cfg["staff"]["roles"]
        enforce_limits = bool(self.cfg["staff"].get("enforce_staff_workload_limits", True))
        nurse_cap = int(roles_cfg.get("nurse", {}).get("max_weekly_patients", 22))
        pharm_cap = int(roles_cfg.get("pharmacist", {}).get("max_weekly_patients", 15))
        clauses = ["1=1"]
        params: list[Any] = []
        if week:
            clauses.append("discharge_week_start = ?")
            params.append(week)
        where_sql = " AND ".join(clauses)
        with self.db._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT assigned_staff, status, COUNT(*) AS tasks, COUNT(DISTINCT entity_patient_id) AS unique_patients
                FROM interventions
                WHERE {where_sql} AND assigned_staff IS NOT NULL
                GROUP BY assigned_staff, status
                """,
                params,
            ).fetchall()
            deferred_cnt = int(conn.execute(f"SELECT COUNT(*) FROM interventions WHERE {where_sql} AND status = 'deferred'", params).fetchone()[0])

            # Also include latest operational worklist slot counts so StaffPage reflects live call-list workload
            wl_row = None
            if week:
                wl_row = conn.execute(
                    "SELECT payload_json FROM worklists WHERE discharge_week_start = ? AND mode = 'operational' ORDER BY created_at DESC LIMIT 1",
                    (week,),
                ).fetchone()

        agg: dict[str, dict[str, Any]] = {}
        for i in range(1, max(1, int(roles_cfg.get("nurse", {}).get("count", 2))) + 1):
            slot = f"Nurse-{i}"
            agg[slot] = {"staff_member": slot, "role": "nurse", "unique_patients": 0, "total_tasks": 0, "pending_tasks": 0, "completed_tasks": 0, "max_weekly_patients": nurse_cap}
        for i in range(1, max(1, int(roles_cfg.get("pharmacist", {}).get("count", 1))) + 1):
            slot = f"Pharmacist-{i}"
            agg[slot] = {"staff_member": slot, "role": "pharmacist", "unique_patients": 0, "total_tasks": 0, "pending_tasks": 0, "completed_tasks": 0, "max_weekly_patients": pharm_cap}

        if wl_row:
            payload = json.loads(wl_row["payload_json"])
            for s in payload.get("selected", []):
                slot = str(s.get("assigned_staff_slot") or "Unassigned")
                entry = agg.setdefault(slot, {
                    "staff_member": slot,
                    "role": str(s.get("assigned_role", "nurse")),
                    "unique_patients": 0,
                    "total_tasks": 0,
                    "pending_tasks": 0,
                    "completed_tasks": 0,
                    "max_weekly_patients": pharm_cap if "Pharmacist" in slot else nurse_cap,
                })
                entry["unique_patients"] += 1
                entry["total_tasks"] += 1 + len(s.get("secondary_interventions", []))
                if "deferred" in slot.lower():
                    entry["pending_tasks"] += 1
                else:
                    entry["pending_tasks"] += 1
                if "DEFERRED" in slot:
                    deferred_cnt = max(deferred_cnt, entry["unique_patients"])

        for r in rows:
            slot = str(r["assigned_staff"])
            entry = agg.setdefault(slot, {
                "staff_member": slot,
                "role": "pharmacist" if "pharmacist" in slot.lower() else "nurse",
                "unique_patients": 0,
                "total_tasks": 0,
                "pending_tasks": 0,
                "completed_tasks": 0,
                "max_weekly_patients": pharm_cap if "pharmacist" in slot.lower() else nurse_cap,
            })
            if not wl_row:
                entry["unique_patients"] += int(r["unique_patients"])
                entry["total_tasks"] += int(r["tasks"])
            if r["status"] in ("pending_review", "approved", "assigned", "reassigned", "contact_attempted", "contact_unsuccessful"):
                entry["pending_tasks"] += int(r["tasks"]) if not wl_row else 0
            elif r["status"] in ("completed", "contact_completed", "follow_up_arranged"):
                entry["completed_tasks"] += int(r["tasks"])

        breakdown = []
        for item in agg.values():
            cap_val = max(1, int(item["max_weekly_patients"]))
            item["utilization_pct"] = round(min(100.0, (item["unique_patients"] / cap_val) * 100.0), 1)
            breakdown.append(item)

        return {
            "roles_config": roles_cfg,
            "enforce_staff_workload_limits": enforce_limits,
            "workload_limit_note": "Per-staff weekly patient limits are configurable operational guardrails (no cross-role pharmacist-to-nurse reassignment).",
            "deferred_interventions_count": deferred_cnt,
            "staff_breakdown": breakdown,
            "assignments": [dict(r) for r in rows],
        }

    # ---------------------------- Fairness, Impact, Model, Config ----------------------------
    def get_fairness_report(self) -> dict[str, Any]:
        p2 = json.loads((self.paths.reports_dir / "phase2_final_evaluation_and_production.json").read_text(encoding="utf-8"))
        p3 = json.loads((self.paths.reports_dir / "phase3_cds_summary.json").read_text(encoding="utf-8"))
        with self.db._connect() as conn:
            test_dem = {}
            for col in ("age", "sex", "payer_type"):
                if col == "age":
                    rows = conn.execute("""
                        SELECT CASE WHEN age < 40 THEN '<40' WHEN age < 60 THEN '40-59' WHEN age < 75 THEN '60-74' ELSE '75+' END AS grp,
                               COUNT(*) AS n, ROUND(AVG(calibrated_risk_score), 4) AS mean_predicted_risk
                        FROM encounters_index GROUP BY grp
                    """).fetchall()
                else:
                    rows = conn.execute(f"SELECT {col} AS grp, COUNT(*) AS n, ROUND(AVG(calibrated_risk_score), 4) AS mean_predicted_risk FROM encounters_index GROUP BY {col}").fetchall()
                test_dem[col] = [dict(r) for r in rows]

        return {
            "labeled_holdout_evaluation": {
                "cohort": p2["locked_holdout_evaluation"]["cohort"],
                "n_encounters": p2["locked_holdout_evaluation"]["n_encounters"],
                "subgroups_cal": p2["locked_holdout_evaluation"]["subgroups_cal"],
                "policy_comparison": p3["fairness_policy_comparison_holdout"],
                "policy_summary": p3.get("fairness_policy_comparison_oos", {}).get("policy_summary", {}),
            },
            "unlabeled_test_demographic_and_prediction_summary": {
                "cohort": "official_test_unlabeled_5486",
                "note": "Ground-truth outcomes are hidden for test.csv; only demographic counts and predicted probabilities are reported.",
                "groups": test_dem,
            },
        }

    def simulate_impact(
        self,
        discharge_week_start: str | None = None,
        capacity: int = 50,
        scenario: str = "moderate",
        contact_success_prob: float | None = None,
        relative_risk_reduction: float | None = None,
    ) -> dict[str, Any]:
        if scenario == "custom":
            if contact_success_prob is None or relative_risk_reduction is None:
                raise ValueError("Custom scenario requires contact_success_prob and relative_risk_reduction.")
            c_prob, rrr = contact_success_prob, relative_risk_reduction
        else:
            sc = self.cfg["impact_scenarios"][scenario]
            c_prob = contact_success_prob if contact_success_prob is not None else sc["contact_success_prob"]
            rrr = relative_risk_reduction if relative_risk_reduction is not None else sc["relative_risk_reduction"]

        with self.db._connect() as conn:
            if discharge_week_start:
                rows = conn.execute(
                    "SELECT MAX(calibrated_risk_score) AS r FROM encounters_index WHERE discharge_week_start = ? GROUP BY entity_patient_id ORDER BY r DESC LIMIT ?",
                    (discharge_week_start, capacity),
                ).fetchall()
                n_weeks = 1
                period_label = discharge_week_start
            else:
                weeks = [r["week"] for r in self.list_weeks()]
                rows = []
                for wk in weeks:
                    rows.extend(conn.execute(
                        "SELECT MAX(calibrated_risk_score) AS r FROM encounters_index WHERE discharge_week_start = ? GROUP BY entity_patient_id ORDER BY r DESC LIMIT ?",
                        (wk, capacity),
                    ).fetchall())
                n_weeks = len(weeks)
                period_label = f"all_{n_weeks}_test_weeks"

        risks = np.array([float(r["r"]) for r in rows], dtype=float)
        res = estimate_scenario_impact(risks, c_prob, rrr, f"{scenario}_{period_label}_K{capacity}")
        res["period"] = period_label
        res["n_weeks"] = n_weeks
        res["capacity_per_week"] = capacity
        res["weekly_avg_averted"] = round(res["estimated_readmissions_averted"] / max(1, n_weeks), 3)
        res["formula"] = "estimated_readmissions_averted = sum(calibrated_risk) * contact_success_prob * relative_risk_reduction"
        return res

    def get_public_summary(self) -> dict[str, Any]:
        """Non-PHI public model & validation summary for the unauthenticated landing page."""

        assert self.engine is not None
        p2_path = self.paths.reports_dir / "phase2_final_evaluation_and_production.json"
        p2 = json.loads(p2_path.read_text(encoding="utf-8")) if p2_path.exists() else {}
        primary_eval = p2.get("primary_26w_first_stay_evaluation") or p2.get("locked_holdout_evaluation") or {}
        selected_metrics = primary_eval.get("selected_v1_1_0_first_stay_oof_platt") or primary_eval.get("frozen_cb_d4_l2_10_cal") or {}
        baseline_metrics = primary_eval.get("baseline_logreg") or {}
        return {
            "hospital_name": self.cfg.get("hospital_name", "Chandrapuri District Hospital"),
            "model_version": self.engine.version,
            "calibration_method": self.engine.manifest.get("calibration_method"),
            "n_test_encounters": int(self.startup_stats.get("indexed_encounters", 5486)),
            "n_features": int(self.engine.manifest.get("n_features", 95)),
            "weekly_outreach_capacity": int(self.cfg.get("prioritization", {}).get("default_weekly_capacity", 50)),
            "primary_eval_cohort": primary_eval.get("cohort", "org_26w_first_stay"),
            "primary_score": selected_metrics.get("primary_score"),
            "baseline_primary_score": baseline_metrics.get("primary_score"),
            "ece": selected_metrics.get("ece"),
            "baseline_ece": baseline_metrics.get("ece"),
            "recall_at_50": selected_metrics.get("recall_at_50"),
            "local_demo_mode_enabled": False,
        }

    def get_model_verification_report(self) -> dict[str, Any]:
        assert self.engine is not None
        p2 = json.loads((self.paths.reports_dir / "phase2_final_evaluation_and_production.json").read_text(encoding="utf-8"))
        p3_gate = json.loads((self.paths.reports_dir / "phase3_production_verification.json").read_text(encoding="utf-8"))
        p1_lb = json.loads((self.paths.reports_dir / "phase1_leaderboard.json").read_text(encoding="utf-8"))
        return {
            "manifest": self.engine.manifest,
            "verification_gate": p3_gate,
            "primary_26w_first_stay_evaluation": p2.get("primary_26w_first_stay_evaluation", p2["locked_holdout_evaluation"]),
            "locked_holdout_evaluation": p2["locked_holdout_evaluation"],
            "phase1_leaderboard": p1_lb["leaderboard"],
            "reproduction_command": "python -m h3_readmission.phase2_finalize",
        }

    def update_config(
        self,
        actor: str,
        actor_role: str,
        default_weekly_capacity: int | None = None,
        reserve_waitlist_size: int | None = None,
        pharmacist_available: bool | None = None,
        nurse_count: int | None = None,
        nurse_max_weekly_patients: int | None = None,
        pharmacist_max_weekly_patients: int | None = None,
        enforce_staff_workload_limits: bool | None = None,
        preview_only: bool = False,
        reason: str = "Configuration update",
    ) -> dict[str, Any]:
        assert self.engine is not None
        proposed = json.loads(json.dumps(self.cfg))
        if default_weekly_capacity is not None:
            proposed["prioritization"]["default_weekly_capacity"] = default_weekly_capacity
        if reserve_waitlist_size is not None:
            proposed["prioritization"]["reserve_waitlist_size"] = reserve_waitlist_size
        if pharmacist_available is not None:
            proposed["staff"]["roles"]["pharmacist"]["available"] = pharmacist_available
        if nurse_count is not None:
            proposed["staff"]["roles"]["nurse"]["count"] = nurse_count
        if nurse_max_weekly_patients is not None:
            proposed["staff"]["roles"]["nurse"]["max_weekly_patients"] = nurse_max_weekly_patients
        if pharmacist_max_weekly_patients is not None:
            proposed["staff"]["roles"]["pharmacist"]["max_weekly_patients"] = pharmacist_max_weekly_patients
        if enforce_staff_workload_limits is not None:
            proposed["staff"]["enforce_staff_workload_limits"] = enforce_staff_workload_limits

        if preview_only:
            return {"preview_only": True, "proposed_config": proposed, "note": "Existing approved worklists remain unchanged."}

        prev_ver = str(self.cfg.get("version", "1.0.0"))
        parts = prev_ver.split(".")
        new_ver = f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}" if len(parts) == 3 and parts[2].isdigit() else f"{prev_ver}.1"
        proposed["version"] = new_ver
        self.cfg = proposed

        ts = datetime.now(timezone.utc).isoformat()
        with self.db._connect() as conn:
            conn.execute(
                "INSERT INTO config_snapshots(config_version, updated_by, reason, config_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (new_ver, actor, reason, json.dumps(proposed), ts),
            )
            self.db.append_audit(
                actor, actor_role, "CONFIG_UPDATED", "config", new_ver,
                prev_ver, new_ver, reason, new_ver, self.engine.version, conn=conn,
            )
            conn.commit()
        replanned = []
        if hasattr(self, "wearable_service") and self.wearable_service is not None:
            try:
                replanned = self.wearable_service.orchestrator.replan_for_environment_change(
                    reason=f"Config updated ({reason}; pharmacist_available={proposed['staff']['roles']['pharmacist']['available']})",
                    actor=actor,
                    actor_role=actor_role,
                )
            except Exception as exc:  # Preserve core config flow if agent subsystem is unavailable
                logging.getLogger(__name__).warning("Agent replanning skipped during config update: %s", exc)
        return {"preview_only": False, "config": self.cfg, "agent_replanned": replanned}
