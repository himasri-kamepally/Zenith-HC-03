"""Pydantic v2 schemas for wearable enrollment, telemetry sync, recovery intelligence, and agentic coordination."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from typing import Any, Literal

from pydantic import BaseModel, Field


ProvenanceType = Literal["hardware_test", "synthetic", "patient_reported"]
AdapterType = Literal["moyoung_ble", "standard_ble_sig", "health_connect", "synthetic_telemetry", "apple_healthkit_stub"]


class EnrollmentCodeRequest(BaseModel):
    encounter_id: str = Field(..., min_length=1, max_length=64)
    ttl_minutes: int = Field(60, ge=5, le=10080)


class PatientEnrollRequest(BaseModel):
    enrollment_code: str = Field(..., min_length=6, max_length=32)
    consent_accepted: bool
    sharing_preferences: dict[str, bool] = Field(
        default_factory=lambda: {
            "heart_rate": True,
            "spo2": True,
            "steps": True,
            "sleep": True,
            "checkins": True,
        }
    )
    device_name: str | None = None


class ConsentUpdateRequest(BaseModel):
    consent_granted: bool
    sharing_preferences: dict[str, bool] = Field(default_factory=dict)
    monitoring_status: Literal["active", "paused", "terminated"] | None = None


class DeviceRegisterRequest(BaseModel):
    adapter_type: AdapterType
    device_name: str = Field(..., min_length=1, max_length=120)
    device_identifier: str = Field(..., min_length=1, max_length=120)
    firmware_version: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    provenance: Literal["hardware_test", "synthetic"] = "hardware_test"
    battery_pct: int | None = Field(None, ge=0, le=100)
    connection_state: Literal["connected", "disconnected", "syncing", "paused"] = "connected"


class DeviceStatusUpdateRequest(BaseModel):
    connection_state: Literal["connected", "disconnected", "syncing", "paused", "revoked"] | None = None
    battery_pct: int | None = Field(None, ge=0, le=100)


class TelemetryMeasurementIn(BaseModel):
    source_adapter: AdapterType
    measurement_type: Literal[
        "heart_rate",
        "resting_heart_rate",
        "spo2",
        "steps",
        "distance_m",
        "sleep_duration_min",
        "battery_pct",
    ]
    value_num: float | None = None
    value_text: str | None = None
    unit: str = Field(..., min_length=1, max_length=32)
    measured_at: str = Field(..., min_length=10, max_length=40)
    quality_status: Literal["good", "fair", "low_confidence", "sensor_error", "unknown"] = "unknown"
    source_record_id: str = Field(..., min_length=1, max_length=128)
    provenance: Literal["hardware_test", "synthetic"] = "synthetic"
    metadata: dict[str, Any] = Field(default_factory=dict)


class TelemetryBatchRequest(BaseModel):
    device_id: str = Field(..., min_length=1, max_length=64)
    source_adapter: AdapterType
    provenance: Literal["hardware_test", "synthetic"] = "synthetic"
    battery_pct: int | None = Field(None, ge=0, le=100)
    connection_state: Literal["connected", "disconnected", "syncing", "paused"] = "connected"
    measurements: list[TelemetryMeasurementIn] = Field(..., max_length=2000)


class PatientCheckinRequest(BaseModel):
    feeling_score: int = Field(..., ge=1, le=5)
    symptoms: list[str] = Field(default_factory=list)
    medication_taken: bool = True
    callback_requested: bool = False
    callback_reason: str | None = Field(None, max_length=300)
    notes: str = Field("", max_length=600)
    client_submission_id: UUID | None = None
    recorded_on: date | None = None
    energy: Literal["low", "moderate", "high"] | None = None
    discomfort: Literal["none", "mild", "moderate", "severe"] | None = None
    sleep_quality: Literal["poor", "fair", "good"] | None = None
    medication_status: Literal["taken", "missed", "not_applicable"] | None = None


class CarePlanItem(BaseModel):
    id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    kind: Literal["instruction", "task", "medication", "appointment", "message"]
    title: str = Field(..., min_length=1, max_length=120)
    instructions: str = Field("", max_length=1200)
    schedule: str = Field("", max_length=240)
    scheduled_at: datetime | None = None
    daily: bool = False


class PatientCarePlan(BaseModel):
    patient_name: str = Field("", max_length=100)
    care_team: str = Field("", max_length=160)
    hospital_phone: str = Field("", pattern=r"^[+0-9(). -]{0,32}$")
    items: list[CarePlanItem] = Field(default_factory=list, max_length=100)


class PatientCareResponse(BaseModel):
    response: Literal["done", "taken", "missed"]
    response_date: date


class PatientContactRequest(BaseModel):
    request_id: UUID
    kind: Literal["callback", "concern"]
    message: str = Field("", max_length=600)


class PatientContactStatus(BaseModel):
    status: Literal["received", "in_review", "resolved"]


class RecoveryScenarioLoadRequest(BaseModel):
    enrollment_id: str = Field(..., min_length=1, max_length=64)
    scenario_name: Literal["stable_recovery", "cardiorespiratory_drift"] = "cardiorespiratory_drift"
    days: int = Field(7, ge=3, le=14)
    replace_existing_synthetic: bool = True


class AgentTriggerRequest(BaseModel):
    enrollment_id: str = Field(..., min_length=1, max_length=64)
    trigger_reason: str = Field("manual_review", min_length=2, max_length=120)
    planner_mode: Literal["deterministic", "llm_structured"] = "deterministic"


class ProposalReviewRequest(BaseModel):
    decision: Literal["approved", "rejected", "deferred"]
    note: str = Field("", max_length=500)
    assigned_staff: str | None = None
    apply_to_worklist: bool = False
