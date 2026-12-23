"""Regression tests for the repository audit: favicon, security headers, request size, repo hygiene."""
from pathlib import Path

from app.main import CONTENT_SECURITY_POLICY, MAX_BODY_BYTES
from tests.conftest import body, diag_json

ROOT = Path(__file__).resolve().parent.parent


def test_favicon_is_served_without_a_404(make_client):
    client = make_client()
    for path in ("/favicon.ico", "/static/favicon.svg"):
        response = client.get(path)
        assert response.status_code == 200 and response.headers["content-type"].startswith("image/svg+xml")


def test_no_service_worker_is_served(make_client):
    # Nothing in this project registers a service worker; a request for /sw.js comes from elsewhere
    # (another app that used the same address, or a browser extension) and must stay a 404.
    assert make_client().get("/sw.js").status_code == 404


def test_pages_carry_a_strict_content_security_policy(make_client):
    client = make_client()
    for path in ("/", "/api/content", "/static/js/app.js"):
        policy = client.get(path).headers.get("content-security-policy", "")
        assert policy == CONTENT_SECURITY_POLICY, path
    assert "'unsafe-inline'" not in CONTENT_SECURITY_POLICY and "'unsafe-eval'" not in CONTENT_SECURITY_POLICY
    assert "default-src 'self'" in CONTENT_SECURITY_POLICY and "script-src 'self'" in CONTENT_SECURITY_POLICY
    assert "frame-ancestors" not in CONTENT_SECURITY_POLICY       # a Hugging Face Space embeds the app in an iframe


def test_swagger_docs_page_is_exempt_from_the_policy(make_client):
    assert "content-security-policy" not in make_client().get("/docs").headers


def test_oversized_api_requests_are_refused_before_parsing(make_client, install_fake):
    fake = install_fake(diag_json())
    client = make_client()
    response = client.post("/api/diagnose", content="x" * (MAX_BODY_BYTES + 1), headers={"content-type": "application/json"})
    assert response.status_code == 413 and "too large" in response.json()["detail"]
    assert fake.calls == 0
    assert client.post("/api/diagnose", json=body()).status_code == 200      # normal requests are unaffected


def test_largest_legitimate_request_fits_the_body_limit(make_client, install_fake):
    install_fake(diag_json(evidence=""))
    bangla = "আ" * 1200                                                       # 3 bytes per character in UTF-8
    response = make_client().post("/api/diagnose", json=body(recall_answer=bangla, twist_answer=bangla))
    assert response.status_code == 200


def test_gitignore_protects_secrets_and_generated_reports():
    lines = {line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    assert {".env", ".venv/", "eval/results.md"} <= lines


def test_runtime_requirements_do_not_include_test_tools():
    runtime = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "pytest" not in runtime and "-r requirements.txt" in dev and "pytest==" in dev
    assert "google-genai==" in runtime and "fastapi==" in runtime


def test_env_example_has_no_real_secret_and_names_the_model():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "GEMINI_API_KEY=your_api_key_here" in text
    assert "GEMINI_MODEL=gemini-3.6-flash" in text and "LIVE_QUESTION_LIMIT=30" in text