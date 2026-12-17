# ZENITH'26 HC-03 Lumera — AWS Cloud Deployment & Offline Architecture Guide

The HC-03 **Lumera** platform runs identically in **local offline mode** and **AWS cloud (`ap-south-1`, Mumbai)** without modifying ML artifacts, submission outputs, or core workflows.

---

## 1. Selected AWS Architecture (`ap-south-1` Mumbai)

Single-origin containerized architecture minimizes operational complexity, avoids multi-service CORS drift, eliminates SQLite-to-PostgreSQL dialect migration risk for a single-hospital ~5-user workload, and preserves identical inference between localhost and AWS.

```mermaid
flowchart LR
  User["Hospital Staff Browser / Lumera Android APK"] -->|"HTTPS TLS 1.2+ (redirect-to-https)"| CF["Amazon CloudFront (*.cloudfront.net) or ALB ACM HTTPS"]
  CF -->|"CachingDisabled + AllViewerHeaders"| ALB["Application Load Balancer (ap-south-1)"]
  ALB -->|":8000 /api/v1/health/ready"| ECS["ECS Fargate Task (0.5 vCPU, 2 GiB RAM): FastAPI + CatBoost h3_prod_v1.1.0 + SPA"]
  ECS -->|"NFSv4 TLS Encrypted"| EFS["Amazon EFS (Encrypted Persistent SQLite WAL)"]
  ECS -->|"SSE-AES256 Snapshots"| S3["Amazon S3 Private Backups & Artifacts"]
  SEC["AWS Secrets Manager (H3_AUTH_SECRET)"] -.->|"ECS Execution Secret"| ECS
  ECS -->|"Logs & 5xx Alarm"| CW["Amazon CloudWatch Logs & Alarms"]
  BUD["AWS Budgets ($15/mo Alert)"] -.->|"Spend Guardrail"| ECS
```

### Why Each AWS Service Is Chosen

- **ECS Fargate (`0.5 vCPU / 2048 MiB`, `ap-south-1`):** Runs the unified `FULL_CODE/Dockerfile` serving both the React `dist/` bundle and FastAPI + `h3_prod_v1.1.0` CatBoost backend as non-root `appuser` (`--proxy-headers --forwarded-allow-ips=*`).
- **Application Load Balancer + Amazon CloudFront:** Provides health-checked routing (`/api/v1/health/ready`) and zero-configuration valid **HTTPS** (`https://<dist>.cloudfront.net` when no custom domain ACM certificate is supplied), satisfying Android `release` APK `allowCleartext=false` TLS requirements.
- **Amazon EFS (Encrypted + Transit TLS):** Persists SQLite WAL (`/app/runtime_data/h3_app.db`) across container restarts without requiring RDS PostgreSQL fixed overhead (~$15–$20/month saved).
- **Amazon S3 (Private, Versioned, `AES256`, TLS-only Bucket Policy):** Stores SHA-256 verified `.db.gz` online SQLite snapshots (`h3_readmission.cloud_backup`).
- **AWS Secrets Manager:** Injects `H3_AUTH_SECRET` (>= 32 chars) at runtime with `H3_REQUIRE_PROD_SECRET=1` fail-closed validation.
- **CloudWatch Logs + Alarms + AWS Budgets:** 30-day log retention, `HTTPCode_Target_5XX_Count >= 5` alarm, and optional `$15/month` 80% budget email alert.

---

## 2. Measured Sizing Benchmarks (Local Cloud-Config Benchmark)

Measured on `FULL_CODE/scripts/benchmark_cloud_sizing.py` (`H3_LOCAL_DEMO_MODE=0`, `H3_REQUIRE_PROD_SECRET=1`):

| Metric | Measured Value | Cloud Sizing Implication |
| :--- | :--- | :--- |
| Cold startup (DB bootstrap + CatBoost load) | `8,860.95 ms` (~8.9 s) | Safely inside ECS `StartPeriod: 60s` |
| Warm startup (existing SQLite DB) | `1,584.95 ms` (~1.6 s) | Fast rolling replacement |
| Process RSS memory (`before -> loaded -> peak`) | `217.06 -> 270.68 -> 280.61 MiB` | **`7.3x` RAM headroom** in 2048 MiB task |
| Single-patient inference + SHAP (`p50` / `p95`) | `196.84 ms` / `233.48 ms` | Sub-quarter-second interactive UI |
| 500-patient CSV batch inference | `189.08 ms` (`0.378 ms/record`) | Comfortable on `0.5 vCPU` |
| 20 concurrent requests (10 threads) | `99.80 ms` total (`70.96 ms` p95) | Handles multi-reviewer demos smoothly |
| SQLite DB size -> compressed `.db.gz` snapshot | `41.91 MB` -> `3.61 MB` | Fast S3 backup (<1s) + negligible EFS/S3 cost |

*Note: Measured locally on Windows; container network and EFS filesystem latency in `ap-south-1` may add modest I/O overhead during heavy SQLite writes.*

---

## 3. Estimated Infrastructure Cost (`ap-south-1` Mumbai)

Estimated using standard AWS `ap-south-1` on-demand rates (USD, excluding applicable 18% GST; `~₹85/USD` indicative conversion):

