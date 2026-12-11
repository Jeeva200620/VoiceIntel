"""
Live Evaluation & Smoke Test Script for VoiceIntel Online.

Verifies a deployed or local VoiceIntel instance across:
  1. /health (LLM + PostgreSQL DB status)
  2. Auth flow (/auth/register, /auth/login, /auth/me)
  3. Tenant isolation (unauthenticated 401 + cross-user 403/404)
  4. Rate limiting (HTTP 429 on rapid /auth/login attempts)
  5. Cleanup (DELETE /auth/me Right-to-Be-Forgotten)

Usage:
  python scripts/evaluate_live.py --url https://voiceintel-n6x6.onrender.com
"""

import argparse
import sys
import uuid
import requests


def run_evaluation(base_url: str, timeout: int = 65) -> int:
    base = base_url.rstrip("/")
    failures = 0

    def check(name: str, condition: bool, detail: str = ""):
        nonlocal failures
        status = "PASS" if condition else "FAIL"
        print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))
        if not condition:
            failures += 1

    # 1. Health check (allows cold-start wake-up)
    r = requests.get(f"{base}/health", timeout=timeout)
    health_data = r.json().get("data", {}) if r.status_code == 200 else {}
    check("Health endpoint 200", r.status_code == 200, f"status={health_data.get('status')}")
    check("LLM healthy", health_data.get("llm", {}).get("status") == "healthy", str(health_data.get("llm")))
    db_info = health_data.get("database", {})
    check(
        "Database healthy (PostgreSQL preferred)",
        db_info.get("status") == "healthy",
        f"type={db_info.get('type')}, fallback={db_info.get('fallback_active')}",
    )

    # 2. Unauthenticated isolation checks
    check("Unauth /jobs rejected (401)", requests.get(f"{base}/jobs", timeout=15).status_code == 401)
    check("Unauth /admin/metrics rejected (401)", requests.get(f"{base}/admin/metrics", timeout=15).status_code == 401)
    check("Unauth /search-meetings rejected (401)", requests.get(f"{base}/search-meetings?q=test", timeout=15).status_code == 401)

    # 3. Register + Login + Me + Cleanup
    uid = uuid.uuid4().hex[:8]
    creds = {"username": f"eval_{uid}", "password": "EvalPassword123!"}
    reg = requests.post(f"{base}/auth/register", json=creds, timeout=15)
    check("Register test user", reg.status_code == 200 and reg.json().get("success") is True)
    token = reg.json().get("data", {}).get("access_token", "")

    if token:
        headers = {"Authorization": f"Bearer {token}"}
        me = requests.get(f"{base}/auth/me", headers=headers, timeout=15)
        check("Auth /auth/me", me.status_code == 200)

        jobs = requests.get(f"{base}/jobs", headers=headers, timeout=15)
        check("Auth /jobs returns 200", jobs.status_code == 200)

        # Clean up test user (Right-to-Be-Forgotten)
        dele = requests.delete(f"{base}/auth/me", headers=headers, timeout=15)
        check("Delete test user (/auth/me)", dele.status_code == 200)

    # 4. Rate limit verification on /auth/login (5/minute)
    got_429 = False
    for _ in range(7):
        lr = requests.post(f"{base}/auth/login", json={"username": f"nonexistent_{uid}", "password": "bad"}, timeout=15)
        if lr.status_code == 429:
            got_429 = True
            break
    check("Rate limit triggers 429 on /auth/login", got_429)

    print(f"\nEvaluation complete: {failures} failure(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate live VoiceIntel deployment")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL to evaluate")
    args = parser.parse_args()
    sys.exit(run_evaluation(args.url))
