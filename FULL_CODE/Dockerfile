# Multi-stage container build for ZENITH'26 HC-03 (AWS App Runner / ECS Fargate / EC2)
FROM node:22-alpine AS frontend-builder
WORKDIR /app/FULL_CODE/frontend
COPY FULL_CODE/frontend/package.json FULL_CODE/frontend/package-lock.json* ./
RUN npm ci
COPY FULL_CODE/frontend ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/FULL_CODE/src \
    H3_HOST=0.0.0.0 \
    H3_PORT=8000 \
    H3_LOCAL_DEMO_MODE=0 \
    H3_ENABLE_WEARABLES=1 \
    H3_DB_PATH=/app/runtime_data/h3_app.db

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY FULL_CODE/requirements.txt /app/FULL_CODE/requirements.txt
RUN pip install --no-cache-dir -r /app/FULL_CODE/requirements.txt "boto3>=1.35,<2.0"

COPY FULL_CODE /app/FULL_CODE
COPY --from=frontend-builder /app/FULL_CODE/frontend/dist /app/FULL_CODE/frontend/dist
# Optional mount or build-time copy when deploying trained artifact + reference ICD-10 CSV:
# COPY models /app/models
# COPY H3_30Day_Readmission_Risk /app/H3_30Day_Readmission_Risk
RUN mkdir -p /app/runtime_data /app/FULL_CODE/reports/exports && useradd --create-home --shell /bin/sh appuser && chown -R appuser:appuser /app/runtime_data /app/FULL_CODE/reports
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import os, urllib.request; p = os.environ.get('PORT', os.environ.get('H3_PORT', '8000')); urllib.request.urlopen(f'http://127.0.0.1:{p}/api/v1/health/ready')" || exit 1

CMD ["sh", "-c", "uvicorn h3_readmission.api.app:create_app --factory --host ${H3_HOST:-0.0.0.0} --port ${PORT:-${H3_PORT:-8000}} --proxy-headers --forwarded-allow-ips=*"]
