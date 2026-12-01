"""FastAPI playground backend: POST /api/diff, GET /api/demo[/{slug}],
GET /healthz, and static serving of the playground/dashboard frontends.

Errors are always returned as clean JSON, never a stack trace: the two
expected failure modes (SSRF-guard rejection, crawl failure) are caught
explicitly, and a catch-all handler covers anything else.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from rankguard.config import load_config
from rankguard.diff import diff_site
from rankguard.llm.client import PROVIDERS, LLMError, make_client, provider_key_available
from rankguard.llm.usage import UsageMeter
from rankguard.report.html import render_html
from rankguard.server import guard
from rankguard.server.safe_capture import guarded_capture_site

ROOT = Path(__file__).resolve().parents[3]
WEB_DIR = ROOT / "web"
DEMO_DIR = WEB_DIR / "demo"

RATE_LIMIT_PER_HOUR = 5
RATE_LIMIT_WINDOW_S = 3600.0
MAX_CONCURRENT_JOBS = 2
# Playground runs the judge only (no repo exists for root cause), capped hard.
PLAYGROUND_MAX_LLM_CALLS = 5
PLAYGROUND_LLM_TIMEOUT_S = 8.0

app = FastAPI(title="RankGuard Playground")

_job_semaphore = asyncio.Semaphore(MAX_CONCURRENT_JOBS)
_rate_limit_hits: dict[str, deque] = defaultdict(deque)


class DiffRequest(BaseModel):
    base_url: str
    head_url: str
    labels: list[str] = []
    llm: bool = False


def _build_playground_judge_client(meter: UsageMeter):
    """Judge client for one playground job, or None when no key is configured.
    Short timeout, few retries: the whole job must stay near the 45 s budget.
    Tests monkeypatch this."""
    cfg = load_config(None)
    if not provider_key_available(cfg.llm.provider):
        return None
    from rankguard.llm.judge import PROMPT_VERSION

    client = make_client(
        cfg.llm.judge_model,
        meter,
        cache_dir=cfg.llm.cache_dir,
        prompt_version=PROMPT_VERSION,
        provider=cfg.llm.provider,
        reasoning_effort=cfg.llm.judge_reasoning_effort,
        max_tokens=cfg.llm.judge_max_tokens,
    )
    inner = getattr(client, "inner", client)
    inner._timeout = PLAYGROUND_LLM_TIMEOUT_S
    inner._retries = 1
    return client


def _run_playground_judge(findings, base_site, head_site) -> dict:
    from rankguard.llm.judge import judge_findings

    cfg = load_config(None)
    meter = UsageMeter(
        max_calls=PLAYGROUND_MAX_LLM_CALLS, max_cost_usd=cfg.llm.max_cost_usd_per_run
    )
    try:
        client = _build_playground_judge_client(meter)
    except LLMError:
        client = None
    judge_findings(findings, base_site, head_site, client, batch_size=cfg.llm.judge_batch_size)
    usage = meter.summary()
    return {"calls": usage.calls, "cache_hits": usage.cache_hits, "cost_usd": usage.cost_usd}


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_rate_limit(ip: str) -> None:
    now = time.monotonic()
    hits = _rate_limit_hits[ip]
    while hits and now - hits[0] > RATE_LIMIT_WINDOW_S:
        hits.popleft()
    if len(hits) >= RATE_LIMIT_PER_HOUR:
        raise HTTPException(
            status_code=429, detail=f"Rate limit exceeded: {RATE_LIMIT_PER_HOUR} diff jobs per hour"
        )
    hits.append(now)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"error": "Internal error"})


def _llm_key_in_env() -> bool:
    cls = PROVIDERS.get(load_config(None).llm.provider)
    return bool(cls and os.environ.get(cls.key_env))


@app.get("/healthz")
async def healthz() -> dict:
    return {
        "status": "ok",
        "llm": "available" if _llm_key_in_env() else "unavailable",
    }


@app.get("/", response_class=HTMLResponse)
async def playground_index() -> str:
    path = WEB_DIR / "playground" / "index.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Playground frontend not built yet")
    return path.read_text(encoding="utf-8")


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard_index() -> str:
    path = WEB_DIR / "dashboard" / "index.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Dashboard not built yet")
    return path.read_text(encoding="utf-8")


@app.get("/api/demo")
async def list_demo() -> list[dict]:
    if not DEMO_DIR.exists():
        return []
    results = []
    for demo_file in sorted(DEMO_DIR.glob("*.json")):
        data = json.loads(demo_file.read_text(encoding="utf-8"))
        results.append({"slug": data["slug"], "description": data.get("description", "")})
    return results


@app.get("/api/demo/{slug}")
async def get_demo(slug: str) -> dict:
    path = DEMO_DIR / f"{slug}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"No demo data for {slug!r}")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/api/diff")
async def api_diff(payload: DiffRequest, request: Request) -> dict:
    ip = _client_ip(request)
    _check_rate_limit(ip)

    try:
        guard.validate_pair(payload.base_url, payload.head_url)
    except guard.GuardError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    async with _job_semaphore:
        try:
            base_site = await guarded_capture_site(payload.base_url)
            head_site = await guarded_capture_site(payload.head_url)
        except guard.GuardError as exc:
            return JSONResponse(status_code=400, content={"error": str(exc)})
        except Exception:
            return JSONResponse(
                status_code=502, content={"error": "Failed to fetch one of the URLs"}
            )

        findings = diff_site(base_site, head_site, set(payload.labels))
        meta = {"base_url": payload.base_url, "head_url": payload.head_url}
        llm_usage = None
        if payload.llm:
            llm_usage = await asyncio.to_thread(
                _run_playground_judge, findings, base_site, head_site
            )
            meta["llm_usage"] = llm_usage
        html = render_html(findings, meta)

    body = {"findings": [f.model_dump(mode="json") for f in findings], "html": html}
    if llm_usage is not None:
        body["llm_usage"] = llm_usage
    return body
