"""Live check (PLAN 13.4 Done note): with RANKGUARD_ALLOW_PRIVATE=1
`rankguard serve`, a scripted httpx check (no browser) gets 200 for /,
/dashboard, /api/demo/noindex-added, and a live /api/diff between two
fixture servers returns the expected finding. Needs `fixture.py up` and a
real `rankguard serve` subprocess; excluded from plain pytest via -m live.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fixture as fixture_lib  # scripts/fixture.py, sibling module  # noqa: E402

REPO_ROOT = Path(__file__).parent.parent
SERVE_PORT = 8199
BASE_PORT = 3000
HEAD_PORT = 3001


def _wait_for_200(url: str, timeout: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(url, timeout=2.0).status_code < 500:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    return False


@pytest.mark.live
def test_playground_endpoints_and_live_diff():
    assert fixture_lib.prepare("master")
    assert fixture_lib.prepare("noindex-added")

    base_proc = fixture_lib.start_server("master", BASE_PORT)
    head_proc = fixture_lib.start_server("noindex-added", HEAD_PORT)

    env = os.environ.copy()
    env["RANKGUARD_ALLOW_PRIVATE"] = "1"
    serve_proc = subprocess.Popen(
        ["uv", "run", "rankguard", "serve", "--port", str(SERVE_PORT)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        assert fixture_lib.wait_for_http_200(f"http://localhost:{BASE_PORT}/", 60.0)
        assert fixture_lib.wait_for_http_200(f"http://localhost:{HEAD_PORT}/", 60.0)
        assert _wait_for_200(f"http://localhost:{SERVE_PORT}/healthz", 30.0)

        for path in ("/", "/dashboard", "/api/demo/noindex-added"):
            response = httpx.get(f"http://localhost:{SERVE_PORT}{path}", timeout=10.0)
            assert response.status_code == 200, f"{path} -> {response.status_code}: {response.text}"

        response = httpx.post(
            f"http://localhost:{SERVE_PORT}/api/diff",
            json={
                "base_url": f"http://localhost:{BASE_PORT}",
                "head_url": f"http://localhost:{HEAD_PORT}",
            },
            timeout=60.0,
        )
        assert response.status_code == 200, response.text
        findings = response.json()["findings"]
        assert any(
            f["rule_id"] == "robots_meta_changed" and f["page_path"] == "/blog" for f in findings
        )
    finally:
        # `uv run rankguard serve` wraps a child uvicorn process; plain
        # .terminate() only kills the `uv` wrapper on Windows and leaves
        # uvicorn running, so use the same taskkill-the-whole-tree helper
        # fixture.py already relies on for this exact reason.
        fixture_lib.kill_pid(serve_proc.pid)
        fixture_lib.kill_pid(head_proc.pid)
        fixture_lib.kill_pid(base_proc.pid)
