from __future__ import annotations

import os
from functools import lru_cache

from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field

from aicommon import AuditLogger, get_chat_model, get_embeddings, get_settings
from aicommon.vectorstore import get_qdrant_store

from .auth import current_user
from .hybrid import HybridRetriever
from .ingest import load_chunks
from .service import SecureHybridRAG

app = FastAPI(title="Secure Hybrid RAG on GCP")


class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=4000)


@lru_cache
def service() -> SecureHybridRAG:
    s = get_settings()
    chunks = load_chunks(gcs_bucket=os.getenv("GCS_BUCKET") or None)
    store = get_qdrant_store(get_embeddings(), s.qdrant_collection, url=s.qdrant_url, api_key=s.qdrant_api_key)
    return SecureHybridRAG(HybridRetriever(chunks, store), get_chat_model(), AuditLogger(s.audit_log_path))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask(body: Ask, user: dict = Depends(current_user)):
    return service().ask(body.question, user)
