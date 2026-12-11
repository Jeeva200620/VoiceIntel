"""
Security, Tenant Isolation, Privacy Redaction, and Rate Limiting Tests.
"""

import uuid
from fastapi.testclient import TestClient
from app import app
from core.privacy import redact_sensitive_text
from database.connection import SessionLocal
from database import crud

client = TestClient(app)


def _register_and_token(prefix: str, ip: str) -> tuple[str, str]:
    uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
    resp = client.post(
        "/auth/register",
        json={"username": uname, "password": "StrongPassword123!"},
        headers={"X-Forwarded-For": ip},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    return data["user"]["user_id"], data["access_token"]


def test_pii_and_secret_redaction():
    raw = (
        "Contact john.doe@acme.com or +1-555-234-5678. "
        "SSN 123-45-6789, key gsk_1234567890abcdef1234, "
        "Bearer mysecrettokenvalue12345, Project Apollo budget."
    )
    cleaned = redact_sensitive_text(raw, custom_terms=["Project Apollo"])
    assert "john.doe@acme.com" not in cleaned
    assert "555-234-5678" not in cleaned
    assert "123-45-6789" not in cleaned
    assert "gsk_1234567890abcdef1234" not in cleaned
    assert "mysecrettokenvalue12345" not in cleaned
    assert "Project Apollo" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_CONFIDENTIAL]" in cleaned


def test_unauthenticated_endpoints_rejected():
    for method, path in [
        ("GET", "/jobs"),
        ("GET", "/status/nonexistent"),
        ("GET", "/download-report/nonexistent"),
        ("GET", "/audio-summary/nonexistent"),
        ("GET", "/search-meetings?q=budget"),
        ("GET", "/admin/metrics"),
        ("POST", "/ask-ai"),
    ]:
        r = client.request(method, path)
        assert r.status_code == 401, f"{method} {path} returned {r.status_code}"


def test_cross_user_tenant_isolation():
    user_a_id, token_a = _register_and_token("iso_a", "10.0.0.101")
    _, token_b = _register_and_token("iso_b", "10.0.0.102")

    job_id = str(uuid.uuid4())
    db = SessionLocal()
    try:
        crud.create_job(db, job_id, status="completed", user_id=user_a_id)
        crud.update_job(db, job_id, transcript="Confidential Q4 merger details.")
    finally:
        db.close()

    headers_a = {"Authorization": f"Bearer {token_a}", "X-Forwarded-For": "10.0.0.101"}
    headers_b = {"Authorization": f"Bearer {token_b}", "X-Forwarded-For": "10.0.0.102"}

    # Owner A can access
    assert client.get(f"/status/{job_id}", headers=headers_a).status_code == 200
    assert job_id in client.get("/jobs", headers=headers_a).json()["data"]

    # User B is blocked across all job endpoints
    assert client.get(f"/status/{job_id}", headers=headers_b).status_code == 403
    assert client.get(f"/download-report/{job_id}", headers=headers_b).status_code == 403
    assert client.get(f"/audio-summary/{job_id}", headers=headers_b).status_code == 403
    assert client.post("/ask-ai", json={"prompt": "summarize", "job_id": job_id}, headers=headers_b).status_code == 403
    assert client.delete(f"/jobs/{job_id}", headers=headers_b).status_code == 403
    assert job_id not in client.get("/jobs", headers=headers_b).json()["data"]

    # Cleanup by owner A
    assert client.delete(f"/jobs/{job_id}", headers=headers_a).status_code == 200
    assert client.delete("/auth/me", headers=headers_a).status_code == 200
    assert client.delete("/auth/me", headers=headers_b).status_code == 200


def test_voice_path_traversal_blocked():
    _, token = _register_and_token("voice", "10.0.0.103")
    headers = {"Authorization": f"Bearer {token}", "X-Forwarded-For": "10.0.0.103"}
    r = client.get("/audio-summary/somejob?voice=../../etc/passwd", headers=headers)
    assert r.status_code == 400
    client.delete("/auth/me", headers=headers)


def test_self_upgrade_disabled_without_api_key():
    _, token = _register_and_token("upg", "10.0.0.104")
    headers = {"Authorization": f"Bearer {token}", "X-Forwarded-For": "10.0.0.104"}
    r = client.post("/auth/upgrade", headers=headers)
    assert r.status_code == 403
    client.delete("/auth/me", headers=headers)


def test_webhook_ssrf_blocked():
    r = client.post(
        "/webhook/upload-from-url",
        json={"file_url": "http://127.0.0.1:8000/admin/metrics", "chat_id": "1"},
        headers={"X-Forwarded-For": "10.0.0.105"},
    )
    assert r.status_code == 400
    assert "Telegram" in r.json()["error"]


def test_login_rate_limit_triggers_429():
    ip = "10.0.0.200"
    statuses = []
    for _ in range(7):
        r = client.post(
            "/auth/login",
            json={"username": "nonexistent_rate_user", "password": "wrong"},
            headers={"X-Forwarded-For": ip},
        )
        statuses.append(r.status_code)
    assert 429 in statuses
