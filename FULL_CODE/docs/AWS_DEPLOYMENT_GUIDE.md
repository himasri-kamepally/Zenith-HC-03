# HC-03 AWS Cloud & Local Offline Compatibility Guide

The ZENITH'26 HC-03 platform runs identically in **offline localhost mode** and in **AWS cloud deployments** (AWS App Runner, ECS Fargate behind an Application Load Balancer, or EC2 + Docker) without code modifications.

## 1. Environment Configuration Matrix

| Variable | Localhost Demo | AWS Production / Cloud Demo |
| :--- | :--- | :--- |
| `H3_LOCAL_DEMO_MODE` | `1` (loopback-only quick login button) | `0` (strictly requires password on `/api/v1/auth/login`) |
| `H3_AUTH_SECRET` | Random ephemeral or local `.env` value | Secrets Manager / SSM Parameter Store 32+ char key |
| `H3_DB_PATH` | `FULL_CODE/data/h3_app.db` | Persistent EFS volume path (e.g. `/mnt/efs/h3_app.db`) |
| `H3_PORT` / `PORT` | `8000` (auto-fallback `8010..8020`) | `8000` or platform-injected `PORT` |
| `H3_CORS_ORIGINS` | `http://127.0.0.1:5173` | Comma-separated ALB/CloudFront HTTPS origins (or same-origin) |
| `H3_ENABLE_WEARABLES` | `1` (`0` = core HC-03 fallback) | `1` (`0` = core HC-03 fallback) |

## 2. Single-Container Deployment Steps (ECR + ECS Fargate / App Runner)

1. Build `FULL_CODE/frontend/dist` and package runtime via `FULL_CODE/Dockerfile`.
2. Mount or bundle `models/production/` (`production_model.joblib`, `manifest.json`) and synthetic reference CSVs (`H3_30Day_Readmission_Risk/H3_30Day_Readmission_Risk/data/{test.csv,icd10_reference.csv}`) inside the container or EFS read-only mount.
3. Configure HTTPS TLS termination on the AWS Application Load Balancer or App Runner service (`GET /api/v1/health` as healthcheck).
4. Point the Android patient app server URL (`Privacy / Server` field) to `https://<your-aws-domain>` — `Hc03ApiClient` automatically uses TLS for `https://` endpoints.

## 3. Clinical Data & Hardware Isolation Rules for Cloud

- **Synthetic Data Only:** Never upload personal wearable recordings or real patient PHI to cloud storage.
- **Keep `H3_LOCAL_DEMO_MODE=0`:** Passwordless role switching (`/api/v1/auth/demo-login`) rejects non-loopback requests and refuses requests whenever `H3_LOCAL_DEMO_MODE != 1`.
- **Purge Local Watch Diagnostics Before Cloud Sync:** Physical smartwatch `hardware_test` records remain isolated from clinical agent queues and can be purged cleanly via `POST /api/v1/wearables/diagnostics/purge`.
