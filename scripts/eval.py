"""Phase 8 eval harness: benchmarks rankguard's rules against every fixture
regression branch's expected.json ground truth.

Run with `uv run python scripts/eval.py`. Builds every variant (via
scripts/fixture.py), serves the baseline once, then for each
regression/control branch: serves it, snapshots both sides, runs
diff_site(), matches findings against expected_findings (rule_id +
page_path glob + severity), and tallies false positives from
must_not_flag paths and the control-content-edit branch. Writes
docs/eval-results.md and .work/eval.json.
"""

from __future__ import annotations

import asyncio
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

import fixture as fixture_lib  # scripts/fixture.py, sibling module  # noqa: E402

from rankguard.diff import diff_site  # noqa: E402
from rankguard.models import Finding  # noqa: E402
from rankguard.snapshot.capture import capture_site  # noqa: E402

REGRESSIONS_DIR = REPO_ROOT / "fixtures" / "regressions"
FIXTURE_PATHS = REPO_ROOT / "fixtures" / "paths.txt"
RESULTS_MD = REPO_ROOT / "docs" / "eval-results.md"
RESULTS_JSON = REPO_ROOT / ".work" / "eval.json"
HISTORY_JSONL = REPO_ROOT / "docs" / "eval-history.jsonl"
SNAPSHOT_DIR = REPO_ROOT / ".work" / "snapshots"

BASE_PORT = 3000
HEAD_PORT = 3001
SERVER_TIMEOUT = 60.0


def _load_expected(slug: str) -> dict:
    return json.loads((REGRESSIONS_DIR / slug / "expected.json").read_text(encoding="utf-8"))


def _finding_matches(finding: Finding, expected: dict) -> bool:
    return (
        finding.rule_id == expected["rule_id"]
        and finding.severity == expected["severity"]
        and fnmatch.fnmatch(finding.page_path, expected["page_path"])
    )


def _match_branch(findings: list[Finding], expected: dict) -> dict:
    hits = []
    missed = []
    for exp in expected["expected_findings"]:
        match = next((f for f in findings if _finding_matches(f, exp)), None)
        if match is not None:
            hits.append(exp)
        else:
            missed.append(exp)

    false_positives = [
        f
        for f in findings
        if any(fnmatch.fnmatch(f.page_path, pattern) for pattern in expected["must_not_flag"])
    ]
    if expected["regression"] == "control-content-edit":
        false_positives += [f for f in findings if f.severity != "info"]

    non_info_count = sum(1 for f in findings if f.severity != "info")

    return {
        "regression": expected["regression"],
        "expected_total": len(expected["expected_findings"]),
        "hit": len(hits),
        "hit_rule_ids": [h["rule_id"] for h in hits],
        "missed": [f"{m['rule_id']} {m['page_path']} {m['severity']}" for m in missed],
        "false_positives": [f"{f.rule_id} {f.page_path} {f.severity}" for f in false_positives],
        "non_info_findings": non_info_count,
        "all_findings": len(findings),
    }


def _write_extra_paths_file(paths: set[str]) -> Path:
    paths_file = REPO_ROOT / ".work" / "eval_paths.txt"
    paths_file.parent.mkdir(parents=True, exist_ok=True)
    paths_file.write_text("\n".join(sorted(paths)), encoding="utf-8")
    return paths_file


def run_eval() -> dict:
    slugs = fixture_lib.known_variant_slugs()

    print("preparing master baseline...")
    if not fixture_lib.prepare("master"):
        raise SystemExit("failed to build master baseline")

    print("preparing every regression/control variant...")
    failed = [slug for slug in slugs if not fixture_lib.prepare(slug)]
    if failed:
        raise SystemExit(f"failed to build variants: {failed}")

    base_proc = fixture_lib.start_server("master", BASE_PORT)
    try:
        if not fixture_lib.wait_for_http_200(f"http://localhost:{BASE_PORT}/", SERVER_TIMEOUT):
            raise SystemExit("baseline server never came up")

        # fixtures/paths.txt lists every known fixture route, including
        # /old-products — a redirect that's intentionally not linked from
        # any page or listed in the sitemap, so the crawl+sitemap union
        # alone would never discover it on either side.
        base_url = f"http://localhost:{BASE_PORT}"
        base_site = asyncio.run(capture_site(base_url, paths_file=FIXTURE_PATHS))
        _save_snapshot("master", base_site)
        extra_paths_file = _write_extra_paths_file(set(base_site.pages))

        branch_results = []
        for slug in slugs:
            print(f"evaluating {slug}...")
            expected = _load_expected(slug)
            head_proc = fixture_lib.start_server(slug, HEAD_PORT)
            try:
                head_url = f"http://localhost:{HEAD_PORT}"
                if not fixture_lib.wait_for_http_200(f"{head_url}/", SERVER_TIMEOUT):
                    raise SystemExit(f"{slug} server never came up")
                head_site = asyncio.run(capture_site(head_url, paths_file=extra_paths_file))
                _save_snapshot(slug, head_site)
                findings = diff_site(base_site, head_site, set(expected.get("labels", [])))
            finally:
                fixture_lib.kill_pid(head_proc.pid)

            branch_results.append(_match_branch(findings, expected))
    finally:
        fixture_lib.kill_pid(base_proc.pid)

    return summarize(branch_results)


