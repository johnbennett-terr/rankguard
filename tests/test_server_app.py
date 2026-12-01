"""httpx TestClient tests for the FastAPI playground app. No real network
calls: /api/diff tests here only exercise the guard-rejection and
rate-limit paths (both fail before any crawling starts); a real
successful /api/diff run against live fixture servers is T13.4's
live-marked test.
"""

import pytest
from fastapi.testclient import TestClient

from rankguard.server import app as app_module

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    app_module._rate_limit_hits.clear()
    yield
    app_module._rate_limit_hits.clear()


@pytest.fixture
def demo_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "DEMO_DIR", tmp_path)
    return tmp_path


def test_healthz_ok():
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_healthz_reports_llm_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    response = client.get("/healthz")
    assert response.json()["llm"] == "unavailable"


def test_healthz_reports_llm_available_with_key(monkeypatch):
    # default provider is groq (Round 3 provider switch)
    monkeypatch.setenv("GROQ_API_KEY", "dummy-test-key")
    response = client.get("/healthz")
    assert response.json()["llm"] == "available"


def test_playground_index_404_when_not_built(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "WEB_DIR", tmp_path)
    response = client.get("/")
    assert response.status_code == 404


def test_dashboard_404_when_not_built(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "WEB_DIR", tmp_path)
    response = client.get("/dashboard")
    assert response.status_code == 404


def test_api_demo_empty_list_when_no_demo_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "DEMO_DIR", tmp_path / "does-not-exist")
    response = client.get("/api/demo")
    assert response.status_code == 200
    assert response.json() == []


def test_api_demo_lists_slug_and_description(demo_dir):
    (demo_dir / "title-removed.json").write_text(
        '{"slug": "title-removed", "description": "d", "findings": [], "html": "<p></p>"}',
        encoding="utf-8",
    )
    response = client.get("/api/demo")
    assert response.status_code == 200
    assert response.json() == [{"slug": "title-removed", "description": "d"}]


def test_api_demo_slug_404_when_missing(demo_dir):
    response = client.get("/api/demo/does-not-exist")
    assert response.status_code == 404


def test_api_demo_slug_returns_full_payload(demo_dir):
    (demo_dir / "title-removed.json").write_text(
        '{"slug": "title-removed", "description": "d", "findings": [{"x": 1}], "html": "<p></p>"}',
        encoding="utf-8",
    )
    response = client.get("/api/demo/title-removed")
    assert response.status_code == 200
    assert response.json()["findings"] == [{"x": 1}]


def test_api_diff_rejects_unrelated_domains():
    response = client.post(
        "/api/diff",
        json={"base_url": "https://example.com/", "head_url": "https://totally-different.org/"},
    )
    assert response.status_code == 400
    assert "error" in response.json()


def test_api_diff_rejects_disallowed_scheme():
    response = client.post(
        "/api/diff",
        json={"base_url": "ftp://example.com/", "head_url": "ftp://example.com/"},
    )
    assert response.status_code == 400


def test_api_diff_rate_limit_after_five_requests_per_hour():
    payload = {
        "base_url": "https://example.com/",
        "head_url": "https://totally-different.org/",
    }
    for _ in range(app_module.RATE_LIMIT_PER_HOUR):
        response = client.post("/api/diff", json=payload)
        assert response.status_code == 400  # guard rejection, but rate limit counts it

    response = client.post("/api/diff", json=payload)
    assert response.status_code == 429


def test_api_diff_validation_error_on_missing_fields():
    response = client.post("/api/diff", json={"base_url": "https://example.com/"})
    assert response.status_code == 422


def test_dummy_mistral_key_never_appears_in_any_response(monkeypatch, demo_dir):
    dummy_key = "mstrl_dummy_test_key_should_never_leak"
    monkeypatch.setenv("MISTRAL_API_KEY", dummy_key)
    monkeypatch.setenv("GROQ_API_KEY", dummy_key + "_groq")
    (demo_dir / "title-removed.json").write_text(
        '{"slug": "title-removed", "description": "d", "findings": [], "html": "<p></p>"}',
        encoding="utf-8",
    )

    responses = [
        client.get("/healthz"),
        client.get("/api/demo"),
        client.get("/api/demo/title-removed"),
        client.post(
            "/api/diff",
            json={"base_url": "https://example.com/", "head_url": "https://other.org/"},
        ),
    ]
    for response in responses:
        assert dummy_key not in response.text  # also covers the _groq variant
