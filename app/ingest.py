"""Secure ingestion: docs + ACL manifest -> PII redaction (regex or Cloud DLP) -> chunks with `groups`
-> Qdrant (dense) + chunks.jsonl (for BM25, stored locally or in GCS).

python -m app.ingest --docs data/docs --acl data/acl.json [--gcs-bucket BUCKET]
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from langchain_core.documents import Document

from aicommon import Guardrails, get_embeddings, get_settings, load_and_chunk
from aicommon.vectorstore import get_qdrant_store

CHUNKS_FILE = "chunks.jsonl"


def redact(text: str) -> str:
    if os.getenv("USE_DLP") == "1":
        from google.cloud import dlp_v2
        client = dlp_v2.DlpServiceClient()
        parent = f"projects/{get_settings().gcp_project}/locations/global"
        resp = client.deidentify_content(request={
            "parent": parent,
            "inspect_config": {"info_types": [{"name": n} for n in
                                              ["EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD_NUMBER", "INDIA_PAN"]]},
            "deidentify_config": {"info_type_transformations": {"transformations": [
                {"primitive_transformation": {"replace_with_info_type_config": {}}}]}},
            "item": {"value": text}})
        return resp.item.value
    return Guardrails.redact(text)[0]


def build_chunks(docs_dir: str, acl_path: str) -> list[Document]:
    acl = json.loads(Path(acl_path).read_text())
    chunks = load_and_chunk(docs_dir)
    for c in chunks:
        c.page_content = redact(c.page_content)
        c.metadata["groups"] = acl.get(c.metadata["source"], ["admin"])  # default-deny: admins only
    return chunks


def save_chunks(chunks: list[Document], path: str = CHUNKS_FILE, gcs_bucket: str | None = None):
    lines = "\n".join(json.dumps({"text": c.page_content, "metadata": c.metadata}) for c in chunks)
    Path(path).write_text(lines)
    if gcs_bucket:
        from google.cloud import storage
        storage.Client().bucket(gcs_bucket).blob(f"index/{CHUNKS_FILE}").upload_from_filename(path)


def load_chunks(path: str = CHUNKS_FILE, gcs_bucket: str | None = None) -> list[Document]:
    if gcs_bucket and not Path(path).exists():
        from google.cloud import storage
        storage.Client().bucket(gcs_bucket).blob(f"index/{CHUNKS_FILE}").download_to_filename(path)
    return [Document(page_content=r["text"], metadata=r["metadata"])
            for r in map(json.loads, Path(path).read_text().splitlines()) if r]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default="data/docs")
    ap.add_argument("--acl", default="data/acl.json")
    ap.add_argument("--gcs-bucket", default=os.getenv("GCS_BUCKET") or None)
    a = ap.parse_args()
    s = get_settings()
    chunks = build_chunks(a.docs, a.acl)
    get_qdrant_store(get_embeddings(), s.qdrant_collection, url=s.qdrant_url, api_key=s.qdrant_api_key, docs=chunks)
    save_chunks(chunks, gcs_bucket=a.gcs_bucket)
    print(f"Ingested {len(chunks)} redacted chunks with ACLs")


if __name__ == "__main__":
    main()
