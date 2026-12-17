"""Wearable & longitudinal recovery SQLite schema extension for HC-03 CareAppDB."""

from __future__ import annotations

import sqlite3


def init_wearable_schema(conn: sqlite3.Connection) -> None:
    """Create separate longitudinal recovery, device, and agentic care-coordination tables.

    All tables are strictly isolated from official training/test CSVs and from the
    frozen CatBoost discharge model artifacts.
    """
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS monitoring_enrollments (
            enrollment_id TEXT PRIMARY KEY,
            encounter_id TEXT NOT NULL,
            patient_id TEXT NOT NULL,
            entity_patient_id TEXT NOT NULL,
            discharge_week_start TEXT NOT NULL,
            enrollment_code_hash TEXT NOT NULL,
            code_expires_at TEXT NOT NULL,
            code_redeemed_at TEXT,
            patient_token_jti TEXT,
            consent_granted INTEGER NOT NULL DEFAULT 0,
            consent_version TEXT NOT NULL DEFAULT '1.0.0',
            data_sharing_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'pending_code',
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_enr_enc ON monitoring_enrollments(encounter_id);
        CREATE INDEX IF NOT EXISTS idx_enr_entity ON monitoring_enrollments(entity_patient_id);
        CREATE INDEX IF NOT EXISTS idx_enr_code ON monitoring_enrollments(enrollment_code_hash);

        CREATE TABLE IF NOT EXISTS registered_devices (
            device_id TEXT PRIMARY KEY,
            enrollment_id TEXT NOT NULL,
            adapter_type TEXT NOT NULL,
            device_name TEXT NOT NULL,
            device_identifier TEXT NOT NULL,
            firmware_version TEXT,
            capabilities_json TEXT NOT NULL DEFAULT '[]',
            provenance TEXT NOT NULL DEFAULT 'hardware_test',
            status TEXT NOT NULL DEFAULT 'active',
            connection_state TEXT NOT NULL DEFAULT 'disconnected',
            last_battery_pct INTEGER,
            last_sync_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dev_enr ON registered_devices(enrollment_id);

        CREATE TABLE IF NOT EXISTS telemetry_measurements (
            measurement_id TEXT PRIMARY KEY,
            enrollment_id TEXT NOT NULL,
            device_id TEXT NOT NULL,
            entity_patient_id TEXT NOT NULL,
            source_adapter TEXT NOT NULL,
            measurement_type TEXT NOT NULL,
            value_num REAL,
            value_text TEXT,
            unit TEXT NOT NULL,
            measured_at TEXT NOT NULL,
            synced_at TEXT NOT NULL,
            quality_status TEXT NOT NULL DEFAULT 'unknown',
            source_record_id TEXT NOT NULL,
            provenance TEXT NOT NULL DEFAULT 'synthetic',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            UNIQUE(enrollment_id, source_adapter, measurement_type, measured_at, source_record_id)
        );
        CREATE INDEX IF NOT EXISTS idx_tel_enr_time ON telemetry_measurements(enrollment_id, measured_at DESC);
        CREATE INDEX IF NOT EXISTS idx_tel_ent_type ON telemetry_measurements(entity_patient_id, measurement_type, measured_at DESC);

        CREATE TABLE IF NOT EXISTS sync_history (
            sync_id TEXT PRIMARY KEY,
            enrollment_id TEXT NOT NULL,
            device_id TEXT NOT NULL,
            source_adapter TEXT NOT NULL,
            provenance TEXT NOT NULL,
            started_at TEXT NOT NULL,
            completed_at TEXT NOT NULL,
            status TEXT NOT NULL,
            records_received INTEGER NOT NULL DEFAULT 0,
            records_inserted INTEGER NOT NULL DEFAULT 0,
            records_deduplicated INTEGER NOT NULL DEFAULT 0,
            error_message TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_sync_enr ON sync_history(enrollment_id, completed_at DESC);

        CREATE TABLE IF NOT EXISTS patient_checkins (
            checkin_id TEXT PRIMARY KEY,
            enrollment_id TEXT NOT NULL,
            entity_patient_id TEXT NOT NULL,
            submitted_at TEXT NOT NULL,
            feeling_score INTEGER NOT NULL,
            symptoms_json TEXT NOT NULL DEFAULT '[]',
            medication_taken INTEGER NOT NULL DEFAULT 1,
            callback_requested INTEGER NOT NULL DEFAULT 0,
            callback_reason TEXT,
            notes TEXT NOT NULL DEFAULT '',
            provenance TEXT NOT NULL DEFAULT 'patient_reported'
        );
        CREATE INDEX IF NOT EXISTS idx_chk_enr ON patient_checkins(enrollment_id, submitted_at DESC);

        CREATE TABLE IF NOT EXISTS patient_checkin_details (
            checkin_id TEXT PRIMARY KEY,
            details_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS patient_care_plans (
            enrollment_id TEXT PRIMARY KEY,
            plan_json TEXT NOT NULL,
            published_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS patient_care_responses (
            enrollment_id TEXT NOT NULL,
            item_id TEXT NOT NULL,
            response_date TEXT NOT NULL,
            response TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            PRIMARY KEY (enrollment_id, item_id, response_date)
        );
        CREATE TABLE IF NOT EXISTS patient_contact_requests (
            enrollment_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            message TEXT NOT NULL,
            received_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'received',
            PRIMARY KEY (enrollment_id, request_id)
        );
        CREATE TABLE IF NOT EXISTS monitoring_events (
            event_id TEXT PRIMARY KEY,
            enrollment_id TEXT NOT NULL,
            entity_patient_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            processed_by_agent INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_evt_enr ON monitoring_events(enrollment_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS recovery_summaries (
            summary_id TEXT PRIMARY KEY,
            enrollment_id TEXT NOT NULL,
            entity_patient_id TEXT NOT NULL,
            window_type TEXT NOT NULL,
            audience TEXT NOT NULL,
            period_start TEXT NOT NULL,
            period_end TEXT NOT NULL,
            provenance TEXT NOT NULL,
            policy_version TEXT NOT NULL,
            summary_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_sum_enr ON recovery_summaries(enrollment_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS agent_tasks (
            task_id TEXT PRIMARY KEY,
            enrollment_id TEXT NOT NULL,
            entity_patient_id TEXT NOT NULL,
            trigger_event_id TEXT NOT NULL,
            planner_mode TEXT NOT NULL DEFAULT 'deterministic',
            status TEXT NOT NULL,
            attempt_count INTEGER NOT NULL DEFAULT 0,
            plan_json TEXT NOT NULL DEFAULT '{}',
            tool_history_json TEXT NOT NULL DEFAULT '[]',
            error_message TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(enrollment_id, trigger_event_id)
        );
        CREATE INDEX IF NOT EXISTS idx_ag_enr ON agent_tasks(enrollment_id, updated_at DESC);

        CREATE TABLE IF NOT EXISTS proposed_care_changes (
            proposal_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            enrollment_id TEXT NOT NULL,
            entity_patient_id TEXT NOT NULL,
            discharge_week_start TEXT NOT NULL,
            proposal_type TEXT NOT NULL,
            recommended_action TEXT NOT NULL,
            recommended_role TEXT NOT NULL,
            assigned_staff TEXT,
            priority_indicator REAL NOT NULL,
            priority_label TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            missing_info_json TEXT NOT NULL,
            capacity_impact_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending_review',
            reviewed_by TEXT,
            reviewed_at TEXT,
            review_note TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_prop_enr ON proposed_care_changes(enrollment_id, status);
        CREATE INDEX IF NOT EXISTS idx_prop_week ON proposed_care_changes(discharge_week_start, status);

        CREATE TABLE IF NOT EXISTS review_decisions (
            decision_id TEXT PRIMARY KEY,
            proposal_id TEXT NOT NULL,
            task_id TEXT NOT NULL,
            actor TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            decision TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dec_prop ON review_decisions(proposal_id, created_at DESC);
        """
    )
