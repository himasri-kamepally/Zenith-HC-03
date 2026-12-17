"""FastAPI v1 routes for wearable patient enrollment, telemetry sync, recovery intelligence, and agentic orchestration."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from h3_readmission.api.auth import require_permission
from h3_readmission.wearables.auth_patient import get_current_patient
from h3_readmission.wearables.schemas import (
    AgentTriggerRequest,
    ConsentUpdateRequest,
    DeviceRegisterRequest,
    DeviceStatusUpdateRequest,
    EnrollmentCodeRequest,
    PatientCheckinRequest,
    PatientEnrollRequest,
    ProposalReviewRequest,
    RecoveryScenarioLoadRequest,
    TelemetryBatchRequest,
)
from h3_readmission.wearables.service import WearableCareService


def build_wearable_router(get_svc) -> APIRouter:
    router = APIRouter()

    def get_ws(svc=Depends(get_svc)) -> WearableCareService:
        if not hasattr(svc, "wearable_service") or svc.wearable_service is None:
            svc.wearable_service = WearableCareService(svc)
        return svc.wearable_service

    # ---------------------------- Patient Enrollment & Portal (Patient-Scoped) ----------------------------
    @router.post("/api/v1/patient/enroll", tags=["Patient Wearable App"])
    def patient_enroll(body: PatientEnrollRequest, ws: WearableCareService = Depends(get_ws)) -> dict[str, Any]:
        return ws.redeem_enrollment_code(
            enrollment_code=body.enrollment_code,
            consent_accepted=body.consent_accepted,
            sharing_preferences=body.sharing_preferences,
        )

    @router.get("/api/v1/patient/dashboard", tags=["Patient Wearable App"])
    def patient_dashboard(
        patient: dict = Depends(get_current_patient),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.get_patient_portal_dashboard(patient["enrollment_id"])

    @router.patch("/api/v1/patient/consent", tags=["Patient Wearable App"])
    def patient_update_consent(
        body: ConsentUpdateRequest,
        patient: dict = Depends(get_current_patient),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.update_consent_or_status(
            enrollment_id=patient["enrollment_id"],
            consent_granted=body.consent_granted,
            sharing_preferences=body.sharing_preferences,
            monitoring_status=body.monitoring_status,
            actor=patient["sub"],
            actor_role="patient",
        )

    @router.post("/api/v1/patient/devices", tags=["Patient Wearable App"])
    def patient_register_device(
        body: DeviceRegisterRequest,
        patient: dict = Depends(get_current_patient),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.register_device(
            enrollment_id=patient["enrollment_id"],
            adapter_type=body.adapter_type,
            device_name=body.device_name,
            device_identifier=body.device_identifier,
            firmware_version=body.firmware_version,
            capabilities=body.capabilities,
            provenance=body.provenance,
            battery_pct=body.battery_pct,
            connection_state=body.connection_state,
            actor=patient["sub"],
        )

    @router.patch("/api/v1/patient/devices/{device_id}/status", tags=["Patient Wearable App"])
    def patient_update_device_status(
        device_id: str,
        body: DeviceStatusUpdateRequest,
        patient: dict = Depends(get_current_patient),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        if body.connection_state == "revoked":
            return ws.revoke_device(patient["enrollment_id"], device_id, patient["sub"], "patient")
        try:
            return ws.update_device_status(
                enrollment_id=patient["enrollment_id"],
                device_id=device_id,
                connection_state=body.connection_state,
                battery_pct=body.battery_pct,
                actor=patient["sub"],
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    @router.post("/api/v1/patient/devices/{device_id}/revoke", tags=["Patient Wearable App"])
    def patient_revoke_device(
        device_id: str,
        patient: dict = Depends(get_current_patient),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.revoke_device(patient["enrollment_id"], device_id, patient["sub"], "patient")

    @router.post("/api/v1/patient/telemetry/batch", tags=["Patient Wearable App"])
    def patient_ingest_telemetry(
        body: TelemetryBatchRequest,
        patient: dict = Depends(get_current_patient),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.ingest_telemetry_batch(
            enrollment_id=patient["enrollment_id"],
            device_id=body.device_id,
            source_adapter=body.source_adapter,
            provenance=body.provenance,
            measurements=[m.model_dump() for m in body.measurements],
            battery_pct=body.battery_pct,
            connection_state=body.connection_state,
            actor=patient["sub"],
            trigger_agent=True,
        )

    @router.post("/api/v1/patient/checkins", tags=["Patient Wearable App"])
    def patient_submit_checkin(
        body: PatientCheckinRequest,
        patient: dict = Depends(get_current_patient),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.submit_checkin(
            enrollment_id=patient["enrollment_id"],
            feeling_score=body.feeling_score,
            symptoms=body.symptoms,
            medication_taken=body.medication_taken,
            callback_requested=body.callback_requested,
            callback_reason=body.callback_reason,
            notes=body.notes,
            provenance="patient_reported",
            trigger_agent=True,
        )

    # ---------------------------- Hospital Staff Wearable & Agent Endpoints ----------------------------
    @router.post("/api/v1/wearables/enrollments/generate-code", tags=["Wearables & Recovery"])
    def hospital_generate_enrollment_code(
        body: EnrollmentCodeRequest,
        user: dict = Depends(require_permission("workflow:write")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.generate_enrollment_code_for_encounter(
            encounter_id=body.encounter_id,
            actor=user["sub"],
            actor_role=user["role"],
            ttl_minutes=body.ttl_minutes,
        )

    @router.get("/api/v1/wearables/overview", tags=["Wearables & Recovery"])
    def hospital_wearables_overview(
        week: str | None = Query(None),
        _: dict = Depends(require_permission("read")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.get_hospital_monitoring_overview(discharge_week_start=week)

    @router.post("/api/v1/wearables/scenarios/load", tags=["Wearables & Recovery"])
    def hospital_load_synthetic_scenario(
        body: RecoveryScenarioLoadRequest,
        user: dict = Depends(require_permission("workflow:write")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.load_synthetic_scenario(
            enrollment_id=body.enrollment_id,
            scenario_name=body.scenario_name,
            days=body.days,
            replace_existing_synthetic=body.replace_existing_synthetic,
            actor=user["sub"],
            actor_role=user["role"],
        )

    @router.get("/api/v1/wearables/priority-queue", tags=["Wearables & Recovery"])
    def hospital_recovery_priority_queue(
        week: str = Query(...),
        _: dict = Depends(require_permission("read")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.get_recovery_operational_queue(discharge_week_start=week)

    @router.get("/api/v1/wearables/agent/activity", tags=["Agentic Care Coordination"])
    def hospital_agent_activity(
        limit: int = Query(50, ge=1, le=200),
        _: dict = Depends(require_permission("read")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.list_agent_activity(limit=limit)

    @router.post("/api/v1/wearables/agent/trigger", tags=["Agentic Care Coordination"])
    def hospital_agent_trigger(
        body: AgentTriggerRequest,
        user: dict = Depends(require_permission("workflow:write")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        import uuid

        evt_id = f"evt-manual-{uuid.uuid4().hex[:10]}"
        return ws.orchestrator.run_for_event(
            enrollment_id=body.enrollment_id,
            trigger_event_id=evt_id,
            trigger_reason=f"{body.trigger_reason} (by {user['sub']})",
            planner_mode=body.planner_mode,
        )

    @router.post("/api/v1/wearables/proposals/{proposal_id}/review", tags=["Agentic Care Coordination"])
    def hospital_review_proposal(
        proposal_id: str,
        body: ProposalReviewRequest,
        user: dict = Depends(require_permission("intervention:approve")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.review_proposal(
            proposal_id=proposal_id,
            decision=body.decision,
            note=body.note,
            assigned_staff=body.assigned_staff,
            apply_to_worklist=body.apply_to_worklist,
            actor=user["sub"],
            actor_role=user["role"],
        )

    @router.post("/api/v1/wearables/diagnostics/purge", tags=["Wearables & Recovery"])
    def hospital_purge_hardware_diagnostics(
        user: dict = Depends(require_permission("config:write")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.purge_hardware_diagnostics(actor=user["sub"], actor_role=user["role"])

    @router.get("/api/v1/wearables/diagnostics", tags=["Wearables & Recovery"])
    def hospital_hardware_diagnostics(
        _: dict = Depends(require_permission("read")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.get_hardware_diagnostics_overview()

    return router
