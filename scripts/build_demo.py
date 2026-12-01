"""Builds web/demo/<slug>.json for every fixture regression/control branch:
precomputed findings + HTML report + description, so the playground's demo
mode works on any host with no live crawling. Reuses scripts/fixture.py
exactly the way scripts/eval.py does.

Run with `uv run python scripts/build_demo.py` (serves every variant), or
`uv run python scripts/build_demo.py --from-snapshots` to reuse the
snapshots the last `scripts/eval.py` run saved in .work/snapshots/.

Phase 6-7: each critical/warning finding gets a precomputed root cause -
the agent's answer when docs/eval-llm.json has a successful agent run,
otherwise the deterministic baseline (labelled as such). Judge verdicts
from a successful judge eval are attached to the judge-* branches. Nothing
is invented when an LLM eval was blocked; the payload's "llm" block says so.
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


def _llm_results() -> dict:
    path = REPO_ROOT / "docs" / "eval-llm.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def attach_precomputed(slug: str, findings, base_site, head_site, llm: dict) -> dict:
    """Attach root causes (agent if available, else baseline) and recorded
    judge verdicts. Returns the payload's "llm" status block."""
    import eval_llm

    from rankguard.agent.baseline import explain_baseline
    from rankguard.agent.run import select_for_explain
    from rankguard.agent.tools import RepoSandbox
    from rankguard.models import JudgeResult, RootCause, Severity, SuspectedFile

    agent = llm.get("agent") or {}
    judge = llm.get("judge") or {}
    status = {
        "judge": judge.get("status", "not run"),
        "agent": agent.get("status", "not run"),
    }
    if judge.get("status") != "ok" and judge.get("reason"):
        status["judge_reason"] = judge["reason"][:160]
    if agent.get("status") != "ok" and agent.get("reason"):
        status["agent_reason"] = agent["reason"][:160]

    if judge.get("status") == "ok":
        for case in judge.get("cases", []):
            if case["branch"] != slug or not case.get("detail", {}).get("severity"):
                continue
            for f in findings:
                if f.rule_id == case["rule_id"] and f.page_path == case["page_path"]:
                    d = case["detail"]
                    original = f.severity
                    f.severity = Severity(d["severity"])
                    f.judge = JudgeResult(
                        status="judged",
                        verdict=d.get("verdict"),
                        original_severity=original,
                        new_severity=f.severity,
                        rationale=d.get("rationale"),
                        model=judge.get("model"),
                    )

    agent_case = (
        next((c for c in agent.get("cases", []) if c["branch"] == slug), None)
        if agent.get("status") == "ok"
        else None
    )
    try:
        sb = RepoSandbox(
            eval_llm.head_checkout(slug), eval_llm.branch_diff(slug), base_site, head_site
        )
    except SystemExit:
        return status
    expected = eval_llm.load_expected(slug)
    target = eval_llm.target_finding(findings, expected) if expected["expected_findings"] else None
    for f in select_for_explain(findings, 5):
        if agent_case is not None and f is target:
            f.root_cause = RootCause(
                suspected_files=[SuspectedFile(path=p) for p in agent_case["ranked"]],
                explanation=agent_case.get("explanation", ""),
                patch=agent_case.get("patch"),
                patch_valid=agent_case.get("patch_valid"),
                confidence=agent_case.get("confidence", "low"),
                tool_calls=agent_case.get("tool_calls", 0),
            )
        else:
            f.root_cause = explain_baseline(f, sb)
    return status


def build_demo_from_snapshots() -> list[str]:
    import eval_llm

    llm = _llm_results()
    base_site = eval_llm.load_snapshot("master")
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    written = []
    for slug in fixture_lib.known_variant_slugs():
        expected = json.loads(
            (REGRESSIONS_DIR / slug / "expected.json").read_text(encoding="utf-8")
        )
        head_site = eval_llm.load_snapshot(slug)
        findings = diff_site(base_site, head_site, set(expected.get("labels", [])))
        llm_status = attach_precomputed(slug, findings, base_site, head_site, llm)
        meta = {
            "base_url": f"http://localhost:{BASE_PORT}",
            "head_url": f"http://localhost:{HEAD_PORT}",
            "generated_at": "",
        }
        payload = {
            "slug": slug,
            "description": expected.get("description", ""),
            "findings": [f.model_dump(mode="json") for f in findings],
            "html": render_html(findings, meta),
            "llm": llm_status,
        }
        (DEMO_DIR / f"{slug}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        written.append(slug)
    return written


def main() -> int:
    written = build_demo_from_snapshots() if "--from-snapshots" in sys.argv else build_demo()
    print(f"\nwrote {len(written)} demo files to {DEMO_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
