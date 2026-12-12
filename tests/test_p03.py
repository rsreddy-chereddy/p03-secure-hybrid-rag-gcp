from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import FakeListChatModel

from aicommon import AuditLogger
from aicommon.vectorstore import get_qdrant_store
from app.hybrid import HybridRetriever
from app.ingest import build_chunks
from app.service import SecureHybridRAG


def _svc(tmp_path, answer="ok"):
    chunks = build_chunks("data/docs", "data/acl.json")
    store = get_qdrant_store(DeterministicFakeEmbedding(size=32), "t", docs=chunks)
    return SecureHybridRAG(HybridRetriever(chunks, store), FakeListChatModel(responses=[answer]),
                           AuditLogger(str(tmp_path / "a.jsonl"))), chunks


def test_pii_redacted_at_ingestion(tmp_path):
    _, chunks = _svc(tmp_path)
    assert not any("cro.office@examplebank.com" in c.page_content for c in chunks)


def test_bm25_finds_exact_number(tmp_path):
    svc, _ = _svc(tmp_path)
    docs = svc.retriever.search("unsecured retail lending 18 percent", groups={"risk"})
    assert docs[0].metadata["source"] == "risk_appetite.md"


def test_acl_hides_restricted_docs(tmp_path):
    svc, _ = _svc(tmp_path)
    docs = svc.retriever.search("unsecured retail lending exposure", groups={"all"})
    assert all(d.metadata["source"] != "risk_appetite.md" for d in docs)


def test_end_to_end_answer(tmp_path):
    svc, _ = _svc(tmp_path, "Branches open 10:00 to 16:00 [public_faq.md]")
    r = svc.ask("What are branch hours?", {"email": "a@x.com", "groups": {"all"}})
    assert r["sources"] == ["public_faq.md"] and "10:00" in r["answer"]
