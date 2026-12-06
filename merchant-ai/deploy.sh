#!/usr/bin/env bash
set -euo pipefail
: "${GOOGLE_CLOUD_PROJECT:?Set the hackathon Google Cloud project ID}"
: "${MERCHANT_RUNTIME_SA:?Set a runtime service account with Vertex AI and Cloud SQL access}"
: "${MERCHANT_CLOUD_SQL_INSTANCE:?Use project:region:instance for the approved Cloud SQL instance}"
: "${MERCHANT_DB_SECRET:?Set the Secret Manager name for the PostgreSQL DSN}"
command -v gcloud >/dev/null || { echo "Install and authenticate the Google Cloud CLI first." >&2; exit 2; }
region="${CLOUD_RUN_REGION:-us-central1}"
location="${GEMINI_LOCATION:-us-central1}"
model="${GEMINI_LIVE_MODEL:-gemini-3.8-live}"
service="${CLOUD_RUN_SERVICE:-merchant-ai-gemini}"
cd "$(dirname "$0")"
gcloud run deploy "$service" --project "$GOOGLE_CLOUD_PROJECT" --region "$region" \
  --source . --service-account "$MERCHANT_RUNTIME_SA" --no-allow-unauthenticated \
  --add-cloudsql-instances "$MERCHANT_CLOUD_SQL_INSTANCE" \
  --set-secrets "MERCHANT_DATABASE_URL=$MERCHANT_DB_SECRET:latest" \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GEMINI_LOCATION=$location,GEMINI_LIVE_MODEL=$model" \
  --max-instances 1 --min-instances 0 --concurrency 2 --timeout 180 --memory 512Mi --cpu 1