def _save_snapshot(slug: str, site) -> None:
    """Keep every captured SiteSnapshot so the judge/agent evals can rerun
    offline (`--from-snapshots`) without rebuilding or serving anything."""
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    (SNAPSHOT_DIR / f"{slug}.json").write_text(site.model_dump_json(), encoding="utf-8")


def is_judge_branch(slug: str) -> bool:
    return slug.startswith("judge-")


def _summary(branch_results: list[dict]) -> dict:
    total_expected = sum(r["expected_total"] for r in branch_results)
    total_hit = sum(r["hit"] for r in branch_results)
    total_non_info = sum(r["non_info_findings"] for r in branch_results)
    total_false_positives = sum(len(r["false_positives"]) for r in branch_results)
    recall = total_hit / total_expected if total_expected else 1.0
    # Precision counts every finding (info included) in the denominator, so an
    # expected info-level hit (control-intended-title) cannot push it above 100%.
    total_all = sum(r["all_findings"] for r in branch_results)
    precision = total_hit / total_all if total_all else 1.0
    return {
        "branches": len(branch_results),
        "total_expected": total_expected,
        "total_hit": total_hit,
        "total_non_info_findings": total_non_info,
        "recall": recall,
        "precision": precision,
        "total_false_positives": total_false_positives,
    }


def summarize(branch_results: list[dict]) -> dict:
    """Overall summary plus the original 16 branches on their own (the
    Phase 6 judge branches are scored deterministically too, but the
    "recall stays 16/16" guardrail is about the originals)."""
    rule_hits: dict[str, int] = {}
    for r in branch_results:
        for rule_id in r["hit_rule_ids"]:
            rule_hits[rule_id] = rule_hits.get(rule_id, 0) + 1
    originals = [r for r in branch_results if not is_judge_branch(r["regression"])]
    return {
        "branches": branch_results,
        "rule_hits": rule_hits,
        "summary": _summary(branch_results),
        "summary_original": _summary(originals),
    }


def _git_sha() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def build_history_entry(results: dict, generated_at: str, git_sha: str) -> dict:
    """One JSON-serializable record of an eval run, for docs/eval-history.jsonl."""
    s = results["summary"]
    return {
        "timestamp": generated_at,
        "git_sha": git_sha,
        "recall": s["recall"],
        "precision": s["precision"],
        "false_positives": s["total_false_positives"],
        "branches": {
            r["regression"]: {
                "expected": r["expected_total"],
                "hit": r["hit"],
                "non_info_findings": r["non_info_findings"],
            }
            for r in results["branches"]
        },
        "rule_hits": results["rule_hits"],
    }


def append_history(entry: dict, path: Path = HISTORY_JSONL) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def render_markdown(results: dict, generated_at: str) -> str:
    lines = [
        "# RankGuard eval results",
        "",
        f"Generated: {generated_at}",
        "",
        "| Branch | Expected | Hit | Missed | False positives |",
        "|---|---|---|---|---|",
    ]
    for r in results["branches"]:
        lines.append(
            f"| {r['regression']} | {r['expected_total']} | {r['hit']} "
            f"| {len(r['missed'])} | {len(r['false_positives'])} |"
        )

    s = results["summary"]
    lines += [
        "",
        "## Totals",
        "",
        f"- Recall: {s['total_hit']}/{s['total_expected']} ({s['recall']:.0%})",
        f"- Precision: {s['precision']:.0%}",
        f"- False positives: {s['total_false_positives']}",
    ]
    o = results.get("summary_original")
    if o and o["branches"] != s.get("branches"):
        lines += [
            f"- Original {o['branches']} branches only: recall "
            f"{o['total_hit']}/{o['total_expected']} ({o['recall']:.0%}), "
            f"precision {o['precision']:.0%}, false positives {o['total_false_positives']}",
        ]

    missed_branches = [r for r in results["branches"] if r["missed"]]
    if missed_branches:
        lines += ["", "## Missed findings", ""]
        for r in missed_branches:
            for m in r["missed"]:
                lines.append(f"- `{r['regression']}`: {m}")

    fp_branches = [r for r in results["branches"] if r["false_positives"]]
    if fp_branches:
        lines += ["", "## False positives", ""]
        for r in fp_branches:
            for fp in r["false_positives"]:
                lines.append(f"- `{r['regression']}`: {fp}")

    return "\n".join(lines) + "\n"


def main() -> int:
    from datetime import UTC, datetime

    results = run_eval()
    generated_at = datetime.now(UTC).isoformat()

    RESULTS_JSON.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")

    RESULTS_MD.write_text(render_markdown(results, generated_at), encoding="utf-8")
    import eval_llm  # scripts/eval_llm.py: re-append the Phase 6-7 sections

    eval_llm.render_into_results_md(RESULTS_MD)

    history_entry = build_history_entry(results, generated_at, _git_sha())
    append_history(history_entry)

    s = results["summary"]
    print(f"\nRecall: {s['total_hit']}/{s['total_expected']} ({s['recall']:.0%})")
    print(f"Precision: {s['precision']:.0%}")
    print(f"False positives: {s['total_false_positives']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
