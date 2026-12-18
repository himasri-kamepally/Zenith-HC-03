"""FastAPI v1 routes for wearable patient enrollment, telemetry sync, recovery intelligence, and agentic orchestration."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from h3_readmission.api.auth import ROLE_PERMISSIONS, get_current_user, require_permission
from h3_readmission.api.schemas import EnrollmentRegenerateRequest, EnrollmentRevokeRequest
from h3_readmission.wearables.auth_patient import get_current_patient
from h3_readmission.wearables.schemas import (
    AgentTriggerRequest,
    ConsentUpdateRequest,
    DeviceRegisterRequest,
    DeviceStatusUpdateRequest,
    EnrollmentCodeRequest,
    PatientCarePlan,
    PatientCareResponse,
    PatientCheckinRequest,
    PatientContactRequest,
    PatientContactStatus,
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

    def current_enrollment(patient: dict = Depends(get_current_patient), ws: WearableCareService = Depends(get_ws)) -> dict:
        enrollment = ws.get_enrollment(patient["enrollment_id"])
        if enrollment["patient_token_jti"] != patient.get("jti") or enrollment["status"] in {"revoked", "terminated"}:
            raise HTTPException(status_code=401, detail="This enrollment is no longer signed in.")
        return patient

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
        patient: dict = Depends(current_enrollment),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.get_patient_portal_dashboard(patient["enrollment_id"])

    @router.patch("/api/v1/patient/consent", tags=["Patient Wearable App"])
    def patient_update_consent(
        body: ConsentUpdateRequest,
        patient: dict = Depends(current_enrollment),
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
        patient: dict = Depends(current_enrollment),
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
        patient: dict = Depends(current_enrollment),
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
        patient: dict = Depends(current_enrollment),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.revoke_device(patient["enrollment_id"], device_id, patient["sub"], "patient")

    @router.post("/api/v1/patient/telemetry/batch", tags=["Patient Wearable App"])
    def patient_ingest_telemetry(
        body: TelemetryBatchRequest,
        patient: dict = Depends(current_enrollment),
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
        patient: dict = Depends(current_enrollment),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.submit_checkin(
            enrollment_id=patient["enrollment_id"],
            feeling_score=body.feeling_score,
            symptoms=body.symptoms,
            medication_taken=(body.medication_taken if body.medication_status is None else body.medication_status == "taken"),
            callback_requested=body.callback_requested,
            callback_reason=body.callback_reason,
            notes=body.notes,
            provenance="patient_reported",
            trigger_agent=True,
            client_submission_id=str(body.client_submission_id) if body.client_submission_id else None,
            details=body.model_dump(
                mode="json", exclude_none=True,
                include={"energy", "discomfort", "sleep_quality", "recorded_on", "medication_status"},
            ),
        )

    @router.put("/api/v1/patient/care-items/{item_id}/response", tags=["Patient Wearable App"])
    def patient_care_response(
        item_id: str, body: PatientCareResponse, patient: dict = Depends(current_enrollment),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict:
        return ws.record_patient_care_response(
            patient["enrollment_id"], item_id, body.response_date.isoformat(), body.response
        )

    @router.post("/api/v1/patient/contact-requests", tags=["Patient Wearable App"])
    def patient_contact_request(
        body: PatientContactRequest, patient: dict = Depends(current_enrollment),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict:
        return ws.submit_patient_contact(patient["enrollment_id"], str(body.request_id), body.kind, body.message)

    @router.get("/api/v1/wearables/enrollments/{enrollment_id}/patient-care", tags=["Wearables & Recovery"])
    def hospital_get_patient_care(
        enrollment_id: str, _: dict = Depends(require_permission("read")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict:
        return ws.get_patient_care(enrollment_id)

    @router.put("/api/v1/wearables/enrollments/{enrollment_id}/patient-care", tags=["Wearables & Recovery"])
    def hospital_publish_patient_care(
        enrollment_id: str, body: PatientCarePlan, user: dict = Depends(require_permission("intervention:approve")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict:
        return ws.publish_patient_care_plan(enrollment_id, body.model_dump(mode="json"), user["sub"], user["role"])

    @router.patch(
        "/api/v1/wearables/enrollments/{enrollment_id}/contact-requests/{request_id}",
        tags=["Wearables & Recovery"],
    )
    def hospital_update_patient_contact(
        enrollment_id: str, request_id: str, body: PatientContactStatus,
        _: dict = Depends(require_permission("workflow:write")), ws: WearableCareService = Depends(get_ws),
    ) -> dict:
        return ws.set_patient_contact_status(enrollment_id, request_id, body.status)


    def require_any_permission(*permissions: str):
        def _dep(user: dict = Depends(get_current_user)) -> dict:
            role = user.get("role", "")
            perms = ROLE_PERMISSIONS.get(role, set())
            if not any(p in perms for p in permissions):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role '{role}' lacks required permission ({' or '.join(permissions)}).",
                )
            return user

        return _dep

    # ---------------------------- Hospital Staff Wearable & Agent Endpoints ----------------------------
    @router.post("/api/v1/wearables/enrollments/generate-code", tags=["Wearables & Recovery"])
    def hospital_generate_enrollment_code(
        body: EnrollmentCodeRequest,
        user: dict = Depends(require_any_permission("enrollment:manage", "workflow:write")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.generate_enrollment_code_for_encounter(
            encounter_id=body.encounter_id,
            actor=user["sub"],
            actor_role=user["role"],
            ttl_minutes=body.ttl_minutes,
        )

    @router.get("/api/v1/wearables/enrollments", tags=["Wearables & Recovery"])
    def hospital_list_enrollments(
        encounter_id: str | None = Query(None),
        entity_patient_id: str | None = Query(None),
        status: str | None = Query(None),
        _: dict = Depends(require_permission("read")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return {
            "items": ws.list_enrollments(
                encounter_id=encounter_id,
                entity_patient_id=entity_patient_id,
                status=status,
            )
        }

    @router.post("/api/v1/wearables/enrollments/{enrollment_id}/regenerate", tags=["Wearables & Recovery"])
    def hospital_regenerate_enrollment_code(
        enrollment_id: str,
        body: EnrollmentRegenerateRequest,
        user: dict = Depends(require_any_permission("enrollment:manage", "workflow:write")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.regenerate_enrollment_code(
            enrollment_id,
            actor=user["sub"],
            actor_role=user["role"],
            ttl_minutes=body.ttl_minutes,
        )

    @router.post("/api/v1/wearables/enrollments/{enrollment_id}/revoke", tags=["Wearables & Recovery"])
    def hospital_revoke_enrollment(
        enrollment_id: str,
        body: EnrollmentRevokeRequest,
        user: dict = Depends(require_any_permission("enrollment:manage", "workflow:write")),
        ws: WearableCareService = Depends(get_ws),
    ) -> dict[str, Any]:
        return ws.revoke_enrollment(
            enrollment_id,
            reason=body.reason,
            actor=user["sub"],
            actor_role=user["role"],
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
