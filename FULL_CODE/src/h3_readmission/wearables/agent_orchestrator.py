"""Genuine agentic care coordination orchestrator for HC-03 post-discharge wearable monitoring.

Provides one cohesive orchestrator with 13 typed, audited specialist tools, persistent
task state, duplicate-event prevention, bounded retries, safe replanning when staff or
capacity changes, and mandatory human approval checkpoints.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from h3_readmission.wearables.recovery_engine import (
    analyze_longitudinal_recovery,
    generate_grounded_report,
)

AGENT_SYSTEM_VERSION = "1.0.0"

PRIORITY_INDICATOR_LABEL = (
    "Unvalidated operational priority indicator (not a clinical readmission probability)"
)


class AgentOrchestrator:
    """Event-driven care coordination orchestrator over typed backend tools."""

    def __init__(self, app_service: Any, wearable_service: Any) -> None:
        self.app_service = app_service
        self.ws = wearable_service

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    # ---------------------------- Typed Specialist Tools ----------------------------
    def tool_get_patient_discharge_context(self, encounter_id: str) -> dict[str, Any]:
        rec = self.app_service.get_patient_detail(encounter_id)
        return {
            "encounter_id": rec["encounter_id"],
            "patient_id": rec["patient_id"],
            "entity_patient_id": rec["inferred_attributes"]["entity_patient_id"],
            "discharge_date": rec["discharge_date"],
            "discharge_week_start": rec["discharge_week_start"],
            "department": rec["source_observations"].get("department"),
            "primary_dx_norm": rec["cleaned_values"].get("primary_dx_norm"),
            "n_discharge_medications": rec["cleaned_values"].get("n_discharge_medications"),
            "followup_scheduled": rec["cleaned_values"].get("followup_scheduled_clean"),
            "safety": rec["safety"],
        }

    def tool_get_frozen_catboost_prediction(self, encounter_id: str) -> dict[str, Any]:
        rec = self.app_service.get_patient_detail(encounter_id)
        preds = rec["model_predictions"]
        return {
            "encounter_id": encounter_id,
            "calibrated_risk_score": float(preds["calibrated_risk_score"]),
            "raw_risk_score": float(preds["raw_risk_score"]),
            "model_version": preds["model_version"],
            "frozen": True,
        }

    def tool_get_patient_explanations(self, encounter_id: str) -> dict[str, Any]:
        return self.app_service.get_patient_explanation(encounter_id)

    def tool_get_recent_wearable_measurements(self, enrollment_id: str, limit: int = 500) -> list[dict[str, Any]]:
        return self.ws.list_measurements(enrollment_id, limit=limit)

    def tool_assess_data_coverage_and_quality(
        self,
        measurements: list[dict[str, Any]],
        checkins: list[dict[str, Any]],
        devices: list[dict[str, Any]],
    ) -> dict[str, Any]:
        analytics = analyze_longitudinal_recovery(measurements, checkins, devices)
        return {
            "coverage": analytics["coverage"],
            "missing_information": analytics["missing_information"],
            "provenances_present": analytics["provenances_present"],
        }

    def tool_analyze_recovery_trends(
        self,
        measurements: list[dict[str, Any]],
        checkins: list[dict[str, Any]],
        devices: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return analyze_longitudinal_recovery(measurements, checkins, devices)

    def tool_get_previous_interventions(self, encounter_id: str) -> list[dict[str, Any]]:
        with self.app_service.db._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM interventions WHERE encounter_id = ? ORDER BY is_primary DESC",
                (encounter_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def tool_check_available_staff(self, discharge_week_start: str) -> dict[str, Any]:
        staff_summary = self.app_service.get_staff_summary(week=discharge_week_start)
        roles = staff_summary.get("roles_config", {})
        pharm_cfg = roles.get("pharmacist", {})
        nurse_cfg = roles.get("nurse", {})
        breakdown = {b["staff_member"]: b for b in staff_summary.get("staff_breakdown", [])}
        nurse_max = int(nurse_cfg.get("max_weekly_patients", 22))
        pharm_max = int(pharm_cfg.get("max_weekly_patients", 15))
        enforce = bool(staff_summary.get("enforce_staff_workload_limits", True))
        nurse_slots_full = enforce and all(
            breakdown.get(f"Nurse-{i}", {}).get("unique_patients", 0) >= nurse_max
            for i in range(1, max(1, int(nurse_cfg.get("count", 2))) + 1)
        )
        pharm_slots_full = enforce and all(
            breakdown.get(f"Pharmacist-{i}", {}).get("unique_patients", 0) >= pharm_max
            for i in range(1, max(1, int(pharm_cfg.get("count", 1))) + 1)
        )
        return {
            "nurse_available": bool(nurse_cfg.get("available", True)),
            "nurse_count": int(nurse_cfg.get("count", 2)),
            "nurse_max_weekly_patients": nurse_max,
            "nurse_at_capacity": nurse_slots_full,
            "pharmacist_available": bool(pharm_cfg.get("available", True)),
            "pharmacist_count": int(pharm_cfg.get("count", 1)),
            "pharmacist_max_weekly_patients": pharm_max,
            "pharmacist_at_capacity": pharm_slots_full,
            "roles": roles,
        }

    def tool_check_weekly_outreach_capacity(self, discharge_week_start: str, entity_patient_id: str) -> dict[str, Any]:
        default_cap = int(self.app_service.cfg.get("prioritization", {}).get("default_weekly_capacity", 50))
        with self.app_service.db._connect() as conn:
            wl = conn.execute(
                "SELECT * FROM worklists WHERE discharge_week_start = ? AND mode = 'operational' ORDER BY created_at DESC LIMIT 1",
                (discharge_week_start,),
            ).fetchone()
            already_contacted_rows = conn.execute(
                """
                SELECT DISTINCT entity_patient_id FROM interventions
                WHERE discharge_week_start = ? AND status IN ('contact_attempted','contact_completed','follow_up_arranged','completed')
                """,
                (discharge_week_start,),
            ).fetchall()
            already_contacted_entities = {str(r["entity_patient_id"]) for r in already_contacted_rows}

            approved_prop_entities = {
                str(r["entity_patient_id"])
                for r in conn.execute(
                    "SELECT DISTINCT entity_patient_id FROM proposed_care_changes WHERE discharge_week_start = ? AND status = 'approved'",
                    (discharge_week_start,),
                ).fetchall()
            }

        selected_entities: set[str] = set()
        worklist_status = "none"
        worklist_id = None
        if wl:
            worklist_status = str(wl["status"])
            worklist_id = str(wl["worklist_id"])
            payload = json.loads(wl["payload_json"])
            selected_entities = {str(x["entity_patient_id"]) for x in payload.get("selected", [])}
            capacity = int(wl["capacity"])
        else:
            capacity = default_cap

        # Union avoids double-counting a patient already in selected worklist or already contacted
        occupied = selected_entities | already_contacted_entities | approved_prop_entities
        in_current_slots = entity_patient_id in occupied
        used_slots = len(occupied)
        remaining_slots = max(0, capacity - used_slots)
        return {
            "discharge_week_start": discharge_week_start,
            "weekly_capacity": capacity,
            "used_slots": used_slots,
            "remaining_slots": remaining_slots,
            "already_on_worklist": entity_patient_id in selected_entities,
            "already_contacted": entity_patient_id in already_contacted_entities,
            "worklist_id": worklist_id,
            "worklist_status": worklist_status,
            "can_add_without_displacement": in_current_slots or remaining_slots > 0,
        }

    def tool_create_proposed_care_review_task(
        self,
        task_id: str,
        enrollment: dict[str, Any],
        proposal: dict[str, Any],
    ) -> dict[str, Any]:
        now = self._now()
        prop_id = f"prop-{uuid.uuid4().hex[:10]}"
        with self.app_service.db._connect() as conn:
            conn.execute(
                """
                INSERT INTO proposed_care_changes(
                    proposal_id, task_id, enrollment_id, entity_patient_id, discharge_week_start,
                    proposal_type, recommended_action, recommended_role, assigned_staff,
                    priority_indicator, priority_label, evidence_json, missing_info_json,
                    capacity_impact_json, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', ?)
                """,
                (
                    prop_id,
                    task_id,
                    enrollment["enrollment_id"],
                    enrollment["entity_patient_id"],
                    enrollment["discharge_week_start"],
                    proposal["proposal_type"],
                    proposal["recommended_action"],
                    proposal["recommended_role"],
                    proposal.get("assigned_staff"),
                    float(proposal["priority_indicator"]),
                    PRIORITY_INDICATOR_LABEL,
                    json.dumps(proposal["evidence"]),
                    json.dumps(proposal["missing_info"]),
                    json.dumps(proposal["capacity_impact"]),
                    now,
                ),
            )
            conn.commit()
        return {
            "proposal_id": prop_id,
            "priority_label": PRIORITY_INDICATOR_LABEL,
            **proposal,
            "status": "pending_review",
        }

    def tool_generate_recovery_report(
        self,
        enrollment: dict[str, Any],
        patient_record: dict[str, Any],
        analytics: dict[str, Any],
        interventions: list[dict[str, Any]],
        proposals: list[dict[str, Any]],
        window_type: str = "weekly",
    ) -> dict[str, Any]:
        clin_report = generate_grounded_report(
            enrollment=enrollment,
            patient_record=patient_record,
            analytics=analytics,
            existing_interventions=interventions,
            proposed_changes=proposals,
            window_type=window_type,
            audience="clinician",
        )
        pat_report = generate_grounded_report(
            enrollment=enrollment,
            patient_record=patient_record,
            analytics=analytics,
            existing_interventions=interventions,
            proposed_changes=proposals,
            window_type=window_type,
            audience="patient",
        )
        now = self._now()
        prov = ",".join(analytics.get("provenances_present", [])) or "none"
        with self.app_service.db._connect() as conn:
            for rep, aud in [(clin_report, "clinician"), (pat_report, "patient")]:
                conn.execute(
                    """
                    INSERT INTO recovery_summaries(
                        summary_id, enrollment_id, entity_patient_id, window_type, audience,
                        period_start, period_end, provenance, policy_version, summary_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rep["report_id"],
                        enrollment["enrollment_id"],
                        enrollment["entity_patient_id"],
                        window_type,
                        aud,
                        rep["period_start"],
                        rep["period_end"],
                        prov,
                        analytics.get("policy_version", "1.0.0"),
                        json.dumps(rep),
                        now,
                    ),
                )
            conn.commit()
        return {"clinician_report_id": clin_report["report_id"], "patient_report_id": pat_report["report_id"]}

    def tool_request_human_approval(self, task_id: str, proposal_id: str, summary: str) -> dict[str, Any]:
        now = self._now()
        with self.app_service.db._connect() as conn:
            conn.execute(
                "UPDATE agent_tasks SET status = 'awaiting_approval', updated_at = ? WHERE task_id = ?",
                (now, task_id),
            )
            conn.commit()
        return {"task_id": task_id, "proposal_id": proposal_id, "gate": "human_approval_required", "summary": summary}

    def tool_record_action_outcome(
        self,
        actor: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        prev_state: str | None,
        new_state: str | None,
        reason: str,
    ) -> dict[str, Any]:
        entry_hash = self.app_service.db.append_audit(
            actor=actor,
            actor_role=actor_role,
            action=action,
            target_type=target_type,
            target_id=target_id,
            previous_state=prev_state,
            updated_state=new_state,
            reason=reason,
            config_version=str(self.app_service.cfg.get("version", "1.0.0")),
            model_version=self.app_service.engine.version,
        )
        return {"audit_hash": entry_hash, "action": action, "target_id": target_id}

    # ---------------------------- Core Orchestration & Replanning ----------------------------
    def _build_proposal(
        self,
        ctx: dict[str, Any],
        pred: dict[str, Any],
        analytics: dict[str, Any],
        interventions: list[dict[str, Any]],
        staff: dict[str, Any],
        cap: dict[str, Any],
    ) -> dict[str, Any]:
        signals = analytics.get("review_signals", [])
        high_signals = [s for s in signals if s["severity"] == "high"]
        mod_signals = [s for s in signals if s["severity"] == "moderate"]
        med_count = int(ctx.get("n_discharge_medications") or 0)
        has_med_rec = any(iv.get("category") == "Pharmacist medication reconciliation" for iv in interventions)

        # Non-saturating operational priority indicator points (explicitly NOT a clinical probability!)
        base_ind = round(float(pred["calibrated_risk_score"]) * 100.0, 2)
        signal_boost = len(high_signals) * 15.0 + len(mod_signals) * 7.0 + (10.0 if analytics.get("callback_requested") else 0.0)
        priority_indicator = round(base_ind + signal_boost, 2)

        evidence = [
            f"Frozen discharge CatBoost risk: {pred['calibrated_risk_score']:.4f} ({pred['model_version']})",
            analytics.get("change_summary", ""),
        ] + [f"{s['signal_id']}: {s['evidence']}" for s in signals]

        missing_info = list(analytics.get("missing_information", []))

        # Choose proposal & role respecting staff boundaries
        pharm_avail = bool(staff.get("pharmacist_available", True))
        wants_pharm = (med_count >= 8 or has_med_rec) and (len(high_signals) > 0 or len(mod_signals) > 0)

        if high_signals:
            if cap["already_on_worklist"]:
                prop_type = "escalate_wearable_review"
                action = (
                    "Escalate nurse outreach priority within approved weekly list based on post-discharge wearable & check-in signals"
                )
            elif cap["can_add_without_displacement"]:
                prop_type = "prioritize_outreach_addition"
                action = (
                    "Propose adding patient to operational recovery outreach queue (within 50-patient weekly capacity; requires coordinator/reviewer approval)"
                )
            else:
                prop_type = "capacity_constrained_waitlist_escalation"
                action = (
                    "Weekly 50-patient capacity is full; place on urgent recovery review waitlist without silently displacing approved patients"
                )
            role = "nurse"
            assigned = "nurse1"
        elif wants_pharm and (not pharm_avail or staff.get("pharmacist_at_capacity", False)):
            reason_tag = "DEFERRED-PHARMACIST-CAPACITY" if staff.get("pharmacist_at_capacity") else "DEFERRED-PHARMACIST"
            prop_type = "deferred_pharmacist_reconciliation"
            action = (
                f"Pharmacist unavailable or at weekly patient limit ({reason_tag}, never reassign to nurse); assign nurse symptom check-in"
            )
            role = "pharmacist_deferred"
            assigned = None
        elif wants_pharm and pharm_avail:
            prop_type = "pharmacist_and_nurse_joint_review"
            action = (
                "Request pharmacist medication reconciliation alongside nurse recovery follow-up"
            )
            role = "pharmacist"
            assigned = "pharmacist1"
        elif mod_signals:
            prop_type = "nurse_recovery_checkin"
            action = "Schedule nurse follow-up call to verify activity/HR trend and device wear status"
            role = "nurse"
            assigned = "nurse1"
        else:
            prop_type = "continue_standard_monitoring"
            action = "Maintain standard post-discharge monitoring; no priority escalation required"
            role = "care_coordinator"
            assigned = "coordinator"

        # If pharmacist became unavailable even on high_signals + polypharmacy, annotate explicitly
        if high_signals and (med_count >= 8 or has_med_rec) and not pharm_avail:
            action += " [Note: Pharmacist unavailable — medication reconciliation remains DEFERRED-PHARMACIST; nurse conducts symptom & vitals check only]"

        cap_impact = {
            "weekly_capacity": cap["weekly_capacity"],
            "used_slots_before": cap["used_slots"],
            "remaining_slots_before": cap["remaining_slots"],
            "already_on_worklist": cap["already_on_worklist"],
            "already_contacted": cap["already_contacted"],
            "displaces_approved_patient": False,
            "pharmacist_available": pharm_avail,
        }

        return {
            "proposal_type": prop_type,
            "recommended_action": action,
            "recommended_role": role,
            "assigned_staff": assigned,
            "priority_indicator": priority_indicator,
            "evidence": evidence,
            "missing_info": missing_info,
            "capacity_impact": cap_impact,
        }

    def run_for_event(
        self,
        enrollment_id: str,
        trigger_event_id: str,
        trigger_reason: str = "telemetry_sync",
        planner_mode: str = "deterministic",
        max_retries: int = 2,
    ) -> dict[str, Any]:
        """Execute bounded, idempotent, tool-audited orchestration for a monitoring event."""
        enrollment = self.ws.get_enrollment(enrollment_id)
        now = self._now()

        # Duplicate event prevention
        with self.app_service.db._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM agent_tasks WHERE enrollment_id = ? AND trigger_event_id = ?",
                (enrollment_id, trigger_event_id),
            ).fetchone()
            if existing:
                row = dict(existing)
                row["plan"] = json.loads(row["plan_json"])
                row["tool_history"] = json.loads(row["tool_history_json"])
                row["deduplicated"] = True
                return row

            task_id = f"agt-{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO agent_tasks(
                    task_id, enrollment_id, entity_patient_id, trigger_event_id,
                    planner_mode, status, attempt_count, plan_json, tool_history_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'running', 1, '{}', '[]', ?, ?)
                """,
                (task_id, enrollment_id, enrollment["entity_patient_id"], trigger_event_id, planner_mode, now, now),
            )
            conn.commit()

        tool_history: list[dict[str, Any]] = []
        effective_mode = "deterministic"
        planner_note = (
            "Offline deterministic rule-based planner (no external LLM calls)."
            if planner_mode == "deterministic"
            else "Structured LLM planner unavailable offline — safely fell back to deterministic typed-tool planner."
        )

        def call_tool(name: str, fn: Callable[[], Any]) -> Any:
            t0 = self._now()
            last_err: Exception | None = None
            for attempt in range(1, max_retries + 2):
                try:
                    res = fn()
                    summary = (
                        f"items={len(res)}"
                        if isinstance(res, list)
                        else f"keys={list(res.keys())[:5]}"
                        if isinstance(res, dict)
                        else str(res)[:80]
                    )
                    tool_history.append(
                        {"tool": name, "attempt": attempt, "status": "ok", "ts": t0, "output_summary": summary}
                    )
                    return res
                except Exception as exc:  # noqa: BLE001
                    last_err = exc
                    tool_history.append(
                        {"tool": name, "attempt": attempt, "status": "retry_error", "ts": t0, "error": str(exc)}
                    )
            assert last_err is not None
            raise last_err

        try:
            encounter_id = enrollment["encounter_id"]
            ctx = call_tool("get_patient_discharge_context", lambda: self.tool_get_patient_discharge_context(encounter_id))
            pred = call_tool("get_frozen_catboost_prediction", lambda: self.tool_get_frozen_catboost_prediction(encounter_id))
            _expl = call_tool("get_patient_explanations", lambda: self.tool_get_patient_explanations(encounter_id))
            measurements = call_tool("get_recent_wearable_measurements", lambda: self.tool_get_recent_wearable_measurements(enrollment_id))
            checkins = self.ws.list_checkins(enrollment_id)
            devices = self.ws.list_devices(enrollment_id)
            _cov = call_tool("assess_data_coverage_and_quality", lambda: self.tool_assess_data_coverage_and_quality(measurements, checkins, devices))
            analytics = call_tool("analyze_recovery_trends", lambda: self.tool_analyze_recovery_trends(measurements, checkins, devices))
            interventions = call_tool("get_previous_interventions", lambda: self.tool_get_previous_interventions(encounter_id))
            staff = call_tool("check_available_staff", lambda: self.tool_check_available_staff(enrollment["discharge_week_start"]))
            cap = call_tool(
                "check_weekly_outreach_capacity",
                lambda: self.tool_check_weekly_outreach_capacity(enrollment["discharge_week_start"], enrollment["entity_patient_id"]),
            )

            proposal_spec = self._build_proposal(ctx, pred, analytics, interventions, staff, cap)
            created_prop = call_tool(
                "create_proposed_care_review_task",
                lambda: self.tool_create_proposed_care_review_task(task_id, enrollment, proposal_spec),
            )
            full_rec = self.app_service.get_patient_detail(encounter_id)
            rep_ids = call_tool(
                "generate_recovery_report",
                lambda: self.tool_generate_recovery_report(enrollment, full_rec, analytics, interventions, [created_prop], window_type="weekly"),
            )

            needs_approval = proposal_spec["proposal_type"] != "continue_standard_monitoring"
            if needs_approval:
                call_tool(
                    "request_human_approval",
                    lambda: self.tool_request_human_approval(task_id, created_prop["proposal_id"], proposal_spec["recommended_action"]),
                )
                final_status = "awaiting_approval"
            else:
                final_status = "completed"

            call_tool(
                "record_action_outcome",
                lambda: self.tool_record_action_outcome(
                    actor="hc03_agent_orchestrator",
                    actor_role="system_agent",
                    action="AGENT_TASK_PLANNED",
                    target_type="agent_task",
                    target_id=task_id,
                    prev_state="running",
                    new_state=final_status,
                    reason=f"trigger={trigger_reason}; proposal={proposal_spec['proposal_type']}",
                ),
            )

            plan_obj = {
                "trigger_reason": trigger_reason,
                "planner_mode_requested": planner_mode,
                "planner_mode_effective": effective_mode,
                "planner_note": planner_note,
                "recovery_status": analytics["recovery_status"],
                "proposal_id": created_prop["proposal_id"],
                "proposal_type": proposal_spec["proposal_type"],
                "recommended_role": proposal_spec["recommended_role"],
                "priority_indicator": proposal_spec["priority_indicator"],
                "reports": rep_ids,
            }

            with self.app_service.db._connect() as conn:
                conn.execute(
                    """
                    UPDATE agent_tasks
                    SET planner_mode = ?, status = ?, plan_json = ?, tool_history_json = ?, updated_at = ?
                    WHERE task_id = ?
                    """,
                    (effective_mode, final_status, json.dumps(plan_obj), json.dumps(tool_history), self._now(), task_id),
                )
                conn.execute(
                    "UPDATE monitoring_events SET processed_by_agent = 1 WHERE event_id = ?",
                    (trigger_event_id,),
                )
                conn.commit()

            return {
                "task_id": task_id,
                "enrollment_id": enrollment_id,
                "entity_patient_id": enrollment["entity_patient_id"],
                "trigger_event_id": trigger_event_id,
                "planner_mode": effective_mode,
                "status": final_status,
                "plan": plan_obj,
                "tool_history": tool_history,
                "proposal": created_prop,
                "deduplicated": False,
            }
        except Exception as exc:  # noqa: BLE001
            with self.app_service.db._connect() as conn:
                conn.execute(
                    """
                    UPDATE agent_tasks
                    SET status = 'failed', error_message = ?, tool_history_json = ?, updated_at = ?
                    WHERE task_id = ?
                    """,
                    (str(exc), json.dumps(tool_history), self._now(), task_id),
                )
                conn.commit()
            raise

    def replan_for_environment_change(self, reason: str, actor: str, actor_role: str) -> list[dict[str, Any]]:
        """Re-evaluate pending proposals and awaiting agent tasks when staff availability or capacity changes."""
        replanned_results: list[dict[str, Any]] = []
        with self.app_service.db._connect() as conn:
            pending_props = conn.execute(
                "SELECT * FROM proposed_care_changes WHERE status = 'pending_review' ORDER BY created_at DESC"
            ).fetchall()

        seen_enrollments: set[str] = set()
        for p_row in pending_props:
            p = dict(p_row)
            enr_id = str(p["enrollment_id"])
            if enr_id in seen_enrollments:
                continue
            seen_enrollments.add(enr_id)

            enrollment = self.ws.get_enrollment(enr_id)
            staff = self.tool_check_available_staff(enrollment["discharge_week_start"])
            cap = self.tool_check_weekly_outreach_capacity(enrollment["discharge_week_start"], enrollment["entity_patient_id"])
            ctx = self.tool_get_patient_discharge_context(enrollment["encounter_id"])
            pred = self.tool_get_frozen_catboost_prediction(enrollment["encounter_id"])
            measurements = self.tool_get_recent_wearable_measurements(enr_id)
            checkins = self.ws.list_checkins(enr_id)
            devices = self.ws.list_devices(enr_id)
            analytics = analyze_longitudinal_recovery(measurements, checkins, devices)
            interventions = self.tool_get_previous_interventions(enrollment["encounter_id"])
            new_spec = self._build_proposal(ctx, pred, analytics, interventions, staff, cap)

            # Check whether existing proposal is invalidated by staff/capacity change
            needs_replan = (
                new_spec["proposal_type"] != p["proposal_type"]
                or new_spec["recommended_role"] != p["recommended_role"]
                or new_spec["recommended_action"] != p["recommended_action"]
            )
            if not needs_replan:
                continue

            now = self._now()
            new_prop_id = f"prop-{uuid.uuid4().hex[:10]}"
            old_task_id = str(p["task_id"])
            with self.app_service.db._connect() as conn:
                conn.execute(
                    "UPDATE proposed_care_changes SET status = 'superseded', review_note = ? WHERE proposal_id = ?",
                    (f"Superseded by agent replanning: {reason}", p["proposal_id"]),
                )
                conn.execute(
                    """
                    INSERT INTO proposed_care_changes(
                        proposal_id, task_id, enrollment_id, entity_patient_id, discharge_week_start,
                        proposal_type, recommended_action, recommended_role, assigned_staff,
                        priority_indicator, priority_label, evidence_json, missing_info_json,
                        capacity_impact_json, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', ?)
                    """,
                    (
                        new_prop_id,
                        old_task_id,
                        enr_id,
                        enrollment["entity_patient_id"],
                        enrollment["discharge_week_start"],
                        new_spec["proposal_type"],
                        new_spec["recommended_action"],
                        new_spec["recommended_role"],
                        new_spec.get("assigned_staff"),
                        float(new_spec["priority_indicator"]),
                        PRIORITY_INDICATOR_LABEL,
                        json.dumps(new_spec["evidence"]),
                        json.dumps(new_spec["missing_info"]),
                        json.dumps(new_spec["capacity_impact"]),
                        now,
                    ),
                )
                task_row = conn.execute("SELECT tool_history_json, plan_json FROM agent_tasks WHERE task_id = ?", (old_task_id,)).fetchone()
                hist = json.loads(task_row["tool_history_json"]) if task_row else []
                plan_obj = json.loads(task_row["plan_json"]) if task_row else {}
                hist.append(
                    {
                        "tool": "replan_for_environment_change",
                        "status": "replanned",
                        "ts": now,
                        "reason": reason,
                        "old_proposal_id": p["proposal_id"],
                        "new_proposal_id": new_prop_id,
                        "new_proposal_type": new_spec["proposal_type"],
                        "new_role": new_spec["recommended_role"],
                    }
                )
                plan_obj["replanned_from_proposal_id"] = p["proposal_id"]
                plan_obj["proposal_id"] = new_prop_id
                plan_obj["proposal_type"] = new_spec["proposal_type"]
                plan_obj["recommended_role"] = new_spec["recommended_role"]
                conn.execute(
                    """
                    UPDATE agent_tasks
                    SET status = 'replanned', attempt_count = attempt_count + 1,
                        plan_json = ?, tool_history_json = ?, updated_at = ?
                    WHERE task_id = ?
                    """,
                    (json.dumps(plan_obj), json.dumps(hist), now, old_task_id),
                )
                conn.commit()

            self.tool_record_action_outcome(
                actor=actor,
                actor_role=actor_role,
                action="AGENT_REPLANNED",
                target_type="agent_task",
                target_id=old_task_id,
                prev_state=p["proposal_type"],
                new_state=new_spec["proposal_type"],
                reason=reason,
            )
            replanned_results.append(
                {
                    "task_id": old_task_id,
                    "enrollment_id": enr_id,
                    "superseded_proposal_id": p["proposal_id"],
                    "new_proposal_id": new_prop_id,
                    "new_proposal_type": new_spec["proposal_type"],
                    "new_recommended_role": new_spec["recommended_role"],
                    "new_recommended_action": new_spec["recommended_action"],
                }
            )
        return replanned_results
