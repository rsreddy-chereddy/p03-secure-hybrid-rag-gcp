#!/usr/bin/env bash
# Usage: PROJECT_ID=my-proj bash scripts/cleanup_cloud_run.sh <service-name>
set -euo pipefail
SERVICE=${1:?service name}; PROJECT_ID=${PROJECT_ID:?}; REGION=${REGION:-us-central1}
gcloud run services delete "$SERVICE" --region "$REGION" --quiet || true
gcloud artifacts docker images delete "$REGION-docker.pkg.dev/$PROJECT_ID/genai-projects/$SERVICE" --delete-tags --quiet || true
gcloud iam service-accounts delete "$SERVICE-sa@$PROJECT_ID.iam.gserviceaccount.com" --quiet || true
