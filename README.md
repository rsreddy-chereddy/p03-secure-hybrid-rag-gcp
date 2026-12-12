# P03 · Secure Hybrid RAG with GCP

BM25 + dense vectors fused with Reciprocal Rank Fusion, document-level access control (groups from an
ACL manifest, enforced before the LLM sees anything), PII redaction at ingestion (regex or Cloud DLP),
Google ID-token / IAP authentication, Secret Manager, private Cloud Run, audit log, cleanup.

```bash
pip install -e libs/aicommon[all] && pip install -r requirements.txt
cp .env.example .env
python -m app.ingest --docs data/docs --acl data/acl.json --gcs-bucket $GCS_BUCKET
AUTH_MODE=none uvicorn app.api:app --port 8080
curl -X POST localhost:8080/ask -H 'X-Debug-User: analyst@example.com' -H 'Content-Type: application/json' \
  -d '{"question":"What is the unsecured lending limit?"}'      # analyst has no 'risk' group -> no answer
PYTHONPATH=. pytest -q tests

# Deploy: private service, runtime SA can read the bucket
gsutil mb -l us-central1 gs://$GCS_BUCKET
SA_ROLES="roles/aiplatform.user roles/secretmanager.secretAccessor roles/storage.objectViewer" \
PROJECT_ID=... bash scripts/deploy_cloud_run.sh p03-secure-hybrid-rag \
  "LLM_PROVIDER=vertex,LLM_MODEL=gemini-2.0-flash,EMBEDDING_MODEL=text-embedding-005,GCP_PROJECT=$PROJECT_ID,GCS_BUCKET=$GCS_BUCKET,QDRANT_URL=$QDRANT_URL,AUTH_MODE=google" \
  "QDRANT_API_KEY=qdrant-api-key:latest"
# then set AUTH_AUDIENCE to the service URL and grant callers roles/run.invoker:
gcloud run services add-iam-policy-binding p03-secure-hybrid-rag --region us-central1 \
  --member user:raja@example.com --role roles/run.invoker
curl -H "Authorization: Bearer $(gcloud auth print-identity-token --audiences=$URL)" -X POST $URL/ask ...
bash scripts/cleanup_cloud_run.sh p03-secure-hybrid-rag && gsutil rm -r gs://$GCS_BUCKET
```

---
Part of a set of 13 GenAI end-to-end projects, written from Krish Naik Academy course outlines.
`libs/aicommon/` is the shared library (settings, LLM factory with `LLM_PROVIDER` = openai, vertex,
databricks or litellm, guardrails, hash-chained audit log, chunking, Qdrant helpers).

Run the offline tests (fake LLMs, in-memory stores): `make install && make test`
