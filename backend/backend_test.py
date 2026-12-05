"""Backend API tests for Atlas IntelliAssist."""
import io
import json
import os
import time
import pytest
import requests

from pathlib import Path
BASE_URL = os.getenv("REACT_APP_BACKEND_URL", "http://localhost:8000")
BASE_URL = BASE_URL.rstrip("/")
FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    return s


@pytest.fixture(scope="module")
def created_ids():
    return []


@pytest.fixture(scope="module", autouse=True)
def cleanup(created_ids):
    yield
    s = requests.Session()
    for did in created_ids:
        try:
            s.delete(f"{BASE_URL}/api/documents/{did}", timeout=10)
        except Exception:
            pass


# Health
def test_root(session):
    r = session.get(f"{BASE_URL}/api/", timeout=15)
    assert r.status_code == 200
    assert "message" in r.json()


# Documents list
def test_list_documents(session):
    r = session.get(f"{BASE_URL}/api/documents", timeout=20)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    for d in data:
        assert "_id" not in d
        assert "id" in d and "name" in d


# Upload TXT
def test_upload_txt(session, created_ids):
    content = b"TEST_fixture about photosynthesis in plants and solar energy. " * 20
    files = {"files": ("TEST_atlas_bt.txt", io.BytesIO(content), "text/plain")}
    r = session.post(f"{BASE_URL}/api/documents/upload", files=files, timeout=60)
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data) == 1
    doc = data[0]
    assert doc["type"] == "TXT"
    assert doc["characters"] > 0
    created_ids.append(doc["id"])
    # Verify in list
    r2 = session.get(f"{BASE_URL}/api/documents", timeout=15)
    assert any(d["id"] == doc["id"] for d in r2.json())


# Upload unsupported type -> 400
def test_upload_unsupported(session):
    files = {"files": ("bad.csv", io.BytesIO(b"a,b,c"), "text/csv")}
    r = session.post(f"{BASE_URL}/api/documents/upload", files=files, timeout=30)
    assert r.status_code == 400


# Upload empty .txt -> 422
def test_upload_empty_txt(session):
    files = {"files": ("TEST_empty.txt", io.BytesIO(b""), "text/plain")}
    r = session.post(f"{BASE_URL}/api/documents/upload", files=files, timeout=30)
    assert r.status_code == 422


# Upload PDF fixture
def test_upload_pdf(session, created_ids):
    with open(f"{FIX}/capstone.pdf", "rb") as fh:
        files = {"files": ("TEST_capstone.pdf", fh, "application/pdf")}
        r = session.post(f"{BASE_URL}/api/documents/upload", files=files, timeout=90)
    assert r.status_code == 200, r.text
    doc = r.json()[0]
    assert doc["type"] == "PDF"
    created_ids.append(doc["id"])


# Upload DOCX fixture
def test_upload_docx(session, created_ids):
    with open(f"{FIX}/TEST_policy.docx", "rb") as fh:
        files = {"files": ("TEST_policy_bt.docx", fh, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
        r = session.post(f"{BASE_URL}/api/documents/upload", files=files, timeout=90)
    assert r.status_code == 200, r.text
    doc = r.json()[0]
    assert doc["type"] == "DOCX"
    created_ids.append(doc["id"])


# Search semantic
def test_search_semantic(session, created_ids):
    if not created_ids:
        pytest.skip("no docs")
    time.sleep(1)
    r = session.post(f"{BASE_URL}/api/search", json={"question": "solar energy conversion", "document_ids": created_ids}, timeout=30)
    assert r.status_code == 200
    data = r.json()
    assert "results" in data
    for res in data["results"]:
        assert "semantic_score" in res
        assert "keyword_score" in res
        assert "_id" not in res


# Summary
def test_summary(session, created_ids):
    if not created_ids:
        pytest.skip("no docs")
    did = created_ids[0]
    r = session.post(f"{BASE_URL}/api/documents/{did}/summary", timeout=120)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["id"] == did
    assert len(data["summary"]) > 20


# Summary 404
def test_summary_404(session):
    r = session.post(f"{BASE_URL}/api/documents/nonexistent-id/summary", timeout=30)
    assert r.status_code == 404


# Analyze
def test_analyze(session, created_ids):
    if not created_ids:
        pytest.skip("no docs")
    r = session.post(f"{BASE_URL}/api/analyze", json={"document_ids": created_ids[:2]}, timeout=120)
    assert r.status_code == 200, r.text
    data = r.json()
    for k in ("summary", "sentiment", "sentiment_score", "intent", "themes", "citations", "key_terms"):
        assert k in data, f"missing {k}"
    assert data["sentiment"] in ("Positive", "Neutral", "Mixed", "Concern")
    assert 0 <= data["sentiment_score"] <= 100


# Chat stream
def test_chat_stream(session, created_ids):
    if not created_ids:
        pytest.skip("no docs")
    r = session.post(f"{BASE_URL}/api/chat/stream",
                     json={"question": "What topics are covered?", "document_ids": created_ids},
                     stream=True, timeout=120)
    assert r.status_code == 200
    events = []
    answer = []
    for line in r.iter_lines():
        if not line:
            continue
        s = line.decode()
        if s.startswith("data: "):
            payload = json.loads(s[6:])
            events.append(payload["type"])
            if payload["type"] == "delta":
                answer.append(payload["content"])
            if payload["type"] == "done":
                break
    assert "sources" in events
    assert "done" in events
    assert len("".join(answer)) > 5


# Conversations
def test_conversations(session):
    r = session.get(f"{BASE_URL}/api/conversations", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    for item in data:
        assert "_id" not in item


# Delete
def test_delete_and_404(session, created_ids):
    if not created_ids:
        pytest.skip("no docs")
    did = created_ids.pop()
    r = session.delete(f"{BASE_URL}/api/documents/{did}", timeout=15)
    assert r.status_code == 200
    # Verify not in list
    r2 = session.get(f"{BASE_URL}/api/documents", timeout=15)
    assert not any(d["id"] == did for d in r2.json())
    # Second delete -> 404
    r3 = session.delete(f"{BASE_URL}/api/documents/{did}", timeout=15)
    assert r3.status_code == 404


def test_empty_selection(session):
    for route in ("search", "chat/stream", "analyze"):
        response = session.post(f"{BASE_URL}/api/{route}", json={"question": "Test", "document_ids": []}, timeout=30)
        assert response.status_code == 400
