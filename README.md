# P03 · Secure Hybrid RAG with GCP

> A secure document Q&A service: hybrid BM25 + vector search, document-level access control and PII redaction, running as a private Cloud Run service.

![Python](https://img.shields.io/badge/python-3.11-blue)
![Tests](https://img.shields.io/badge/tests-offline%20%E2%9C%93-brightgreen)
![Status](https://img.shields.io/badge/status-portfolio%20project-informational)

## Overview

In a bank, not every employee may read every document, and policies often contain personal data. This service redacts PII when documents are ingested (regex or Cloud DLP), combines keyword and semantic search with Reciprocal Rank Fusion, and filters results by the caller's groups before the LLM sees anything. Callers authenticate with Google ID tokens or IAP, and every answer is audited.

## Architecture

```mermaid
flowchart LR
    D["Docs + ACL manifest"] --> R["PII redaction<br/>regex / Cloud DLP"] --> IX["Index"]
    IX --> B[("BM25")]
    IX --> V[("Qdrant vectors")]
    U["Caller"] --> AU["Google ID token / IAP"] --> Q["Query"]
    Q --> B & V --> F["Reciprocal Rank Fusion"] --> ACL["ACL filter<br/>caller groups"] --> L["LLM answer"] --> U
    L -.-> A["Audit log"]
```

## Highlights

- Hybrid retrieval: BM25 and dense vectors fused with Reciprocal Rank Fusion (RRF)
- Document-level access control from an ACL manifest, enforced before generation
- PII redaction at ingestion with regex or Google Cloud DLP
- Authentication with Google ID tokens or Identity-Aware Proxy; private Cloud Run with roles/run.invoker
- Secret Manager, least-privilege service account, audit log and cleanup script

## Tech stack

| Area | Tools |
|---|---|
| Retrieval | rank-bm25, Qdrant, RRF |
| Privacy | Cloud DLP, regex redaction |
| Auth | Google ID tokens, IAP, IAM |
| LLMs | Vertex AI Gemini, OpenAI |
| Serving | FastAPI |
| Cloud | GCP Cloud Run, Cloud Storage, Secret Manager |

## Repository layout

| Path | Purpose |
|---|---|
| `app/ingest.py` | Ingestion with PII redaction and ACL tagging |
| `app/hybrid.py` | BM25 + vector search with RRF |
| `app/auth.py` | Google ID token / IAP verification |
| `app/service.py` | ACL-filtered answering |
| `app/api.py` | FastAPI service |
| `data/` | Sample documents and ACL manifest |
| `scripts/` | Cloud Run deploy and cleanup |
| `libs/aicommon/` | Shared library (see below) |
| `tests/` | Offline tests |

## Quick start

Requires Python 3.11+. Copy `.env.example` to `.env` and fill in the provider keys you use.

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

## Tests

The test suite runs fully offline with fake LLMs and in-memory stores, so no API keys or cloud resources are needed.

```bash
make install && make test
```

## Shared library

`libs/aicommon/` is a small shared package used across the series: typed settings, an LLM factory (`LLM_PROVIDER` = `openai`, `vertex`, `databricks` or `litellm`), guardrails, a hash-chained audit log, chunking helpers and Qdrant utilities.

## About

Part of a 13-project series of end-to-end GenAI systems built by [@rsreddy-chereddy](https://github.com/rsreddy-chereddy), following Krish Naik Academy course outlines. All sample data is synthetic.
