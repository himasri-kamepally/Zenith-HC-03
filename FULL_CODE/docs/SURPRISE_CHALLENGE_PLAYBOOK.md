# Surprise Challenge Playbook — ZENITH'26 HC-03

| Surprise Requirement | Primary Module(s) | API / UI Touchpoints | Verification Command |
|---|---|---|---|
| Weekly capacity changed (e.g. 35 or 75) | `FULL_CODE/configs/cds_config.yaml`, `prioritization.py` | `POST /api/v1/config/update`, `CallListPage.tsx` | `pytest FULL_CODE/tests/test_phase6.py` |
| Staff unavailable / count changed | `prioritization.py`, `api/service.py` | `POST /api/v1/config/update`, `StaffPage.tsx` | `python FULL_CODE/scripts/phase6_disaster_and_surprise.py` |
| New intervention rule / category | `interventions.py`, `safety.py` | `GET /api/v1/interventions`, `PatientIntelligenceDrawer.tsx` | `pytest FULL_CODE/tests/test_phase3.py` |
| Alternative fairness allocation rule | `impact_and_fairness.py`, `prioritization.py` | `GET /api/v1/fairness`, `FairnessPage.tsx` | `pytest FULL_CODE/tests/test_phase6.py` |
| New CSV columns / upload batch | `preprocessing.py`, `engine.py`, `api/schemas.py` | `POST /api/v1/predictions/upload`, `ModelLabPage.tsx` | `pytest FULL_CODE/tests/test_phase4.py` |
| Custom PDF/CSV call list fields | `call_list.py` | `GET /api/v1/exports/{id}/pdf` & `/csv` | `pytest FULL_CODE/tests/test_phase3.py` |
