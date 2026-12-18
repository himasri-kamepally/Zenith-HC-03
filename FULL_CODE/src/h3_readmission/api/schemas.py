"""Pydantic v2 request and response schemas for HC-03 API v1."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field("", max_length=512)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    display_name: str
    role: str
    permissions: list[str]
    auth_notice: str = "Prototype local authentication only; not a clinically certified production security system."


class SingleEncounterInput(BaseModel):
    encounter_id: str = "SYNTH-001"
    patient_id: str = "UHID-SYNTH-001"
    admit_date: str
    discharge_date: str
    age: int = Field(..., ge=18, le=120)
    sex: str
    payer_type: str
    admission_type: str
    department: str
    primary_dx_code: str
    primary_dx_desc: str | None = None
    secondary_dx_codes: str | None = None
    n_secondary_dx: int = Field(0, ge=0)
    procedures: str | None = None
    length_of_stay_days: int = Field(..., ge=1)
    prior_admissions_6m: int = Field(0, ge=0)
    prior_admissions_12m: int = Field(0, ge=0)
    prior_ed_visits_12m: int = Field(0, ge=0)
    days_since_last_discharge: float | None = Field(None, ge=0)
    discharge_disposition: str
    n_discharge_medications: int = Field(0, ge=0)
    followup_scheduled: str | None = None
    hb_g_dl: float | None = None
    creatinine_mg_dl: float | None = None
    sodium_mmol_l: float | None = None
    potassium_mmol_l: float | None = None
    albumin_g_dl: float | None = None
    hba1c_pct: float | None = None
    wbc_10e9_l: float | None = None

    @field_validator("admit_date", "discharge_date")
    @classmethod
    def _validate_iso_date(cls, v: str) -> str:
        try:
            date.fromisoformat(str(v).strip())
        except ValueError as exc:
            raise ValueError(f"Invalid ISO date '{v}'; expected YYYY-MM-DD.") from exc
        return str(v).strip()


class WorklistGenerateRequest(BaseModel):
    discharge_week_start: str
    capacity: int = Field(50, ge=1, le=500)
    waitlist_size: int = Field(15, ge=0, le=100)
    mode: str = Field("operational", pattern="^(operational|official)$")
    forced_entity_ids: dict[str, str] = Field(default_factory=dict)
    excluded_entity_ids: dict[str, str] = Field(default_factory=dict)


class WorklistApproveRequest(BaseModel):
    note: str = "Approved for Monday morning outreach"


class InterventionActionRequest(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|assign|reassign|defer|contact_attempted|contact_completed|contact_unsuccessful|follow_up_arranged|escalate|complete|close)$")
    assigned_staff: str | None = None
    reason: str | None = None
    note: str = ""


class WorkflowTransitionRequest(BaseModel):
    to_status: str
    note: str = ""
    assigned_staff: str | None = None
    override_reason: str | None = None
    recommendation_approved: bool | None = None


class StaffAvailabilityRequest(BaseModel):
    available: bool
    count: int | None = Field(None, ge=0, le=20)
    max_weekly_tasks_assumption: int | None = Field(None, ge=1, le=200)


class ImpactSimulationRequest(BaseModel):
    discharge_week_start: str | None = None
    capacity: int = Field(50, ge=1, le=500)
    scenario: str = Field("moderate", pattern="^(conservative|moderate|optimistic|custom)$")
    contact_success_prob: float | None = Field(None, gt=0.0, le=1.0)
    relative_risk_reduction: float | None = Field(None, gt=0.0, le=1.0)


class ConfigUpdateRequest(BaseModel):
    default_weekly_capacity: int | None = Field(None, ge=1, le=500)
    reserve_waitlist_size: int | None = Field(None, ge=0, le=100)
    pharmacist_available: bool | None = None
    nurse_count: int | None = Field(None, ge=1, le=20)
    nurse_max_weekly_patients: int | None = Field(None, ge=1, le=200)
    pharmacist_max_weekly_patients: int | None = Field(None, ge=1, le=200)
    enforce_staff_workload_limits: bool | None = None
    preview_only: bool = False
    reason: str = "Configuration update"


class DemoResetRequest(BaseModel):
    confirm: bool
    confirmation_phrase: str


class SinglePatientRegisterRequest(BaseModel):
    encounter_id: str | None = None
    patient_id: str | None = None
    admit_date: str
    discharge_date: str
    age: int = Field(..., ge=18, le=120)
    sex: str
    payer_type: str = "Self-pay"
    admission_type: str = "Emergency"
    department: str
    primary_dx_code: str
    primary_dx_desc: str | None = None
    secondary_dx_codes: str | None = None
    n_secondary_dx: int | None = Field(None, ge=0)
    procedures: str | None = None
    length_of_stay_days: int | None = Field(None, ge=1)
    prior_admissions_6m: int = Field(0, ge=0)
    prior_admissions_12m: int | None = Field(None, ge=0)
    prior_ed_visits_12m: int = Field(0, ge=0)
    days_since_last_discharge: float | None = Field(None, ge=0)
    discharge_disposition: str
    n_discharge_medications: int = Field(0, ge=0)
    followup_scheduled: str | None = None
    hb_g_dl: float | None = None
    creatinine_mg_dl: float | None = None
    sodium_mmol_l: float | None = None
    potassium_mmol_l: float | None = None
    albumin_g_dl: float | None = None
    hba1c_pct: float | None = None
    wbc_10e9_l: float | None = None
    enroll_for_recovery: bool = False

    @field_validator("admit_date", "discharge_date")
    @classmethod
    def _validate_iso_date(cls, v: str) -> str:
        try:
            date.fromisoformat(str(v).strip())
        except ValueError as exc:
            raise ValueError(f"Invalid ISO date '{v}'; expected YYYY-MM-DD.") from exc
        return str(v).strip()


class HospitalApiDischargesRequest(BaseModel):
    source_system: str = "external_his"
    column_mapping: dict[str, str | None] | None = None
    records: list[dict[str, object]] = Field(..., min_length=1, max_length=2000)


class PdfConfirmRequest(BaseModel):
    draft_id: str = Field(..., min_length=4, max_length=64)
    confirm: bool
    fields: SinglePatientRegisterRequest
    resolved_conflicts: dict[str, Any] = Field(default_factory=dict)
    enroll_for_recovery: bool = False
    note: str = Field("", max_length=500)


class EnrollmentRevokeRequest(BaseModel):
    reason: str = Field("Revoked by authorized hospital staff", min_length=2, max_length=300)


class EnrollmentRegenerateRequest(BaseModel):
    ttl_minutes: int = Field(60, ge=5, le=10080)


class PostDischargeOutcomeRequest(BaseModel):
    arrival_status: Literal["expected_followup", "arrived_clinic", "readmitted_unplanned", "completed_home"] = "expected_followup"
    reporting_status: Literal["reporting_active", "manual_checkin", "silent_nonreporting"] = "manual_checkin"
    symptom_trajectory: Literal["improving", "stable", "worsening"] = "stable"
    surgical_complication_flag: bool = False
    observed_readmitted_30d: Literal[0, 1] | None = None
    clinical_notes: str = Field("", max_length=800)


class ShadowRetrainRequest(BaseModel):
    max_base_rows: int = Field(1200, ge=200, le=5000)
    plus_one_weight: float = Field(3.0, ge=1.0, le=10.0)
    reason: str = Field("Incorporate post-prediction +1 clinical outcomes for next-cohort shadow model", max_length=400)
