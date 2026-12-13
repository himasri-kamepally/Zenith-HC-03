"""Persistent Care Coordination Workflow & tamper-evident append-only audit log (SQLite)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WORKFLOW_STATES = (
    "pending_review",
    "approved",
    "assigned",
    "contact_attempted",
    "contact_unsuccessful",
    "contact_completed",
    "follow_up_arranged",
    "escalated",
    "intervention_completed",
    "closed_with_reason",
)

VALID_TRANSITIONS: dict[str, set[str]] = {
    "pending_review": {"approved", "escalated", "closed_with_reason"},
    "approved": {"assigned", "escalated", "closed_with_reason"},
    "assigned": {"contact_attempted", "escalated", "closed_with_reason"},
    "contact_attempted": {"contact_completed", "contact_unsuccessful", "escalated", "closed_with_reason"},
    "contact_unsuccessful": {"contact_attempted", "escalated", "closed_with_reason"},
    "contact_completed": {"follow_up_arranged", "intervention_completed", "escalated", "closed_with_reason"},
    "follow_up_arranged": {"intervention_completed", "escalated", "closed_with_reason"},
    "escalated": {"assigned", "follow_up_arranged", "intervention_completed", "closed_with_reason"},
    "intervention_completed": {"closed_with_reason"},
    "closed_with_reason": set(),
}


class InvalidTransitionError(ValueError):
    pass


class CareWorkflowStore:
    """SQLite-backed care coordination state machine with SHA-256 hash-chained audit history."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS care_cases (
                    case_id TEXT PRIMARY KEY,
                    encounter_id TEXT NOT NULL,
                    entity_patient_id TEXT NOT NULL,
                    discharge_week_start TEXT NOT NULL,
                    status TEXT NOT NULL,
                    assigned_staff TEXT,
                    recommendation_approved INTEGER,
                    override_reason TEXT,
                    notes TEXT,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    case_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    from_status TEXT,
                    to_status TEXT,
                    details_json TEXT NOT NULL,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    prev_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                )
            """)

    def _append_audit(
        self,
        conn: sqlite3.Connection,
        case_id: str,
        actor: str,
        action: str,
        from_status: str | None,
        to_status: str | None,
        details: dict[str, Any],
    ) -> str:
        ts = datetime.now(timezone.utc).isoformat()
        row = conn.execute("SELECT entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = row["entry_hash"] if row else "GENESIS"
        details_json = json.dumps(details, sort_keys=True)
        payload = f"{ts}|{case_id}|{actor}|{action}|{from_status}|{to_status}|{details_json}|{prev_hash}"
        entry_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        conn.execute(
            """
            INSERT INTO audit_log (timestamp_utc, case_id, actor, action, from_status, to_status, details_json, is_simulated, prev_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (ts, case_id, actor, action, from_status, to_status, details_json, prev_hash, entry_hash),
        )
        return entry_hash

    def register_case(
        self,
        encounter_id: str,
        entity_patient_id: str,
        discharge_week_start: str,
        assigned_staff: str | None = None,
        actor: str = "system_cds",
    ) -> dict[str, Any]:
        case_id = f"{discharge_week_start}:{entity_patient_id}"
        ts = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM care_cases WHERE case_id = ?", (case_id,)).fetchone()
            if existing:
                return dict(existing)
            conn.execute(
                """
                INSERT INTO care_cases (case_id, encounter_id, entity_patient_id, discharge_week_start, status, assigned_staff, recommendation_approved, override_reason, notes, is_simulated, updated_at)
                VALUES (?, ?, ?, ?, 'pending_review', ?, NULL, NULL, '', 1, ?)
                """,
                (case_id, encounter_id, entity_patient_id, discharge_week_start, assigned_staff, ts),
            )
            self._append_audit(
                conn, case_id, actor, "CASE_REGISTERED", None, "pending_review",
                {"encounter_id": encounter_id, "assigned_staff": assigned_staff},
            )
            return dict(conn.execute("SELECT * FROM care_cases WHERE case_id = ?", (case_id,)).fetchone())

    def transition(
        self,
        case_id: str,
        to_status: str,
        actor: str,
        note: str = "",
        assigned_staff: str | None = None,
        override_reason: str | None = None,
        recommendation_approved: bool | None = None,
    ) -> dict[str, Any]:
        if to_status not in WORKFLOW_STATES:
            raise InvalidTransitionError(f"Unknown workflow state: {to_status}")
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM care_cases WHERE case_id = ?", (case_id,)).fetchone()
            if not row:
                raise KeyError(f"Case not found: {case_id}")
            from_status = row["status"]
            if to_status not in VALID_TRANSITIONS[from_status]:
                raise InvalidTransitionError(f"Invalid transition: {from_status} -> {to_status}")
            if to_status == "closed_with_reason" and not (override_reason or note):
                raise InvalidTransitionError("Closing a case requires a documented reason.")

            new_staff = assigned_staff if assigned_staff is not None else row["assigned_staff"]
            new_app = (
                int(recommendation_approved)
                if recommendation_approved is not None
                else row["recommendation_approved"]
            )
            new_ovr = override_reason if override_reason is not None else row["override_reason"]
            new_notes = (row["notes"] + "\n" + note).strip() if note else row["notes"]
            ts = datetime.now(timezone.utc).isoformat()

            conn.execute(
                """
                UPDATE care_cases
                SET status = ?, assigned_staff = ?, recommendation_approved = ?, override_reason = ?, notes = ?, updated_at = ?
                WHERE case_id = ?
                """,
                (to_status, new_staff, new_app, new_ovr, new_notes, ts, case_id),
            )
            self._append_audit(
                conn, case_id, actor, "STATE_TRANSITION", from_status, to_status,
                {"note": note, "assigned_staff": new_staff, "override_reason": override_reason, "approved": recommendation_approved},
            )
            return dict(conn.execute("SELECT * FROM care_cases WHERE case_id = ?", (case_id,)).fetchone())

    def reassign_staff(self, case_id: str, new_staff: str, actor: str, reason: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM care_cases WHERE case_id = ?", (case_id,)).fetchone()
            if not row:
                raise KeyError(f"Case not found: {case_id}")
            old_staff = row["assigned_staff"]
            ts = datetime.now(timezone.utc).isoformat()
            conn.execute("UPDATE care_cases SET assigned_staff = ?, updated_at = ? WHERE case_id = ?", (new_staff, ts, case_id))
            self._append_audit(
                conn, case_id, actor, "STAFF_REASSIGNED", row["status"], row["status"],
                {"from_staff": old_staff, "to_staff": new_staff, "reason": reason},
            )
            return dict(conn.execute("SELECT * FROM care_cases WHERE case_id = ?", (case_id,)).fetchone())

    def get_audit_history(self, case_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if case_id:
                rows = conn.execute("SELECT * FROM audit_log WHERE case_id = ? ORDER BY seq ASC", (case_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM audit_log ORDER BY seq ASC").fetchall()
            return [dict(r) for r in rows]

    def verify_audit_chain(self) -> bool:
        """Verify SHA-256 hash chain integrity of the append-only audit log."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_log ORDER BY seq ASC").fetchall()
        expected_prev = "GENESIS"
        for r in rows:
            if r["prev_hash"] != expected_prev:
                return False
            payload = f"{r['timestamp_utc']}|{r['case_id']}|{r['actor']}|{r['action']}|{r['from_status']}|{r['to_status']}|{r['details_json']}|{r['prev_hash']}"
            if hashlib.sha256(payload.encode("utf-8")).hexdigest() != r["entry_hash"]:
                return False
            expected_prev = r["entry_hash"]
        return True