| Resource | Rate (`ap-south-1`) | 72-Hour Hackathon Window | 30-Day Continuous (720h) |
| :--- | :--- | :--- | :--- |
| ECS Fargate (`0.5 vCPU` + `2 GiB` RAM) | `~$0.0215/hr` vCPU + `~$0.0094/hr` RAM (`~$0.0309/hr`) | `~$2.22` (`~₹189`) | `~$22.25` (`~₹1,891`) |
| Application Load Balancer (1 ALB, low LCU) | `~$0.0225/hr` + `~$0.008/LCU-hr` | `~$1.65` (`~₹140`) | `~$16.40`–`$17.50` (`~₹1,450`) |
| Amazon CloudFront (`<1 TB` free tier) | `$0` within free tier | `$0.00` | `$0.00` |
| Amazon EFS (`~0.1 GB` SQLite WAL) | `~$0.032/GB-month` | `<$0.01` | `<$0.01` |
| Amazon S3 (`~0.1 GB` snapshots + ECR `<2 GB`) | `~$0.025/GB-mo` (S3) / `$0.10/GB-mo` (ECR) | `<$0.05` | `~$0.20` |
| Secrets Manager + CloudWatch Logs (`<5 GB` free tier) | `$0.40/secret/mo` + CloudWatch free tier | `~$0.04` | `~$0.40`–`$1.00` |
| **Estimated Total** | — | **`~$3.96` (`~₹337`)** | **`~$39`–`$41/mo` (`~₹3,400/mo`)** |

Use `FULL_CODE/infra/aws/cleanup_aws.ps1 -ScaleToZeroOnly` between demo days to pause Fargate compute charges (~55% of bill), or `-DeleteStack` after the event to stop all ALB/compute spend.

---

## 4. Environment Configuration & Jury Access

Never set `H3_LOCAL_DEMO_MODE=1` in public cloud environments. Copy values from `FULL_CODE/infra/aws/.env.aws.example`.

| Variable | Localhost Offline Mode | AWS Cloud (`ap-south-1`) |
| :--- | :--- | :--- |
| `H3_LOCAL_DEMO_MODE` | `1` (loopback demo quick-login enabled) | `0` (strict password login required) |
| `H3_REQUIRE_PROD_SECRET` | `0` | `1` (fails startup if `H3_AUTH_SECRET < 16` chars) |
| `H3_AUTH_SECRET` | Ephemeral local key | Injected via AWS Secrets Manager (`AuthSigningSecret`) |
| `H3_RATE_LIMIT_ENABLED` | `0` or `1` | `1` (`30/min` auth, `600/min` API per client IP) |
| `H3_DB_PATH` | `FULL_CODE/data/h3_app.db` | `/app/runtime_data/h3_app.db` (encrypted EFS) |

### Jury Test Accounts (Authenticated Cloud Login)

Share these dedicated synthetic prototype credentials securely out-of-band during evaluation (never enable passwordless demo switching publicly):

| Role | Username | Default Prototype Password | Key Capabilities |
| :--- | :--- | :--- | :--- |
| Admin | `admin` | `admin-demo-26` | Full onboarding, staff availability, config, audit, worklist approval |
| Clinical Reviewer | `reviewer` | `review-demo-26` | Worklist & intervention approval, audit verification |
| Care Coordinator | `coordinator` | `coord-demo-26` | Onboarding, weekly outreach lists, staff assignment, impact sim |
| Nurse | `nurse1` | `nurse-demo-26` | Patient profile read, nurse task completion |
| Pharmacist | `pharmacist1` | `pharm-demo-26` | Medication intervention review & completion |

*(Note: For public deployments outside hackathon judging, rotate account hashes/passwords in `api/auth.py` or an identity provider before exposure.)*

---

## 5. Deployment, Backup, Rollback & Cleanup Commands

All PowerShell scripts live in `FULL_CODE/infra/aws/`:

```powershell
# 1. Deploy infrastructure + Docker image + ECS rolling rollout
.\FULL_CODE\infra\aws\deploy_aws.ps1 -StackName hc03-lumera -Region ap-south-1 -AwsProfile Manas

# 2. Build Release APK bound directly to the deployed HTTPS endpoint
Set-Location FULL_CODE\patient_app
.\gradlew.bat assembleRelease -Phc03CloudUrl=https://<ServiceUrl-from-deploy-output>

# 3. Verify encrypted S3 snapshot backup + SHA-256 restore integrity
.\FULL_CODE\infra\aws\backup_sqlite_to_s3.ps1 -StackName hc03-lumera -Region ap-south-1 -AwsProfile Manas -VerifyRestore

# 4. Roll back ECS task definition revision if needed
.\FULL_CODE\infra\aws\rollback_aws.ps1 -StackName hc03-lumera -Region ap-south-1 -AwsProfile Manas

# 5. Pause compute OR delete CloudFormation stack post-event
.\FULL_CODE\infra\aws\cleanup_aws.ps1 -StackName hc03-lumera -Region ap-south-1 -AwsProfile Manas -ScaleToZeroOnly
.\FULL_CODE\infra\aws\cleanup_aws.ps1 -StackName hc03-lumera -Region ap-south-1 -AwsProfile Manas -DeleteStack
```

---

## 6. Offline Venue Fallback Plan

If internet connectivity fails at the hackathon venue:

```powershell
$env:PYTHONPATH = "FULL_CODE\src"
$env:H3_LOCAL_DEMO_MODE = "1"
.\.venv\Scripts\python.exe FULL_CODE\scripts\launch_app.py
```

And on Android: install the **debug APK** (`app-debug.apk`), open **Enroll / Server**, tap **Local USB**, and run `adb reverse tcp:8000 tcp:8000` over USB so the Android app and hospital dashboard operate 100% locally with zero internet dependency.

---

## 7. Clinical Data & Hardware Isolation Rules for Cloud

- **Synthetic Clinical Data Only:** Never upload personal wearable recordings or real patient PHI to cloud storage.
- **Physical Watch Diagnostic Isolation:** Fire-Boltt FB BSW052 diagnostic tests belong only in isolated local hardware testing (`hardware_test` provenance). Purge before cloud sync via `POST /api/v1/wearables/diagnostics/purge`.
