"""Playground /api/diff with llm=true: judge only, at most 5 LLM calls per
job, the key never in a response. Crawling is monkeypatched out."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from rankguard.llm.client import FakeClient, MistralClient
from rankguard.models import PageSnapshot, SiteSnapshot
from rankguard.server import app as app_module

client = TestClient(app_module.app)
URL = "https://fixture.rankguard.dev"
DUMMY_KEY = "dummy-playground-key-NEVER-LEAK"


def _site(titles: dict[str, str]) -> SiteSnapshot:
    pages = {
        p: PageSnapshot(url=f"{URL}{p}", path=p, status_code=200, title=t)
        for p, t in titles.items()
    }
    return SiteSnapshot(base_url=URL, pages=pages, captured_at=datetime.now(UTC))


@pytest.fixture(autouse=True)
def _patched(monkeypatch):
    app_module._rate_limit_hits.clear()
    paths = [f"/p{i}" for i in range(7)]
    base = _site({p: f"Old {p}" for p in paths})
    head = _site({p: f"New {p}" for p in paths})
    sites = iter([base, head])

    async def fake_capture(url):
        return next(sites)

    monkeypatch.setattr(app_module.guard, "validate_pair", lambda a, b: None)
    monkeypatch.setattr(app_module, "guarded_capture_site", fake_capture)
    yield
    app_module._rate_limit_hits.clear()


def _keep(i=1):
    return {
        "verdicts": [
            {
                "id": i,
                "verdict": "keep",
                "new_severity": "warning",
                "intent_preserved": True,
                "keywords_lost": [],
                "rationale": "ok",
            }
        ]
    }


def test_llm_false_never_builds_a_client(monkeypatch):
    def boom(meter):  # pragma: no cover - must not run
        raise AssertionError("judge client built without llm=true")

    monkeypatch.setattr(app_module, "_build_playground_judge_client", boom)
    r = client.post("/api/diff", json={"base_url": URL, "head_url": URL})
    assert r.status_code == 200
    assert "llm_usage" not in r.json()


def test_llm_true_caps_calls_at_five(monkeypatch):
    fakes = []

    def build(meter):
        fakes.append(FakeClient(json_responses=[_keep()] * 10, meter=meter))
        return fakes[0]

    monkeypatch.setattr(app_module, "_build_playground_judge_client", build)
    r = client.post("/api/diff", json={"base_url": URL, "head_url": URL, "llm": True})
    assert r.status_code == 200
    body = r.json()
    assert body["llm_usage"]["calls"] == app_module.PLAYGROUND_MAX_LLM_CALLS == 5
    statuses = sorted(f["judge"]["status"] for f in body["findings"])
    assert statuses == ["budget", "budget"] + ["judged"] * 5


def test_llm_true_without_key_degrades(monkeypatch):
    monkeypatch.setattr(app_module, "_build_playground_judge_client", lambda meter: None)
    r = client.post("/api/diff", json={"base_url": URL, "head_url": URL, "llm": True})
    assert r.status_code == 200
    assert {f["judge"]["status"] for f in r.json()["findings"]} == {"unavailable"}


def test_llm_key_never_in_response_even_if_api_echoes_it(monkeypatch):
    def handler(request):
        return httpx.Response(401, json={"message": f"bad key {DUMMY_KEY}"})

    def build(meter):
        return MistralClient(
            model="mistral-small-latest",
            meter=meter,
            api_key=DUMMY_KEY,
            transport=httpx.MockTransport(handler),
            retries=0,
        )

    monkeypatch.setattr(app_module, "_build_playground_judge_client", build)
    r = client.post("/api/diff", json={"base_url": URL, "head_url": URL, "llm": True})
    assert r.status_code == 200
    assert DUMMY_KEY not in r.text
