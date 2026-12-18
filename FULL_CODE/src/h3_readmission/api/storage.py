"""SQLite persistence, indexing, lazy SHAP cache, worklists, interventions, and hash-chained audit log."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "1.1.0"

INTERVENTION_TRANSITIONS: dict[str, set[str]] = {
    "pending_review": {"approved", "rejected", "deferred", "escalated", "closed", "contact_attempted", "contact_completed", "follow_up_arranged"},
    "approved": {"assigned", "deferred", "escalated", "closed", "contact_attempted", "contact_completed", "follow_up_arranged"},
    "deferred": {"approved", "assigned", "escalated", "closed"},
    "assigned": {"reassigned", "contact_attempted", "contact_completed", "follow_up_arranged", "escalated", "deferred", "closed"},
    "reassigned": {"contact_attempted", "contact_completed", "follow_up_arranged", "escalated", "deferred", "closed"},
    "contact_attempted": {"contact_completed", "contact_unsuccessful", "follow_up_arranged", "escalated", "closed"},
    "contact_unsuccessful": {"contact_attempted", "escalated", "closed"},
    "contact_completed": {"follow_up_arranged", "completed", "escalated", "closed"},
    "follow_up_arranged": {"completed", "escalated", "closed"},
    "escalated": {"assigned", "follow_up_arranged", "completed", "closed"},
    "completed": {"closed"},
    "rejected": {"closed"},
    "closed": set(),
}


class ConflictError(ValueError):
    pass


class CareAppDB:
    """Transactional SQLite store for HC-03 backend."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS encounters_index (
                    encounter_id TEXT PRIMARY KEY,
                    patient_id TEXT NOT NULL,
                    entity_patient_id TEXT NOT NULL,
                    admit_date TEXT NOT NULL,
                    discharge_date TEXT NOT NULL,
                    discharge_week_start TEXT NOT NULL,
                    age INTEGER NOT NULL,
                    sex TEXT NOT NULL,
                    payer_type TEXT NOT NULL,
                    admission_type TEXT NOT NULL,
                    department TEXT NOT NULL,
                    primary_dx_code_raw TEXT NOT NULL,
                    primary_dx_norm TEXT NOT NULL,
                    primary_dx_cat3 TEXT NOT NULL,
                    primary_dx_chapter TEXT NOT NULL,
                    discharge_disposition TEXT NOT NULL,
                    followup_scheduled_clean TEXT NOT NULL,
                    n_discharge_medications INTEGER NOT NULL,
                    prior_admissions_6m INTEGER NOT NULL,
                    prior_admissions_12m INTEGER NOT NULL,
                    duplicate_confidence TEXT NOT NULL,
                    raw_risk_score REAL NOT NULL,
                    calibrated_unharmonized_score REAL NOT NULL,
                    calibrated_risk_score REAL NOT NULL,
                    harmonization_delta REAL NOT NULL,
                    requires_escalation INTEGER NOT NULL,
                    primary_intervention TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    record_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_enc_week ON encounters_index(discharge_week_start);
                CREATE INDEX IF NOT EXISTS idx_enc_dept ON encounters_index(department);
                CREATE INDEX IF NOT EXISTS idx_enc_entity ON encounters_index(entity_patient_id);
                CREATE INDEX IF NOT EXISTS idx_enc_risk ON encounters_index(calibrated_risk_score DESC);

                CREATE TABLE IF NOT EXISTS shap_cache (
                    encounter_id TEXT PRIMARY KEY,
                    model_sha256 TEXT NOT NULL,
                    shap_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS worklists (
                    worklist_id TEXT PRIMARY KEY,
                    discharge_week_start TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    capacity INTEGER NOT NULL,
                    waitlist_size INTEGER NOT NULL,
                    config_version TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    status TEXT NOT NULL,
                    approved_by TEXT,
                    approved_at TEXT,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_wl_week ON worklists(discharge_week_start);

                CREATE TABLE IF NOT EXISTS interventions (
                    recommendation_id TEXT PRIMARY KEY,
                    encounter_id TEXT NOT NULL,
                    entity_patient_id TEXT NOT NULL,
                    discharge_week_start TEXT NOT NULL,
                    rule_id TEXT NOT NULL,
                    rule_version TEXT NOT NULL,
                    category TEXT NOT NULL,
                    is_primary INTEGER NOT NULL,
                    responsible_role TEXT NOT NULL,
                    assigned_staff TEXT,
                    status TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    triggering_facts_json TEXT NOT NULL,
                    missing_info_json TEXT NOT NULL,
                    evidence_source TEXT NOT NULL,
                    limitations TEXT NOT NULL,
                    deferred_reason TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    version INTEGER NOT NULL DEFAULT 1,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_int_enc ON interventions(encounter_id);
                CREATE INDEX IF NOT EXISTS idx_int_week ON interventions(discharge_week_start);

                CREATE TABLE IF NOT EXISTS care_cases (
                    case_id TEXT PRIMARY KEY,
                    encounter_id TEXT NOT NULL,
                    entity_patient_id TEXT NOT NULL,
                    discharge_week_start TEXT NOT NULL,
                    status TEXT NOT NULL,
                    assigned_staff TEXT,
                    recommendation_approved INTEGER,
                    override_reason TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    version INTEGER NOT NULL DEFAULT 1,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    previous_state TEXT,
                    updated_state TEXT,
                    reason TEXT,
                    config_version TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS config_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    config_version TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS onboarding_batches (
                    batch_id TEXT PRIMARY KEY,
                    source_pathway TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    submitted_by TEXT NOT NULL,
                    submitted_role TEXT NOT NULL,
                    total_rows INTEGER NOT NULL,
                    valid_rows INTEGER NOT NULL,
                    invalid_rows INTEGER NOT NULL,
                    duplicates_detected INTEGER NOT NULL DEFAULT 0,
                    model_version TEXT NOT NULL,
                    summary_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS patients (
                    entity_patient_id TEXT PRIMARY KEY,
                    patient_id TEXT NOT NULL,
                    sex TEXT NOT NULL,
                    latest_age INTEGER NOT NULL,
                    payer_type TEXT NOT NULL,
                    latest_encounter_id TEXT,
                    encounter_count INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pat_uhid ON patients(patient_id);

                CREATE TABLE IF NOT EXISTS uploaded_documents (
                    document_id TEXT PRIMARY KEY,
                    draft_id TEXT NOT NULL,
                    encounter_id TEXT,
                    entity_patient_id TEXT,
                    patient_id_hint TEXT,
                    document_type TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    byte_size INTEGER NOT NULL,
                    page_count INTEGER NOT NULL,
                    has_text_layer INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    uploaded_by TEXT NOT NULL,
                    uploaded_role TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    confirmed_by TEXT,
                    confirmed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_docs_draft ON uploaded_documents(draft_id);
                CREATE INDEX IF NOT EXISTS idx_docs_enc ON uploaded_documents(encounter_id);

                CREATE TABLE IF NOT EXISTS document_extractions (
                    draft_id TEXT PRIMARY KEY,
                    encounter_id TEXT,
                    entity_patient_id TEXT,
                    status TEXT NOT NULL,
                    extracted_fields_json TEXT NOT NULL,
                    field_provenance_json TEXT NOT NULL,
                    conflicts_json TEXT NOT NULL,
                    missing_mandatory_json TEXT NOT NULL,
                    missing_optional_json TEXT NOT NULL,
                    validation_json TEXT NOT NULL,
                    confirmed_record_json TEXT,
                    confirmation_note TEXT,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    confirmed_by TEXT,
                    confirmed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS onboarded_raw_encounters (
                    encounter_id TEXT PRIMARY KEY,
                    batch_id TEXT NOT NULL,
                    source_pathway TEXT NOT NULL,
                    prediction_timestamp TEXT NOT NULL,
                    raw_row_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS post_discharge_outcomes (
                    outcome_id TEXT PRIMARY KEY,
                    encounter_id TEXT NOT NULL UNIQUE,
                    entity_patient_id TEXT NOT NULL,
                    discharge_week_start TEXT NOT NULL,
                    arrival_status TEXT NOT NULL DEFAULT 'expected_followup',
                    reporting_status TEXT NOT NULL DEFAULT 'silent_nonreporting',
                    symptom_trajectory TEXT NOT NULL DEFAULT 'stable',
                    surgical_complication_flag INTEGER NOT NULL DEFAULT 0,
                    observed_readmitted_30d INTEGER,
                    clinical_notes TEXT NOT NULL DEFAULT '',
                    recorded_by TEXT NOT NULL,
                    recorded_role TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    used_in_shadow_training INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_pdo_week ON post_discharge_outcomes(discharge_week_start);

                CREATE TABLE IF NOT EXISTS shadow_training_runs (
                    run_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    triggered_by TEXT NOT NULL,
                    n_base_rows INTEGER NOT NULL,
                    n_plus_one_rows INTEGER NOT NULL,
                    n_plus_one_readmitted INTEGER NOT NULL,
                    shadow_auc_roc REAL,
                    shadow_brier REAL,
                    model_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    notes TEXT NOT NULL
                );
            """)
            # Safe idempotent migration for existing databases
            existing_cols = {
                str(r[1]) for r in conn.execute("PRAGMA table_info(encounters_index)").fetchall()
            }
            if "source_pathway" not in existing_cols:
                conn.execute("ALTER TABLE encounters_index ADD COLUMN source_pathway TEXT NOT NULL DEFAULT 'official_test_dataset'")
            if "prediction_timestamp" not in existing_cols:
                conn.execute("ALTER TABLE encounters_index ADD COLUMN prediction_timestamp TEXT")
            if "onboarding_batch_id" not in existing_cols:
                conn.execute("ALTER TABLE encounters_index ADD COLUMN onboarding_batch_id TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_enc_pathway ON encounters_index(source_pathway)")

            from h3_readmission.wearables.storage_ext import init_wearable_schema

            init_wearable_schema(conn)
            conn.execute("INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))

    def get_meta(self, key: str) -> str | None:
        with self._connect() as conn:
            r = conn.execute("SELECT value FROM schema_meta WHERE key = ?", (key,)).fetchone()
            return str(r["value"]) if r else None

    def set_meta(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO schema_meta(key, value) VALUES (?, ?)", (key, value))

    def append_audit(
        self,
        actor: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        previous_state: str | None,
        updated_state: str | None,
        reason: str | None,
        config_version: str,
        model_version: str,
        conn: sqlite3.Connection | None = None,
    ) -> str:
        ts = datetime.now(timezone.utc).isoformat()
        own_conn = conn is None
        c = conn or self._connect()
        try:
            row = c.execute("SELECT entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
            prev_hash = row["entry_hash"] if row else "GENESIS"
            payload = f"{ts}|{actor}|{actor_role}|{action}|{target_type}|{target_id}|{previous_state}|{updated_state}|{reason}|{config_version}|{model_version}|{prev_hash}"
            entry_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            c.execute(
                """
                INSERT INTO audit_log(timestamp_utc, actor, actor_role, action, target_type, target_id, previous_state, updated_state, reason, config_version, model_version, is_simulated, prev_hash, entry_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (ts, actor, actor_role, action, target_type, target_id, previous_state, updated_state, reason, config_version, model_version, prev_hash, entry_hash),
            )
            if own_conn:
                c.commit()
            return entry_hash
        finally:
            if own_conn:
                c.close()

    def verify_audit_chain(self) -> tuple[bool, int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_log ORDER BY seq ASC").fetchall()
        expected_prev = "GENESIS"
        for r in rows:
            if r["prev_hash"] != expected_prev:
                return False, len(rows)
            payload = f"{r['timestamp_utc']}|{r['actor']}|{r['actor_role']}|{r['action']}|{r['target_type']}|{r['target_id']}|{r['previous_state']}|{r['updated_state']}|{r['reason']}|{r['config_version']}|{r['model_version']}|{r['prev_hash']}"
            if hashlib.sha256(payload.encode("utf-8")).hexdigest() != r["entry_hash"]:
                return False, len(rows)
            expected_prev = r["entry_hash"]
        return True, len(rows)

    def reset_demo_state(self, actor: str, actor_role: str, config_version: str, model_version: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM worklists")
            conn.execute("DELETE FROM care_cases")
            conn.execute("UPDATE interventions SET status = CASE WHEN deferred_reason IS NOT NULL THEN 'deferred' ELSE 'pending_review' END, assigned_staff = NULL, notes = '', version = version + 1, updated_at = ?", (datetime.now(timezone.utc).isoformat(),))
            self.append_audit(
                actor, actor_role, "DEMO_RESET", "system", "demo_state",
                "active", "reset", "Authorized demo reset", config_version, model_version, conn=conn,
            )
            conn.commit()
