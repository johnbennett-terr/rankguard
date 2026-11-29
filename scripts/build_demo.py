"""Builds web/demo/<slug>.json for every fixture regression/control branch:
precomputed findings + HTML report + description, so the playground's demo
mode works on any host with no live crawling. Reuses scripts/fixture.py
exactly the way scripts/eval.py does.

Run with `uv run python scripts/build_demo.py`.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

import fixture as fixture_lib  # scripts/fixture.py, sibling module  # noqa: E402

from rankguard.diff import diff_site  # noqa: E402
from rankguard.report.html import render_html  # noqa: E402
from rankguard.snapshot.capture import capture_site  # noqa: E402

REGRESSIONS_DIR = REPO_ROOT / "fixtures" / "regressions"
FIXTURE_PATHS = REPO_ROOT / "fixtures" / "paths.txt"
DEMO_DIR = REPO_ROOT / "web" / "demo"

BASE_PORT = 3000
HEAD_PORT = 3001
SERVER_TIMEOUT = 60.0


def _write_extra_paths_file(paths: set[str]) -> Path:
    paths_file = REPO_ROOT / ".work" / "demo_paths.txt"
    paths_file.parent.mkdir(parents=True, exist_ok=True)
    paths_file.write_text("\n".join(sorted(paths)), encoding="utf-8")
    return paths_file


def build_demo() -> list[str]:
    slugs = fixture_lib.known_variant_slugs()

    print("preparing master baseline...")
    if not fixture_lib.prepare("master"):
        raise SystemExit("failed to build master baseline")

    print("preparing every regression/control variant...")
    failed = [slug for slug in slugs if not fixture_lib.prepare(slug)]
    if failed:
        raise SystemExit(f"failed to build variants: {failed}")

    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    base_proc = fixture_lib.start_server("master", BASE_PORT)
    try:
        if not fixture_lib.wait_for_http_200(f"http://localhost:{BASE_PORT}/", SERVER_TIMEOUT):
            raise SystemExit("baseline server never came up")

        base_url = f"http://localhost:{BASE_PORT}"
        base_site = asyncio.run(capture_site(base_url, paths_file=FIXTURE_PATHS))
        extra_paths_file = _write_extra_paths_file(set(base_site.pages))

        for slug in slugs:
            print(f"building demo data for {slug}...")
            expected = json.loads(
                (REGRESSIONS_DIR / slug / "expected.json").read_text(encoding="utf-8")
            )
            head_proc = fixture_lib.start_server(slug, HEAD_PORT)
            try:
                head_url = f"http://localhost:{HEAD_PORT}"
                if not fixture_lib.wait_for_http_200(f"{head_url}/", SERVER_TIMEOUT):
                    raise SystemExit(f"{slug} server never came up")
                head_site = asyncio.run(capture_site(head_url, paths_file=extra_paths_file))
                findings = diff_site(base_site, head_site, set(expected.get("labels", [])))
            finally:
                fixture_lib.kill_pid(head_proc.pid)

            html = render_html(
                findings, {"base_url": base_url, "head_url": head_url, "generated_at": ""}
            )
            payload = {
                "slug": slug,
                "description": expected.get("description", ""),
                "findings": [f.model_dump() for f in findings],
                "html": html,
            }
            out_path = DEMO_DIR / f"{slug}.json"
            out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            written.append(slug)
    finally:
        fixture_lib.kill_pid(base_proc.pid)

    return written


def main() -> int:
    written = build_demo()
    print(f"\nwrote {len(written)} demo files to {DEMO_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
