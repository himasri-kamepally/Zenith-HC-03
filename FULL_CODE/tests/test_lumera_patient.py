"""Exercise the Lumera patient and staff contracts on an isolated synthetic encounter."""

import os
from datetime import date, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app


def test_lumera_patient_recovery_round_trip(tmp_path):
    today = date.today()
    with TestClient(create_app(db_path=tmp_path / "lumera.db")) as client:
        def login(user, password):
            response = client.post("/api/v1/auth/login", json={"username": user, "password": password})
            response.raise_for_status()
            return {"Authorization": f"Bearer {response.json()['access_token']}"}

        staff = login("coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        reviewer = login("reviewer", os.environ["H3_STAFF_PASSWORD_REVIEWER"])
        registered = client.post("/api/v1/onboarding/register", headers=staff, json={
            "encounter_id": "LUMERA-SYNTH-TEST",
            "patient_id": "LUMERA-SYNTH-PATIENT",
            "admit_date": str(today - timedelta(days=8)),
            "discharge_date": str(today - timedelta(days=6)),
            "age": 55, "sex": "Female", "department": "General Medicine",
            "primary_dx_code": "I10", "discharge_disposition": "Home",
            "n_discharge_medications": 1, "followup_scheduled": "Yes",
        })
        assert registered.status_code == 200, registered.text
        detail_route = "/api/v1/patients/LUMERA-SYNTH-TEST"
        original = client.get(detail_route, headers=staff).json()["model_predictions"]

        def invitation():
            result = client.post("/api/v1/wearables/enrollments/generate-code", headers=staff, json={
                "encounter_id": "LUMERA-SYNTH-TEST",
            })
            result.raise_for_status()
            return result.json()

        invite = invitation()
        enrollment_id = invite["enrollment_id"]
        route = f"/api/v1/wearables/enrollments/{enrollment_id}"
        plan = {
            "patient_name": "Sarah Demo", "care_team": "General Medicine",
            "hospital_phone": "555 0100", "items": [
                {"id": "follow-up", "kind": "appointment", "title": "Follow-up appointment"},
                {"id": "daily-task", "kind": "task", "title": "Review your discharge sheet", "daily": True},
                {"id": "hospital-msg", "kind": "message", "title": "Welcome from the care team"},
            ],
        }
        assert client.put(f"{route}/patient-care", headers=staff, json=plan).status_code == 403
        published = client.put(f"{route}/patient-care", headers=reviewer, json=plan)
        assert published.status_code == 200, published.text

        def redeem(code):
            result = client.post("/api/v1/patient/enroll", json={
                "enrollment_code": code, "consent_accepted": True,
                "sharing_preferences": {"checkins": True, "heart_rate": False, "steps": False, "spo2": False},
            })
            result.raise_for_status()
            return {"Authorization": f"Bearer {result.json()['patient_token']}"}

        patient = redeem(invite["enrollment_code"])
        assert client.get(f"{route}/patient-care", headers=patient).status_code == 403
        form = {
            "client_submission_id": str(uuid4()), "feeling_score": 4,
            "recorded_on": str(today - timedelta(days=1)), "energy": "moderate",
            "discomfort": "mild", "sleep_quality": "fair", "medication_status": "not_applicable",
            "notes": "Synthetic history entry",
        }
        sent = client.post("/api/v1/patient/checkins", headers=patient, json=form)
        assert sent.status_code == 200, sent.text
        replay = client.post("/api/v1/patient/checkins", headers=patient, json=form)
        assert replay.json()["checkin_id"] == sent.json()["checkin_id"]
        response = client.put("/api/v1/patient/care-items/daily-task/response", headers=patient, json={
            "response_date": str(today), "response": "done",
        })
        assert response.status_code == 200, response.text
        assert client.put("/api/v1/patient/care-items/daily-task/response", headers=patient, json={
            "response_date": str(today), "response": "taken",
        }).status_code == 400

        request_id = str(uuid4())
        for _ in range(2):
            response = client.post("/api/v1/patient/contact-requests", headers=patient, json={
                "request_id": request_id, "kind": "callback", "message": "Synthetic callback request",
            })
            assert response.status_code == 200, response.text
        responses = client.get(f"{route}/patient-care", headers=staff).json()
        assert len(responses["contact_requests"]) == 1
        assert client.patch(f"{route}/contact-requests/{request_id}", headers=staff, json={
            "status": "in_review",
        }).status_code == 200

        dashboard = client.get("/api/v1/patient/dashboard", headers=patient).json()
        assert dashboard["discharge_record"]["encounter_id"] == "LUMERA-SYNTH-TEST"
        assert dashboard["care_plan"]["patient_name"] == "Sarah Demo"
        assert dashboard["care_responses"][0]["response"] == "done"
        assert dashboard["contact_requests"][0]["status"] == "in_review"
        assert len(dashboard["patient_checkins"]) == 1
        assert dashboard["patient_checkins"][0]["energy"] == "moderate"
        assert dashboard["patient_checkins"][0]["recorded_on"] == str(today - timedelta(days=1))
        assert dashboard["daily_report"]["window_type"] == "daily"
        assert dashboard["weekly_report"]["window_type"] == "weekly"
        assert "patient_token_jti" not in dashboard["enrollment"]
        assert dashboard["measurement_history"] == []

        refreshed = invitation()
        assert refreshed["enrollment_id"] == enrollment_id
        renewed = redeem(refreshed["enrollment_code"])
        assert client.get("/api/v1/patient/dashboard", headers=patient).status_code == 401
        assert client.get("/api/v1/patient/dashboard", headers=renewed).json()["care_plan"]["patient_name"] == "Sarah Demo"
        final = client.get(detail_route, headers=staff).json()["model_predictions"]
        assert final == original
