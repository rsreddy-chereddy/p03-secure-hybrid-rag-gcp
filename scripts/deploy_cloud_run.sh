#!/usr/bin/env bash
# Cloud Run deploy for this project.
# Usage (from repo root):
#   PROJECT_ID=my-proj bash scripts/deploy_cloud_run.sh <service-name> "<ENV=V,ENV2=V2>" "<SECRET_ENV=secret:latest,...>" [--allow-unauthenticated]
set -euo pipefail
SERVICE=${1:?service name}
ENV_VARS=${2:-}
SECRETS=${3:-}
AUTH_FLAG=${4:---no-allow-unauthenticated}
PROJECT_ID=${PROJECT_ID:?set PROJECT_ID}
REGION=${REGION:-us-central1}
REPO=genai-projects
TAG=$(git rev-parse --short HEAD 2>/dev/null || date +%s)
IMAGE=$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/$SERVICE:$TAG
SA=$SERVICE-sa@$PROJECT_ID.iam.gserviceaccount.com

gcloud config set project "$PROJECT_ID" >/dev/null
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  aiplatform.googleapis.com secretmanager.googleapis.com >/dev/null
gcloud artifacts repositories describe $REPO --location "$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create $REPO --repository-format=docker --location "$REGION"
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SERVICE-sa" --display-name "$SERVICE runtime"
for role in ${SA_ROLES:-roles/aiplatform.user roles/secretmanager.secretAccessor}; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$SA" --role "$role" --quiet >/dev/null
done

gcloud builds submit . --config=- <<EOF
steps:
- name: gcr.io/cloud-builders/docker
  args: [build, -f, Dockerfile, -t, $IMAGE, .]
images: [$IMAGE]
EOF

ARGS=(--image "$IMAGE" --region "$REGION" --service-account "$SA" "$AUTH_FLAG" --memory "${MEMORY:-1Gi}" --max-instances 3)
[ -n "$ENV_VARS" ] && ARGS+=(--set-env-vars "$ENV_VARS")
[ -n "$SECRETS" ] && ARGS+=(--set-secrets "$SECRETS")
gcloud run deploy "$SERVICE" "${ARGS[@]}"
gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)'
