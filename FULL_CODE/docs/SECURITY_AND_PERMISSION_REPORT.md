# Security & Permission Report — ZENITH'26 HC-03

> **Prototype Disclaimer:** Authentication and RBAC are lightweight local prototype controls for synthetic-data demonstration only, not a clinically certified production security system.

## 1. Verified Role Permission Matrix
| Endpoint / Action | Unauth | `care_coordinator` | `nurse` | `pharmacist` | `clinical_reviewer` | `admin` |
|---|---|---|---|---|---|---|
| `GET /api/v1/dashboard` | `401` | `200` | `200` | `200` | `200` | `200` |
| `POST /api/v1/worklists/generate` | `401` | `200` | `403` | `403` | `403` | `200` |
| `POST /api/v1/config/update` | `401` | `403` | `403` | `403` | `403` | `200` |
| `GET /api/v1/audit` | `401` | `403` | `403` | `403` | `200` | `200` |
| `POST /api/v1/demo/reset` (without `confirm=True`) | `401` | `403` | `403` | `403` | `403` | `400` |

## 2. Adversarial Security Checks (`test_phase6.py` & `phase6_independent_audit.py`)
- Tampered HMAC-SHA256 bearer tokens are rejected with `401`.
- Privilege escalation attempts (`nurse` calling `/api/v1/config/update` or `/api/v1/audit`, `pharmacist` calling `/api/v1/demo/reset`) return `403`.
- Path traversal probes (`/api/v1/worklists/../../etc/passwd/export/csv`) are rejected safely (`400`/`403`/`404`) without filesystem exposure.
- Current evaluation builds use environment-provided per-role credentials and HMAC bearer tokens. Earlier credentials were retired. See the final evaluation audit.
- Demo server binds to loopback (`127.0.0.1`) by default.
