"""Wearable telemetry, enrollment, recovery intelligence, and agentic service facade."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from h3_readmission.api.storage import ConflictError
from h3_readmission.wearables.agent_orchestrator import PRIORITY_INDICATOR_LABEL, AgentOrchestrator
from h3_readmission.wearables.auth_patient import (
    create_patient_token,
    generate_enrollment_code,
    hash_enrollment_code,
)
from h3_readmission.wearables.recovery_engine import (
    POLICY_DISCLAIMER,
    SYNTHETIC_SCENARIOS,
    analyze_longitudinal_recovery,
    build_synthetic_scenario_measurements,
    generate_grounded_report,
    normalize_measurement,
)


class WearableCareService:
    """Coordinates wearable enrollments, telemetry ingestion, recovery analytics, and agentic proposals."""

    def __init__(self, app_service: Any) -> None:
        self.app = app_service
        self.orchestrator = AgentOrchestrator(app_service=app_service, wearable_service=self)

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    # ---------------------------- Enrollment & Device Lifecycle ----------------------------
    def generate_enrollment_code_for_encounter(
        self,
        encounter_id: str,
        actor: str,
        actor_role: str,
        ttl_minutes: int = 60,
    ) -> dict[str, Any]:
        with self.app.db._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            enc = conn.execute(
                "SELECT encounter_id, patient_id, entity_patient_id, discharge_week_start FROM encounters_index WHERE encounter_id = ?",
                (encounter_id,),
            ).fetchone()
            if not enc:
                raise KeyError(f"Encounter '{encounter_id}' not found.")

            code = generate_enrollment_code()
            code_hash = hash_enrollment_code(code)
            enr_id = f"enr-{uuid.uuid4().hex[:10]}"
            now = datetime.now(timezone.utc)
            expires = (now + timedelta(minutes=ttl_minutes)).isoformat()

            current = conn.execute(
                """SELECT enrollment_id, status FROM monitoring_enrollments WHERE encounter_id = ?
                   AND status IN ('active', 'paused', 'pending_code') ORDER BY created_at DESC LIMIT 1""",
                (encounter_id,),
            ).fetchone()
            if current:
                enr_id = current["enrollment_id"]
                conn.execute(
                    """UPDATE monitoring_enrollments SET enrollment_code_hash = ?, code_expires_at = ?,
                       code_redeemed_at = NULL, updated_at = ? WHERE enrollment_id = ?""",
                    (code_hash, expires, now.isoformat(), enr_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO monitoring_enrollments(
                        enrollment_id, encounter_id, patient_id, entity_patient_id, discharge_week_start,
                        enrollment_code_hash, code_expires_at, consent_granted, data_sharing_json,
                        status, created_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, '{}', 'pending_code', ?, ?, ?)
                    """,
                    (
                        enr_id,
                        enc["encounter_id"],
                        enc["patient_id"],
                        enc["entity_patient_id"],
                        enc["discharge_week_start"],
                        code_hash,
                        expires,
                        actor,
                        now.isoformat(),
                        now.isoformat(),
                    ),
                )
            self.app.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="WEARABLE_ENROLLMENT_CODE_GENERATED",
                target_type="monitoring_enrollment",
                target_id=enr_id,
                previous_state=current["status"] if current else None,
                updated_state=current["status"] if current else "pending_code",
                reason=f"Generated time-limited enrollment code for {encounter_id}",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()

        qr_payload = json.dumps(
            {
                "type": "hc03_patient_enroll",
                "code": code,
                "expires_at": expires,
            }
        )
        return {
            "enrollment_id": enr_id,
            "encounter_id": enc["encounter_id"],
            "entity_patient_id": enc["entity_patient_id"],
            "discharge_week_start": enc["discharge_week_start"],
            "enrollment_code": code,
            "expires_at": expires,
            "qr_payload": qr_payload,
        }

    def redeem_enrollment_code(
        self,
        enrollment_code: str,
        consent_accepted: bool,
        sharing_preferences: dict[str, bool],
    ) -> dict[str, Any]:
        if not consent_accepted:
            raise ValueError("Patient consent must be explicitly accepted before enrolling.")

        code_hash = hash_enrollment_code(enrollment_code)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        with self.app.db._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM monitoring_enrollments WHERE enrollment_code_hash = ?",
                (code_hash,),
            ).fetchone()
            if not row:
                raise ValueError("Invalid enrollment code.")
            enr = dict(row)
            if enr["status"] in ("revoked", "terminated"):
                raise ConflictError("Enrollment has been revoked or terminated.")
            if enr.get("code_redeemed_at"):
                raise ConflictError("Enrollment code has already been used.")
            exp = datetime.fromisoformat(str(enr["code_expires_at"]).replace("Z", "+00:00"))
            if now > exp:
                raise ValueError("Enrollment code has expired. Ask your care coordinator for a fresh code.")

            jti = uuid.uuid4().hex
            conn.execute(
                """
                UPDATE monitoring_enrollments
                SET code_redeemed_at = ?, patient_token_jti = ?, consent_granted = 1,
                    data_sharing_json = ?, status = 'active', updated_at = ?
                WHERE enrollment_id = ?
                """,
                (now_iso, jti, json.dumps(sharing_preferences), now_iso, enr["enrollment_id"]),
            )
            self.app.db.append_audit(
                actor=f"patient:{enr['enrollment_id']}",
                actor_role="patient",
                action="PATIENT_ENROLLED_WITH_CONSENT",
                target_type="monitoring_enrollment",
                target_id=enr["enrollment_id"],
                previous_state="pending_code",
                updated_state="active",
                reason="Patient redeemed enrollment code and granted consent",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()

        token = create_patient_token(
            enrollment_id=enr["enrollment_id"],
            entity_patient_id=enr["entity_patient_id"],
            encounter_id=enr["encounter_id"],
            jti=jti,
        )
        return {
            "patient_token": token,
            "enrollment_id": enr["enrollment_id"],
            "entity_patient_id": enr["entity_patient_id"],
            "discharge_week_start": enr["discharge_week_start"],
            "status": "active",
            "sharing_preferences": sharing_preferences,
            "non_emergency_notice": "This app supports post-discharge follow-up only and is NOT an emergency response service.",
        }

    def get_enrollment(self, enrollment_id: str) -> dict[str, Any]:
        with self.app.db._connect() as conn:
            row = conn.execute(
                "SELECT * FROM monitoring_enrollments WHERE enrollment_id = ?",
                (enrollment_id,),
            ).fetchone()
        if not row:
            raise KeyError(f"Enrollment '{enrollment_id}' not found.")
        d = dict(row)
        d["sharing_preferences"] = json.loads(d.pop("data_sharing_json") or "{}")
        d.pop("enrollment_code_hash", None)
        return d

    def update_consent_or_status(
        self,
        enrollment_id: str,
        consent_granted: bool,
        sharing_preferences: dict[str, bool],
        monitoring_status: str | None,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        new_status = monitoring_status or enr["status"]
        if not consent_granted and new_status == "active":
            new_status = "paused"
        now = self._now()
        merged_prefs = {**enr.get("sharing_preferences", {}), **sharing_preferences}
        with self.app.db._connect() as conn:
            conn.execute(
                """
                UPDATE monitoring_enrollments
                SET consent_granted = ?, data_sharing_json = ?, status = ?, updated_at = ?
                WHERE enrollment_id = ?
                """,
                (1 if consent_granted else 0, json.dumps(merged_prefs), new_status, now, enrollment_id),
            )
            self.app.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="MONITORING_CONSENT_UPDATED",
                target_type="monitoring_enrollment",
                target_id=enrollment_id,
                previous_state=enr["status"],
                updated_state=new_status,
                reason=f"consent_granted={consent_granted}",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()
        return self.get_enrollment(enrollment_id)

    def list_enrollments(
        self,
        *,
        encounter_id: str | None = None,
        entity_patient_id: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["1=1"]
        params: list[Any] = []
        if encounter_id:
            clauses.append("encounter_id = ?")
            params.append(encounter_id)
        if entity_patient_id:
            clauses.append("entity_patient_id = ?")
            params.append(entity_patient_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        now = datetime.now(timezone.utc)
        with self.app.db._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM monitoring_enrollments WHERE {' AND '.join(clauses)} ORDER BY created_at DESC",
                params,
            ).fetchall()
        items: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["sharing_preferences"] = json.loads(d.pop("data_sharing_json") or "{}")
            d.pop("enrollment_code_hash", None)
            d.pop("patient_token_jti", None)
            exp_dt = datetime.fromisoformat(str(d["code_expires_at"]).replace("Z", "+00:00"))
            d["is_code_expired"] = bool(d["status"] == "pending_code" and not d.get("code_redeemed_at") and now > exp_dt)
            items.append(d)
        return items

    def revoke_enrollment(
        self,
        enrollment_id: str,
        *,
        reason: str,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        now = self._now()
        with self.app.db._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                UPDATE monitoring_enrollments
                SET status = 'revoked', patient_token_jti = NULL, code_expires_at = ?, updated_at = ?
                WHERE enrollment_id = ?
                """,
                (now, now, enrollment_id),
            )
            conn.execute(
                """
                UPDATE registered_devices
                SET status = 'revoked', connection_state = 'disconnected', updated_at = ?
                WHERE enrollment_id = ? AND status != 'revoked'
                """,
                (now, enrollment_id),
            )
            self.app.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="WEARABLE_ENROLLMENT_REVOKED",
                target_type="monitoring_enrollment",
                target_id=enrollment_id,
                previous_state=enr["status"],
                updated_state="revoked",
                reason=reason,
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()
        updated = self.get_enrollment(enrollment_id)
        updated.pop("patient_token_jti", None)
        return updated

    def regenerate_enrollment_code(
        self,
        enrollment_id: str,
        *,
        actor: str,
        actor_role: str,
        ttl_minutes: int = 60,
    ) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        if enr["status"] in ("revoked", "terminated"):
            raise ConflictError(f"Cannot regenerate enrollment code for {enr['status']} enrollment '{enrollment_id}'.")
        return self.generate_enrollment_code_for_encounter(
            encounter_id=enr["encounter_id"],
            actor=actor,
            actor_role=actor_role,
            ttl_minutes=ttl_minutes,
        )

    def register_device(
        self,
        enrollment_id: str,
        adapter_type: str,
        device_name: str,
        device_identifier: str,
        firmware_version: str | None,
        capabilities: list[str],
        provenance: str,
        battery_pct: int | None,
        connection_state: str,
        actor: str,
    ) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        if enr["status"] in ("revoked", "terminated"):
            raise ConflictError("Cannot register device for a revoked or terminated enrollment.")

        now = self._now()
        dev_id = f"dev-{uuid.uuid4().hex[:10]}"
        with self.app.db._connect() as conn:
            # Mark any prior active device with same identifier or replacement workflow gracefully
            existing = conn.execute(
                "SELECT device_id FROM registered_devices WHERE enrollment_id = ? AND device_identifier = ? AND status = 'active'",
                (enrollment_id, device_identifier),
            ).fetchone()
            if existing:
                dev_id = str(existing["device_id"])
                conn.execute(
                    """
                    UPDATE registered_devices
                    SET adapter_type = ?, device_name = ?, firmware_version = ?, capabilities_json = ?,
                        provenance = ?, connection_state = ?, last_battery_pct = COALESCE(?, last_battery_pct), updated_at = ?
                    WHERE device_id = ?
                    """,
                    (
                        adapter_type,
                        device_name,
                        firmware_version,
                        json.dumps(capabilities),
                        provenance,
                        connection_state,
                        battery_pct,
                        now,
                        dev_id,
                    ),
                )
            else:
                # Replace prior active devices for clean single-active-watch posture unless different adapter
                conn.execute(
                    "UPDATE registered_devices SET status = 'replaced', updated_at = ? WHERE enrollment_id = ? AND adapter_type = ? AND status = 'active'",
                    (now, enrollment_id, adapter_type),
                )
                conn.execute(
                    """
                    INSERT INTO registered_devices(
                        device_id, enrollment_id, adapter_type, device_name, device_identifier,
                        firmware_version, capabilities_json, provenance, status, connection_state,
                        last_battery_pct, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
                    """,
                    (
                        dev_id,
                        enrollment_id,
                        adapter_type,
                        device_name,
                        device_identifier,
                        firmware_version,
                        json.dumps(capabilities),
                        provenance,
                        connection_state,
                        battery_pct,
                        now,
                        now,
                    ),
                )
            self.app.db.append_audit(
                actor=actor,
                actor_role="patient",
                action="WEARABLE_DEVICE_REGISTERED",
                target_type="registered_device",
                target_id=dev_id,
                previous_state=None,
                updated_state=f"{adapter_type}:{provenance}",
                reason=f"Registered {device_name}",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()
        return self.get_device(dev_id)

    def get_device(self, device_id: str) -> dict[str, Any]:
        with self.app.db._connect() as conn:
            row = conn.execute("SELECT * FROM registered_devices WHERE device_id = ?", (device_id,)).fetchone()
        if not row:
            raise KeyError(f"Device '{device_id}' not found.")
        d = dict(row)
        d["capabilities"] = json.loads(d.pop("capabilities_json") or "[]")
        return d

    def list_devices(self, enrollment_id: str) -> list[dict[str, Any]]:
        with self.app.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM registered_devices WHERE enrollment_id = ? ORDER BY created_at DESC",
                (enrollment_id,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["capabilities"] = json.loads(d.pop("capabilities_json") or "[]")
            out.append(d)
        return out

    def revoke_device(self, enrollment_id: str, device_id: str, actor: str, actor_role: str) -> dict[str, Any]:
        dev = self.get_device(device_id)
        if dev["enrollment_id"] != enrollment_id:
            raise HTTPException_forbidden()
        now = self._now()
        with self.app.db._connect() as conn:
            conn.execute(
                "UPDATE registered_devices SET status = 'revoked', connection_state = 'disconnected', updated_at = ? WHERE device_id = ?",
                (now, device_id),
            )
            self.app.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="WEARABLE_DEVICE_REVOKED",
                target_type="registered_device",
                target_id=device_id,
                previous_state=dev["status"],
                updated_state="revoked",
                reason="Device revoked by patient or clinician",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()
        return self.get_device(device_id)

    def update_device_status(
        self,
        enrollment_id: str,
        device_id: str,
        connection_state: str | None,
        battery_pct: int | None,
        actor: str,
    ) -> dict[str, Any]:
        dev = self.get_device(device_id)
        if dev["enrollment_id"] != enrollment_id:
            raise PermissionError("Device does not belong to this enrollment.")
        now = self._now()
        new_conn = connection_state or dev["connection_state"]
        with self.app.db._connect() as conn:
            conn.execute(
                """
                UPDATE registered_devices
                SET connection_state = ?, last_battery_pct = COALESCE(?, last_battery_pct), updated_at = ?
                WHERE device_id = ?
                """,
                (new_conn, battery_pct, now, device_id),
            )
            if connection_state and connection_state != dev["connection_state"]:
                evt_id = f"evt-{uuid.uuid4().hex[:10]}"
                conn.execute(
                    """
                    INSERT INTO monitoring_events(event_id, enrollment_id, entity_patient_id, event_type, severity, payload_json, processed_by_agent, created_at)
                    VALUES (?, ?, ?, 'connection_state_change', 'info', ?, 1, ?)
                    """,
                    (
                        evt_id,
                        enrollment_id,
                        self.get_enrollment(enrollment_id)["entity_patient_id"],
                        json.dumps({"device_id": device_id, "from": dev["connection_state"], "to": new_conn}),
                        now,
                    ),
                )
            conn.commit()
        return self.get_device(device_id)

    # ---------------------------- Telemetry Ingestion & Deduplication ----------------------------
    def ingest_telemetry_batch(
        self,
        enrollment_id: str,
        device_id: str,
        source_adapter: str,
        provenance: str,
        measurements: list[dict[str, Any]],
        battery_pct: int | None,
        connection_state: str,
        actor: str,
        trigger_agent: bool = False,
    ) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        if enr["status"] != "active" or not enr["consent_granted"]:
            raise ConflictError(f"Monitoring enrollment '{enrollment_id}' is not active or lacks consent.")

        dev = self.get_device(device_id)
        if dev["enrollment_id"] != enrollment_id or dev["status"] == "revoked":
            raise ConflictError("Device is not authorized or has been revoked.")

        # Enforce provenance isolation between hardware_test and synthetic devices
        if dev["provenance"] != provenance:
            raise ValueError(
                f"Provenance mismatch: device '{dev['device_name']}' is '{dev['provenance']}' but batch is '{provenance}'."
            )

        sharing = enr.get("sharing_preferences", {})
        now = self._now()
        sync_id = f"sync-{uuid.uuid4().hex[:10]}"
        inserted = 0
        deduplicated = 0
        skipped_by_sharing = 0

        with self.app.db._connect() as conn:
            for m in measurements:
                mtype = str(m["measurement_type"])
                # Respect granular patient sharing preferences
                if mtype in ("heart_rate", "resting_heart_rate") and sharing.get("heart_rate") is False:
                    skipped_by_sharing += 1
                    continue
                if mtype == "spo2" and sharing.get("spo2") is False:
                    skipped_by_sharing += 1
                    continue
                if mtype in ("steps", "distance_m") and sharing.get("steps") is False:
                    skipped_by_sharing += 1
                    continue
                if mtype == "sleep_duration_min" and sharing.get("sleep") is False:
                    skipped_by_sharing += 1
                    continue

                if str(m.get("provenance", provenance)) != provenance:
                    raise ValueError("Measurement provenance must match batch provenance.")

                meas_id = f"meas-{uuid.uuid4().hex[:12]}"
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO telemetry_measurements(
                        measurement_id, enrollment_id, device_id, entity_patient_id,
                        source_adapter, measurement_type, value_num, value_text, unit,
                        measured_at, synced_at, quality_status, source_record_id, provenance, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        meas_id,
                        enrollment_id,
                        device_id,
                        enr["entity_patient_id"],
                        str(m.get("source_adapter", source_adapter)),
                        mtype,
                        m.get("value_num"),
                        m.get("value_text"),
                        str(m["unit"]),
                        str(m["measured_at"]),
                        now,
                        str(m.get("quality_status", "unknown")),
                        str(m["source_record_id"]),
                        provenance,
                        json.dumps(m.get("metadata", {})),
                    ),
                )
                if cur.rowcount > 0:
                    inserted += 1
                else:
                    deduplicated += 1

            conn.execute(
                """
                INSERT INTO sync_history(
                    sync_id, enrollment_id, device_id, source_adapter, provenance,
                    started_at, completed_at, status, records_received, records_inserted, records_deduplicated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?, ?)
                """,
                (sync_id, enrollment_id, device_id, source_adapter, provenance, now, now, len(measurements), inserted, deduplicated),
            )
            conn.execute(
                """
                UPDATE registered_devices
                SET last_sync_at = ?, last_battery_pct = COALESCE(?, last_battery_pct),
                    connection_state = ?, updated_at = ?
                WHERE device_id = ?
                """,
                (now, battery_pct, connection_state, now, device_id),
            )
            evt_id = f"evt-{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO monitoring_events(
                    event_id, enrollment_id, entity_patient_id, event_type, severity,
                    payload_json, processed_by_agent, created_at
                ) VALUES (?, ?, ?, 'telemetry_synced', 'info', ?, 0, ?)
                """,
                (
                    evt_id,
                    enrollment_id,
                    enr["entity_patient_id"],
                    json.dumps({"sync_id": sync_id, "provenance": provenance, "inserted": inserted, "deduplicated": deduplicated}),
                    now,
                ),
            )
            conn.commit()

        agent_result = None
        diagnostic_note = None
        if provenance == "hardware_test":
            # Hard boundary (Section 15): personal hardware-test telemetry must never feed clinical agent workflows
            diagnostic_note = (
                "hardware_test batch isolated in diagnostic telemetry store; "
                "excluded from clinical agent orchestration and synthetic patient prioritization."
            )
        elif trigger_agent and inserted > 0:
            agent_result = self.orchestrator.run_for_event(
                enrollment_id=enrollment_id,
                trigger_event_id=evt_id,
                trigger_reason=f"telemetry_synced:{provenance}",
            )

        return {
            "sync_id": sync_id,
            "event_id": evt_id,
            "enrollment_id": enrollment_id,
            "device_id": device_id,
            "provenance": provenance,
            "records_received": len(measurements),
            "records_inserted": inserted,
            "records_deduplicated": deduplicated,
            "records_skipped_by_sharing": skipped_by_sharing,
            "synced_at": now,
            "diagnostic_isolation": diagnostic_note,
            "agent_result": agent_result,
        }

    def list_measurements(self, enrollment_id: str, limit: int = 500, provenance: str | None = None) -> list[dict[str, Any]]:
        clauses = ["enrollment_id = ?"]
        params: list[Any] = [enrollment_id]
        if provenance:
            clauses.append("provenance = ?")
            params.append(provenance)
        with self.app.db._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM telemetry_measurements WHERE {' AND '.join(clauses)} ORDER BY measured_at DESC LIMIT ?",
                [*params, limit],
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
            out.append(d)
        return out

    def submit_checkin(
        self,
        enrollment_id: str,
        feeling_score: int,
        symptoms: list[str],
        medication_taken: bool,
        callback_requested: bool,
        callback_reason: str | None,
        notes: str,
        provenance: str = "patient_reported",
        trigger_agent: bool = True,
        client_submission_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        prefs = enr["sharing_preferences"]
        if provenance == "patient_reported" and (not enr["consent_granted"] or not prefs.get("checkins", True)):
            raise ConflictError("Check-in sharing is paused. Review your privacy settings.")
        if enr["status"] != "active":
            raise ConflictError("Cannot submit check-in for non-active enrollment.")
        now = self._now()
        key = uuid.uuid5(uuid.NAMESPACE_URL, f"lumera:{enrollment_id}:{client_submission_id}") if client_submission_id else uuid.uuid4()
        chk_id = f"chk-{key.hex}"
        evt_id = f"evt-{key.hex}"
        with self.app.db._connect() as conn:
            written = conn.execute(
                """
                INSERT INTO patient_checkins(
                    checkin_id, enrollment_id, entity_patient_id, submitted_at, feeling_score,
                    symptoms_json, medication_taken, callback_requested, callback_reason, notes, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(checkin_id) DO NOTHING
                """,
                (
                    chk_id,
                    enrollment_id,
                    enr["entity_patient_id"],
                    now,
                    feeling_score,
                    json.dumps(symptoms),
                    1 if medication_taken else 0,
                    1 if callback_requested else 0,
                    callback_reason,
                    notes,
                    provenance,
                ),
            )
            if not written.rowcount:
                timestamp = conn.execute(
                    "SELECT submitted_at FROM patient_checkins WHERE checkin_id = ?", (chk_id,)
                ).fetchone()["submitted_at"]
                return {"checkin_id": chk_id, "event_id": evt_id, "submitted_at": timestamp, "agent_result": None}
            if details:
                conn.execute(
                    "INSERT INTO patient_checkin_details VALUES (?, ?)", (chk_id, json.dumps(details))
                )
            conn.execute(
                """
                INSERT INTO monitoring_events(
                    event_id, enrollment_id, entity_patient_id, event_type, severity,
                    payload_json, processed_by_agent, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    evt_id,
                    enrollment_id,
                    enr["entity_patient_id"],
                    "callback_requested" if callback_requested else "patient_checkin",
                    "high" if callback_requested or feeling_score <= 2 else "info",
                    json.dumps({"checkin_id": chk_id, "feeling_score": feeling_score, "callback_requested": callback_requested}),
                    now,
                ),
            )
            conn.commit()

        agent_result = None
        if trigger_agent and (callback_requested or feeling_score <= 2 or len(symptoms) > 0):
            agent_result = self.orchestrator.run_for_event(
                enrollment_id=enrollment_id,
                trigger_event_id=evt_id,
                trigger_reason="callback_requested" if callback_requested else "low_checkin_score",
            )
        return {"checkin_id": chk_id, "event_id": evt_id, "submitted_at": now, "agent_result": agent_result}

    def list_checkins(self, enrollment_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self.app.db._connect() as conn:
            rows = conn.execute(
                """SELECT c.*, d.details_json FROM patient_checkins c
                   LEFT JOIN patient_checkin_details d USING (checkin_id)
                   WHERE c.enrollment_id = ? ORDER BY c.submitted_at DESC LIMIT ?""",
                (enrollment_id, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d.update(json.loads(d.pop("details_json") or "{}"))
            d["symptoms"] = json.loads(d.pop("symptoms_json") or "[]")
            d["medication_taken"] = bool(d["medication_taken"])
            d["callback_requested"] = bool(d["callback_requested"])
            out.append(d)
        return out

    # ---------------------------- Synthetic Scenario & Recovery Views ----------------------------
    def load_synthetic_scenario(
        self,
        enrollment_id: str,
        scenario_name: str,
        days: int,
        replace_existing_synthetic: bool,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if scenario_name not in SYNTHETIC_SCENARIOS:
            raise ValueError(f"Unknown synthetic scenario '{scenario_name}'.")
        enr = self.get_enrollment(enrollment_id)
        if replace_existing_synthetic:
            with self.app.db._connect() as conn:
                conn.execute(
                    "DELETE FROM telemetry_measurements WHERE enrollment_id = ? AND provenance = 'synthetic'",
                    (enrollment_id,),
                )
                conn.execute(
                    "DELETE FROM patient_checkins WHERE enrollment_id = ? AND provenance = 'synthetic'",
                    (enrollment_id,),
                )
                conn.commit()

        # Register or reuse synthetic telemetry device (strictly isolated from hardware_test devices)
        dev = self.register_device(
            enrollment_id=enrollment_id,
            adapter_type="synthetic_telemetry",
            device_name=f"Synthetic Recovery Stream ({scenario_name})",
            device_identifier=f"synth-{enrollment_id}",
            firmware_version="SIM-1.0.0",
            capabilities=["heart_rate", "resting_heart_rate", "spo2", "steps", "sleep_duration_min"],
            provenance="synthetic",
            battery_pct=88,
            connection_state="connected",
            actor=actor,
        )

        measurements, checkins = build_synthetic_scenario_measurements(
            enrollment_id=enrollment_id,
            device_id=dev["device_id"],
            entity_patient_id=enr["entity_patient_id"],
            scenario_name=scenario_name,
            days=days,
        )
        ingest_res = self.ingest_telemetry_batch(
            enrollment_id=enrollment_id,
            device_id=dev["device_id"],
            source_adapter="synthetic_telemetry",
            provenance="synthetic",
            measurements=measurements,
            battery_pct=88,
            connection_state="connected",
            actor=actor,
            trigger_agent=False,
        )
        for chk in checkins:
            self.submit_checkin(
                enrollment_id=enrollment_id,
                feeling_score=chk["feeling_score"],
                symptoms=chk["symptoms"],
                medication_taken=chk["medication_taken"],
                callback_requested=chk["callback_requested"],
                callback_reason=chk["callback_reason"],
                notes=chk["notes"],
                provenance="synthetic",
                trigger_agent=False,
            )

        # Trigger one unified agent orchestration for the synthetic scenario load
        evt_id = f"evt-synth-{uuid.uuid4().hex[:10]}"
        now = self._now()
        with self.app.db._connect() as conn:
            conn.execute(
                """
                INSERT INTO monitoring_events(
                    event_id, enrollment_id, entity_patient_id, event_type, severity,
                    payload_json, processed_by_agent, created_at
                ) VALUES (?, ?, ?, 'synthetic_scenario_loaded', 'info', ?, 0, ?)
                """,
                (evt_id, enrollment_id, enr["entity_patient_id"], json.dumps({"scenario_name": scenario_name, "days": days}), now),
            )
            conn.commit()
        agent_res = self.orchestrator.run_for_event(
            enrollment_id=enrollment_id,
            trigger_event_id=evt_id,
            trigger_reason=f"synthetic_scenario:{scenario_name}",
        )
        self.app.db.append_audit(
            actor=actor,
            actor_role=actor_role,
            action="SYNTHETIC_SCENARIO_LOADED",
            target_type="monitoring_enrollment",
            target_id=enrollment_id,
            previous_state=None,
            updated_state=scenario_name,
            reason=f"Loaded {days}-day synthetic recovery scenario ({ingest_res['records_inserted']} records)",
            config_version=str(self.app.cfg.get("version", "1.0.0")),
            model_version=self.app.engine.version,
        )
        return {
            "enrollment_id": enrollment_id,
            "scenario_name": scenario_name,
            "device": dev,
            "ingestion": ingest_res,
            "agent_result": agent_res,
        }

    def get_patient_portal_dashboard(self, enrollment_id: str) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        devices = self.list_devices(enrollment_id)
        measurements = self.list_measurements(enrollment_id, limit=500)
        checkins = self.list_checkins(enrollment_id, limit=30)
        analytics = analyze_longitudinal_recovery(measurements, checkins, devices)
        interventions = self.orchestrator.tool_get_previous_interventions(enr["encounter_id"])
        rec_detail = self.app.get_patient_detail(enr["encounter_id"], include_wearables=False)
        weekly_rep = generate_grounded_report(enr, rec_detail, analytics, interventions, [], window_type="weekly", audience="patient")
        daily_rep = generate_grounded_report(enr, rec_detail, analytics, interventions, [], window_type="daily", audience="patient")

        with self.app.db._connect() as conn:
            last_sync = conn.execute(
                "SELECT * FROM sync_history WHERE enrollment_id = ? ORDER BY completed_at DESC LIMIT 1",
                (enrollment_id,),
            ).fetchone()
            last_device_sync = conn.execute(
                """SELECT completed_at, provenance, status, device_id FROM sync_history
                   WHERE enrollment_id = ? AND provenance = 'hardware_test' AND status = 'completed'
                   ORDER BY completed_at DESC LIMIT 1""",
                (enrollment_id,),
            ).fetchone()
            device_history = conn.execute(
                """SELECT * FROM (
                       SELECT t.*, ROW_NUMBER() OVER (
                           PARTITION BY measurement_type ORDER BY measured_at DESC
                       ) AS type_rank
                       FROM telemetry_measurements t
                       WHERE enrollment_id = ? AND provenance = 'hardware_test'
                         AND measurement_type IN ('heart_rate', 'resting_heart_rate', 'spo2', 'steps')
                   ) WHERE type_rank <= CASE WHEN measurement_type = 'steps' THEN 1500 ELSE 400 END
                   ORDER BY measured_at DESC""",
                (enrollment_id,),
            ).fetchall()

        portal = self.get_patient_care(enrollment_id)
        # Never mix synthetic demonstration readings into the device display.
        visible_measurements = []
        for row in device_history:
            normalized = normalize_measurement(dict(row))
            if normalized["is_valid"]:
                visible_measurements.append({
                    "type": normalized["measurement_type"],
                    "value": normalized["normalized_value"],
                    "unit": normalized["normalized_unit"],
                    "measured_at": row["measured_at"],
                    "device_id": row["device_id"],
                    "source_adapter": row["source_adapter"],
                    "metadata": json.loads(row["metadata_json"] or "{}"),
                })
        active_checkins = [c for c in checkins if c["provenance"] == "patient_reported"]
        return {
            **portal,
            "measurement_history": visible_measurements,
            "last_device_sync": dict(last_device_sync) if last_device_sync else None,
            "patient_checkins": active_checkins,
            "enrollment": {k: v for k, v in enr.items() if k not in {"patient_token_jti", "created_by"}},
            "devices": devices,
            "last_sync": dict(last_sync) if last_sync else None,
            "analytics_summary": {
                "baseline": analytics["baseline"],
                "recent": analytics["recent"],
                "coverage": analytics["coverage"],
                "daily_series": analytics["daily_series"],
                "missing_information": analytics["missing_information"],
            },
            "care_reminders": [
                {
                    "category": iv["category"],
                    "status": iv["status"],
                    "reason": iv["reason"],
                }
                for iv in interventions
            ],
            "recent_checkins": checkins,
            "daily_report": daily_rep,
            "weekly_report": weekly_rep,
            "non_emergency_notice": "For an emergency, call your local emergency number. Messages are reviewed during care-team hours.",
        }

    def get_patient_care(self, enrollment_id: str) -> dict[str, Any]:
        enr = self.get_enrollment(enrollment_id)
        with self.app.db._connect() as conn:
            discharge = conn.execute(
                """SELECT encounter_id, discharge_date, department, followup_scheduled_clean,
                          n_discharge_medications FROM encounters_index WHERE encounter_id = ?""",
                (enr["encounter_id"],),
            ).fetchone()
            plan = conn.execute(
                "SELECT plan_json, published_at FROM patient_care_plans WHERE enrollment_id = ?", (enrollment_id,)
            ).fetchone()
            responses = conn.execute(
                """SELECT item_id, response_date, response, recorded_at FROM patient_care_responses
                   WHERE enrollment_id = ? ORDER BY response_date DESC LIMIT 300""", (enrollment_id,)
            ).fetchall()
            requests = conn.execute(
                """SELECT request_id, kind, message, received_at, status FROM patient_contact_requests
                   WHERE enrollment_id = ? ORDER BY received_at DESC LIMIT 30""", (enrollment_id,)
            ).fetchall()
            approved = conn.execute(
                """SELECT status, reviewed_at FROM proposed_care_changes
                   WHERE enrollment_id = ? AND status IN ('approved', 'applied', 'applied_to_worklist')
                   ORDER BY reviewed_at DESC LIMIT 10""", (enrollment_id,)
            ).fetchall()
        return {
            "hospital_name": self.app.cfg.get("hospital_name"),
            "discharge_record": dict(discharge) if discharge else {},
            "monitoring_days": 30,
            "care_plan": {**json.loads(plan["plan_json"]), "published_at": plan["published_at"]} if plan else {},
            "care_responses": [dict(row) for row in responses],
            "contact_requests": [dict(row) for row in requests],
            "approved_reviews": [dict(row) for row in approved],
        }

    def publish_patient_care_plan(self, enrollment_id: str, plan: dict, actor: str, role: str) -> dict:
        self.get_enrollment(enrollment_id)
        if len({item["id"] for item in plan["items"]}) != len(plan["items"]):
            raise ValueError("Use a unique identifier for each care plan item.")
        now = self._now()
        with self.app.db._connect() as conn:
            conn.execute(
                """INSERT INTO patient_care_plans VALUES (?, ?, ?)
                   ON CONFLICT(enrollment_id) DO UPDATE SET
                       plan_json = excluded.plan_json, published_at = excluded.published_at""",
                (enrollment_id, json.dumps(plan), now),
            )
            self.app.db.append_audit(
                actor=actor, actor_role=role, action="PATIENT_CARE_PLAN_PUBLISHED",
                target_type="monitoring_enrollment", target_id=enrollment_id,
                previous_state=None, updated_state="published",
                reason="Staff published a patient-facing care plan",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version, conn=conn,
            )
            conn.commit()
        return {"published_at": now}

    def record_patient_care_response(self, enrollment_id: str, item_id: str, day: str, response: str) -> dict:
        if self.get_enrollment(enrollment_id)["status"] != "active":
            raise ConflictError("Monitoring is paused.")
        now = self._now()
        with self.app.db._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            plan = conn.execute(
                "SELECT plan_json FROM patient_care_plans WHERE enrollment_id = ?", (enrollment_id,)
            ).fetchone()
            items = json.loads(plan["plan_json"])["items"] if plan else []
            kind = next((item["kind"] for item in items if item["id"] == item_id), None)
            if response not in {"medication": {"taken", "missed"}, "task": {"done"}}.get(kind, set()):
                raise ValueError("This response is unavailable for the published care item.")
            conn.execute(
                """INSERT INTO patient_care_responses VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(enrollment_id, item_id, response_date) DO UPDATE SET
                       response = excluded.response, recorded_at = excluded.recorded_at""",
                (enrollment_id, item_id, day, response, now),
            )
            conn.commit()
        return {"response": response, "recorded_at": now}

    def submit_patient_contact(self, enrollment_id: str, request_id: str, kind: str, message: str) -> dict:
        enr = self.get_enrollment(enrollment_id)
        if enr["status"] in {"revoked", "terminated"}:
            raise ConflictError("Contact your hospital to reconnect your account.")
        if kind == "concern" and not message.strip():
            raise ValueError("Describe the concern you would like to share.")
        now = self._now()
        event_id = f"evt-{uuid.uuid5(uuid.NAMESPACE_URL, f'lumera:contact:{enrollment_id}:{request_id}').hex}"
        with self.app.db._connect() as conn:
            inserted = conn.execute(
                """INSERT INTO patient_contact_requests (enrollment_id, request_id, kind, message, received_at)
                   VALUES (?, ?, ?, ?, ?) ON CONFLICT(enrollment_id, request_id) DO NOTHING""",
                (enrollment_id, request_id, kind, message, now),
            ).rowcount
            if inserted:
                conn.execute(
                    """INSERT INTO monitoring_events (event_id, enrollment_id, entity_patient_id, event_type,
                           severity, payload_json, created_at) VALUES (?, ?, ?, ?, 'info', ?, ?)""",
                    (event_id, enrollment_id, enr["entity_patient_id"], f"patient_{kind}",
                     json.dumps({"request_id": request_id}), now),
                )
            row = conn.execute(
                "SELECT received_at, status FROM patient_contact_requests WHERE enrollment_id = ? AND request_id = ?",
                (enrollment_id, request_id),
            ).fetchone()
            conn.commit()
        return dict(row)

    def set_patient_contact_status(self, enrollment_id: str, request_id: str, status: str) -> dict:
        with self.app.db._connect() as conn:
            if not conn.execute(
                "UPDATE patient_contact_requests SET status = ? WHERE enrollment_id = ? AND request_id = ?",
                (status, enrollment_id, request_id),
            ).rowcount:
                raise KeyError("Request not found.")
            conn.commit()
        return {"status": status}

    def get_hospital_monitoring_overview(self, discharge_week_start: str | None = None) -> dict[str, Any]:
        with self.app.db._connect() as conn:
            enr_rows = conn.execute(
                "SELECT * FROM monitoring_enrollments ORDER BY updated_at DESC"
            ).fetchall()

        enrolled_patients: list[dict[str, Any]] = []
        for er in enr_rows:
            enr = dict(er)
            enr["sharing_preferences"] = json.loads(enr.pop("data_sharing_json") or "{}")
            enr.pop("enrollment_code_hash", None)
            if discharge_week_start and enr["discharge_week_start"] != discharge_week_start:
                continue
            enr_id = enr["enrollment_id"]
            devices = self.list_devices(enr_id)
            measurements = self.list_measurements(enr_id, limit=500)
            checkins = self.list_checkins(enr_id, limit=10)
            analytics = analyze_longitudinal_recovery(measurements, checkins, devices)
            rec = self.app.get_patient_detail(enr["encounter_id"])
            with self.app.db._connect() as conn:
                props = [
                    self._decode_proposal(dict(p))
                    for p in conn.execute(
                        "SELECT * FROM proposed_care_changes WHERE enrollment_id = ? ORDER BY created_at DESC LIMIT 5",
                        (enr_id,),
                    ).fetchall()
                ]
                sync_rows = [
                    dict(s)
                    for s in conn.execute(
                        "SELECT * FROM sync_history WHERE enrollment_id = ? ORDER BY completed_at DESC LIMIT 10",
                        (enr_id,),
                    ).fetchall()
                ]
                reports = [
                    json.loads(r["summary_json"])
                    for r in conn.execute(
                        "SELECT summary_json FROM recovery_summaries WHERE enrollment_id = ? AND audience = 'clinician' ORDER BY created_at DESC LIMIT 2",
                        (enr_id,),
                    ).fetchall()
                ]
            last_sync = sync_rows[0] if sync_rows else None
            freshness = self._compute_freshness(last_sync["completed_at"] if last_sync else None)
            annotated_meas = self._annotate_measurements(measurements[:40], last_sync["completed_at"] if last_sync else None)
            enrolled_patients.append(
                {
                    "enrollment": enr,
                    "frozen_discharge_risk": rec["model_predictions"]["calibrated_risk_score"],
                    "frozen_model_version": rec["model_predictions"]["model_version"],
                    "department": rec["source_observations"].get("department"),
                    "primary_dx_norm": rec["cleaned_values"].get("primary_dx_norm"),
                    "devices": devices,
                    "last_sync": last_sync,
                    "sync_logs": sync_rows,
                    "data_freshness": freshness,
                    "recent_measurements": annotated_meas,
                    "analytics": analytics,
                    "recent_checkins": checkins,
                    "proposals": props,
                    "reports": reports,
                }
            )

        return {
            "policy_disclaimer": POLICY_DISCLAIMER,
            "enrolled_count": len(enrolled_patients),
            "enrolled_patients": enrolled_patients,
        }

    def _compute_freshness(self, ts_iso: str | None) -> dict[str, Any]:
        if not ts_iso:
            return {"status": "missing", "hours_since_last_sync": None, "label": "No telemetry synced yet"}
        try:
            dt = datetime.fromisoformat(str(ts_iso).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            hrs = round(max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0), 2)
        except Exception:
            return {"status": "unknown", "hours_since_last_sync": None, "label": "Timestamp unparseable"}
        if hrs <= 1.0:
            return {"status": "fresh", "hours_since_last_sync": hrs, "label": f"Fresh ({round(hrs * 60)} min ago)"}
        if hrs <= 24.0:
            return {"status": "recent", "hours_since_last_sync": hrs, "label": f"Recent ({hrs:.1f}h ago)"}
        return {"status": "stale", "hours_since_last_sync": hrs, "label": f"Stale ({hrs:.1f}h ago — verify device sync)"}

    def _annotate_measurements(self, measurements: list[dict[str, Any]], latest_sync_at: str | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in measurements:
            item = dict(m)
            item["is_new_in_latest_sync"] = bool(latest_sync_at and str(item.get("synced_at", "")) >= str(latest_sync_at))
            out.append(item)
        return out

    def get_hardware_diagnostics_overview(self) -> dict[str, Any]:
        """Return isolated hardware_test smartwatch telemetry, freshness, capabilities & sync logs."""
        with self.app.db._connect() as conn:
            dev_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM registered_devices WHERE provenance = 'hardware_test' ORDER BY updated_at DESC"
                ).fetchall()
            ]
            devices_out: list[dict[str, Any]] = []
            for dev in dev_rows:
                dev["capabilities"] = json.loads(dev.pop("capabilities_json") or "[]")
                dev["unverified_capabilities"] = (
                    ["live_continuous_hr_streaming", "clinical_sleep_staging"]
                    if dev["adapter_type"] == "moyoung_ble"
                    else []
                )
                did = dev["device_id"]
                sync_rows = [
                    dict(s)
                    for s in conn.execute(
                        "SELECT * FROM sync_history WHERE device_id = ? AND provenance = 'hardware_test' ORDER BY completed_at DESC LIMIT 15",
                        (did,),
                    ).fetchall()
                ]
                meas_rows = [
                    dict(m)
                    for m in conn.execute(
                        """
                        SELECT * FROM telemetry_measurements
                        WHERE device_id = ? AND provenance = 'hardware_test'
                        ORDER BY measured_at DESC LIMIT 80
                        """,
                        (did,),
                    ).fetchall()
                ]
                last_sync = sync_rows[0] if sync_rows else None
                latest_sync_at = last_sync["completed_at"] if last_sync else dev.get("last_sync_at")
                freshness = self._compute_freshness(latest_sync_at)
                annotated = self._annotate_measurements(meas_rows, latest_sync_at)
                hr_hist = [m for m in annotated if m["measurement_type"] in ("heart_rate", "resting_heart_rate")][:20]
                spo2_hist = [m for m in annotated if m["measurement_type"] == "spo2"][:15]
                steps_hist = [m for m in annotated if m["measurement_type"] == "steps"][:15]
                devices_out.append(
                    {
                        "device": dev,
                        "freshness": freshness,
                        "last_sync": last_sync,
                        "sync_logs": sync_rows,
                        "new_records_count": sum(1 for m in annotated if m["is_new_in_latest_sync"]),
                        "historical_records_count": sum(1 for m in annotated if not m["is_new_in_latest_sync"]),
                        "latest_heart_rate": hr_hist,
                        "latest_spo2": spo2_hist,
                        "latest_steps": steps_hist,
                    }
                )
        return {
            "isolated_hardware_mode": True,
            "excluded_from_clinical_queue": True,
            "isolation_notice": (
                "HARDWARE DIAGNOSTIC MODE: Physical smartwatch streams (`provenance=hardware_test`) remain strictly "
                "isolated from synthetic patient records, official CatBoost probabilities, and clinical agent decisions."
            ),
            "device_count": len(devices_out),
            "devices": devices_out,
        }

    def _decode_proposal(self, row: dict[str, Any]) -> dict[str, Any]:
        row["evidence"] = json.loads(row.pop("evidence_json") or "[]")
        row["missing_info"] = json.loads(row.pop("missing_info_json") or "[]")
        row["capacity_impact"] = json.loads(row.pop("capacity_impact_json") or "{}")
        return row

    def list_agent_activity(self, limit: int = 50) -> dict[str, Any]:
        with self.app.db._connect() as conn:
            tasks_raw = conn.execute("SELECT * FROM agent_tasks ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
            props_raw = conn.execute("SELECT * FROM proposed_care_changes ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            decisions_raw = conn.execute("SELECT * FROM review_decisions ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            events_raw = conn.execute("SELECT * FROM monitoring_events ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        tasks = []
        for t in tasks_raw:
            d = dict(t)
            d["plan"] = json.loads(d.pop("plan_json") or "{}")
            d["tool_history"] = json.loads(d.pop("tool_history_json") or "[]")
            tasks.append(d)
        props = [self._decode_proposal(dict(p)) for p in props_raw]
        return {
            "tasks": tasks,
            "proposals": props,
            "review_decisions": [dict(r) for r in decisions_raw],
            "monitoring_events": [
                {**dict(e), "payload": json.loads(e["payload_json"])} for e in events_raw
            ],
        }

    def review_proposal(
        self,
        proposal_id: str,
        decision: str,
        note: str,
        assigned_staff: str | None,
        apply_to_worklist: bool,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        with self.app.db._connect() as conn:
            row = conn.execute("SELECT * FROM proposed_care_changes WHERE proposal_id = ?", (proposal_id,)).fetchone()
            if not row:
                raise KeyError(f"Proposal '{proposal_id}' not found.")
            prop = self._decode_proposal(dict(row))
            if prop["status"] != "pending_review":
                raise ConflictError(f"Proposal '{proposal_id}' is already '{prop['status']}'.")

            if decision == "approved" and prop["recommended_role"] == "pharmacist_deferred":
                # Preserve pharmacist boundary: cannot approve nurse reassignment of pharmacist med-rec
                pass
            if decision == "approved" and apply_to_worklist:
                cap = self.orchestrator.tool_check_weekly_outreach_capacity(
                    prop["discharge_week_start"], prop["entity_patient_id"]
                )
                if not cap["can_add_without_displacement"]:
                    raise ConflictError(
                        "Weekly 50-patient outreach capacity is full; cannot add without displacing an approved patient."
                    )

            now = self._now()
            eff_staff = assigned_staff or prop.get("assigned_staff")
            applied_worklist_id: str | None = None
            enr_lookup = conn.execute(
                "SELECT encounter_id FROM monitoring_enrollments WHERE enrollment_id = ?",
                (prop["enrollment_id"],),
            ).fetchone()
            encounter_id = str(enr_lookup["encounter_id"]) if enr_lookup else prop["entity_patient_id"]
            if decision == "approved" and apply_to_worklist and prop["recommended_role"] != "pharmacist_deferred":
                wl_row = conn.execute(
                    """
                    SELECT * FROM worklists
                    WHERE discharge_week_start = ? AND mode = 'operational'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (prop["discharge_week_start"],),
                ).fetchone()
                if wl_row:
                    wl_payload = json.loads(wl_row["payload_json"])
                    selected = list(wl_payload.get("selected", []))
                    waitlist = list(wl_payload.get("waitlist", []))
                    ent_id = prop["entity_patient_id"]
                    existing_item = next((s for s in selected if s.get("entity_patient_id") == ent_id), None)
                    if existing_item is not None:
                        existing_item["wearable_escalation_status"] = "approved"
                        existing_item["wearable_proposal_id"] = proposal_id
                        existing_item["wearable_priority_indicator"] = prop["priority_indicator"]
                        applied_worklist_id = str(wl_row["worklist_id"])
                    elif len(selected) < int(wl_row["capacity"]):
                        ctx = self.app.get_patient_detail(encounter_id)
                        selected.append(
                            {
                                "entity_patient_id": ent_id,
                                "encounter_id": encounter_id,
                                "calibrated_risk_score": ctx["model_predictions"]["calibrated_risk_score"],
                                "primary_intervention": prop["recommended_action"],
                                "assigned_role": prop["recommended_role"],
                                "wearable_escalation_status": "approved",
                                "wearable_proposal_id": proposal_id,
                                "wearable_priority_indicator": prop["priority_indicator"],
                                "added_via_wearable_proposal": True,
                            }
                        )
                        waitlist = [w for w in waitlist if w.get("entity_patient_id") != ent_id]
                        wl_payload["selected"] = selected
                        wl_payload["waitlist"] = waitlist
                        wl_payload["n_selected"] = len(selected)
                        applied_worklist_id = str(wl_row["worklist_id"])
                    if applied_worklist_id:
                        wl_payload["selected"] = selected
                        conn.execute(
                            "UPDATE worklists SET payload_json = ? WHERE worklist_id = ?",
                            (json.dumps(wl_payload), applied_worklist_id),
                        )

                # Upsert secondary operational intervention row (is_primary=0 avoids double-counting unique contacts)
                rec_id = f"{encounter_id}:RULE-WRB-{proposal_id[-6:]}"
                conn.execute(
                    """
                    INSERT OR REPLACE INTO interventions(
                        recommendation_id, encounter_id, entity_patient_id, discharge_week_start,
                        rule_id, rule_version, category, is_primary, responsible_role, assigned_staff,
                        status, reason, triggering_facts_json, missing_info_json, evidence_source,
                        limitations, deferred_reason, notes, version, is_simulated, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 'approved', ?, ?, ?, 'wearable_agent_proposal', ?, NULL, ?, 1, 1, ?)
                    """,
                    (
                        rec_id,
                        encounter_id,
                        prop["entity_patient_id"],
                        prop["discharge_week_start"],
                        f"RULE-WRB-{prop['proposal_type']}",
                        "1.0.0",
                        f"Wearable recovery follow-up ({prop['proposal_type']})",
                        prop["recommended_role"],
                        eff_staff,
                        prop["recommended_action"],
                        json.dumps(prop["evidence"]),
                        json.dumps(prop["missing_info"]),
                        POLICY_DISCLAIMER,
                        note or "Approved from recovery monitoring workspace",
                        now,
                    ),
                )

            conn.execute(
                """
                UPDATE proposed_care_changes
                SET status = ?, assigned_staff = ?, reviewed_by = ?, reviewed_at = ?, review_note = ?
                WHERE proposal_id = ?
                """,
                (decision, eff_staff, actor, now, note, proposal_id),
            )
            dec_id = f"dec-{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO review_decisions(decision_id, proposal_id, task_id, actor, actor_role, decision, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (dec_id, proposal_id, prop["task_id"], actor, actor_role, decision, note, now),
            )
            conn.execute(
                "UPDATE agent_tasks SET status = ?, updated_at = ? WHERE task_id = ?",
                ("completed" if decision in ("approved", "rejected") else "awaiting_approval", now, prop["task_id"]),
            )
            self.app.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="CARE_PROPOSAL_REVIEWED",
                target_type="proposed_care_change",
                target_id=proposal_id,
                previous_state="pending_review",
                updated_state=decision,
                reason=note or f"Human review decision: {decision}",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM proposed_care_changes WHERE proposal_id = ?", (proposal_id,)).fetchone()
        out = self._decode_proposal(dict(updated))
        out["applied_to_worklist_id"] = applied_worklist_id
        return out

    def get_recovery_operational_queue(self, discharge_week_start: str) -> dict[str, Any]:
        """Separate recovery-aware operational review queue preserving official ranking & standard care."""
        cap = int(self.app.cfg.get("prioritization", {}).get("default_weekly_capacity", 50))
        with self.app.db._connect() as conn:
            enc_rows = conn.execute(
                """
                SELECT entity_patient_id, encounter_id, MAX(calibrated_risk_score) AS frozen_risk,
                       department, primary_dx_norm, requires_escalation
                FROM encounters_index
                WHERE discharge_week_start = ?
                GROUP BY entity_patient_id
                ORDER BY frozen_risk DESC, entity_patient_id ASC
                """,
                (discharge_week_start,),
            ).fetchall()
            enr_rows = conn.execute(
                "SELECT * FROM monitoring_enrollments WHERE discharge_week_start = ?",
                (discharge_week_start,),
            ).fetchall()
            synth_enr_ids = {
                str(r[0])
                for r in conn.execute(
                    """
                    SELECT DISTINCT enrollment_id FROM telemetry_measurements WHERE provenance = 'synthetic'
                    UNION
                    SELECT DISTINCT enrollment_id FROM registered_devices WHERE provenance = 'synthetic'
                    """
                ).fetchall()
            }
            hw_isolated_ids = {
                str(r[0])
                for r in conn.execute(
                    """
                    SELECT DISTINCT enrollment_id FROM telemetry_measurements WHERE provenance = 'hardware_test'
                    UNION
                    SELECT DISTINCT enrollment_id FROM registered_devices WHERE provenance = 'hardware_test'
                    """
                ).fetchall()
            } - synth_enr_ids
            props_raw = conn.execute(
                "SELECT * FROM proposed_care_changes WHERE discharge_week_start = ? ORDER BY created_at DESC",
                (discharge_week_start,),
            ).fetchall()

        enr_by_entity = {str(r["entity_patient_id"]): dict(r) for r in enr_rows}
        prop_by_entity: dict[str, dict[str, Any]] = {}
        for p in props_raw:
            ent = str(p["entity_patient_id"])
            if ent not in prop_by_entity:
                prop_by_entity[ent] = self._decode_proposal(dict(p))

        queue_items: list[dict[str, Any]] = []
        wearable_enrolled_total = 0
        non_wearable_total = 0
        wearable_top50 = 0
        non_wearable_top50 = 0

        for idx, er in enumerate(enc_rows):
            ent = str(er["entity_patient_id"])
            frozen_risk = float(er["frozen_risk"])
            enr = enr_by_entity.get(ent)
            # Hardware-test enrollments stay isolated from clinical operational prioritization
            is_synthetic_wearable = bool(enr and enr["status"] == "active" and enr["enrollment_id"] in synth_enr_ids)
            if is_synthetic_wearable:
                wearable_enrolled_total += 1
            else:
                non_wearable_total += 1

            prop = prop_by_entity.get(ent) if is_synthetic_wearable else None
            indicator = float(prop["priority_indicator"]) if prop else round(frozen_risk * 100.0, 2)
            queue_items.append(
                {
                    "entity_patient_id": ent,
                    "encounter_id": er["encounter_id"],
                    "frozen_discharge_risk": frozen_risk,
                    "official_rank_in_week": idx + 1,
                    "wearable_enrolled": is_synthetic_wearable,
                    "hardware_test_isolated": bool(enr and enr["enrollment_id"] in hw_isolated_ids),
                    "enrollment_id": enr["enrollment_id"] if is_synthetic_wearable else None,
                    "operational_priority_indicator": indicator,
                    "priority_label": PRIORITY_INDICATOR_LABEL,
                    "latest_proposal": prop,
                    "standard_care_preserved": True,
                }
            )

        queue_items.sort(key=lambda x: (-x["operational_priority_indicator"], -x["frozen_discharge_risk"], x["entity_patient_id"]))
        for rank_idx, item in enumerate(queue_items[:cap], start=1):
            item["recovery_queue_rank"] = rank_idx
            if item["wearable_enrolled"]:
                wearable_top50 += 1
            else:
                non_wearable_top50 += 1

        # Allocation audit comparing wearable vs non-wearable cohorts
        fairness_audit = {
            "weekly_capacity": cap,
            "total_unique_entities": len(queue_items),
            "wearable_enrolled_total": wearable_enrolled_total,
            "hardware_test_isolated_count": len(hw_isolated_ids),
            "non_wearable_total": non_wearable_total,
            "wearable_in_top_capacity": wearable_top50,
            "non_wearable_in_top_capacity": non_wearable_top50,
            "wearable_top_rate": round(wearable_top50 / wearable_enrolled_total, 3) if wearable_enrolled_total else 0.0,
            "non_wearable_top_rate": round(non_wearable_top50 / non_wearable_total, 3) if non_wearable_total else 0.0,
            "standard_care_guarantee": "Non-wearable and declined-monitoring patients retain baseline discharge-risk prioritization without suppression.",
        }

        return {
            "discharge_week_start": discharge_week_start,
            "priority_indicator_label": PRIORITY_INDICATOR_LABEL,
            "policy_disclaimer": POLICY_DISCLAIMER,
            "fairness_allocation_audit": fairness_audit,
            "items": queue_items[: min(100, len(queue_items))],
        }

    def purge_hardware_diagnostics(self, actor: str, actor_role: str) -> dict[str, Any]:
        """Remove personal hardware_test devices, measurements, and sync logs before distributable exports."""
        with self.app.db._connect() as conn:
            del_meas = conn.execute("DELETE FROM telemetry_measurements WHERE provenance = 'hardware_test'").rowcount
            del_sync = conn.execute("DELETE FROM sync_history WHERE provenance = 'hardware_test'").rowcount
            del_devs = conn.execute("DELETE FROM registered_devices WHERE provenance = 'hardware_test'").rowcount
            self.app.db.append_audit(
                actor=actor,
                actor_role=actor_role,
                action="HARDWARE_DIAGNOSTICS_PURGED",
                target_type="wearable_diagnostics",
                target_id="hardware_test",
                previous_state=None,
                updated_state="purged",
                reason=f"Purged {del_meas} measurements, {del_sync} sync logs, {del_devs} hardware_test devices",
                config_version=str(self.app.cfg.get("version", "1.0.0")),
                model_version=self.app.engine.version,
                conn=conn,
            )
            conn.commit()
        return {"purged_measurements": del_meas, "purged_sync_logs": del_sync, "purged_devices": del_devs}


def HTTPException_forbidden() -> Exception:
    from fastapi import HTTPException, status

    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Resource access forbidden for this enrollment.")
