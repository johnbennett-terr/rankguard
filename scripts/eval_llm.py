"""Phase 6/7 evals over the fixture benchmark: the LLM judge (T6.5), the
deterministic root-cause baseline (T7.2), the root-cause agent (T7.6) and
its patches (T7.4).

Works offline from the SiteSnapshots that `scripts/eval.py` saves in
.work/snapshots/ - run that first. Results go to docs/eval-llm.json (one
key per eval, committed) and are rendered into docs/eval-results.md.

    uv run python scripts/eval_llm.py judge [--runs 3] [--model M]
    uv run python scripts/eval_llm.py baseline
    uv run python scripts/eval_llm.py agent [--patches] [--model M]

Real API calls happen only in `judge` and `agent`. Every call is appended
to .work/llm-spend.jsonl; nothing runs once that ledger passes the round's
$3 cap. When the API is unusable (no key, billing error) the eval records
status "blocked" with the reason instead of a fake score.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

from rankguard.config import load_config  # noqa: E402
from rankguard.diff import diff_site  # noqa: E402
from rankguard.llm.client import LLMClient, LLMError, make_client  # noqa: E402
from rankguard.llm.judge import judge_findings  # noqa: E402
from rankguard.llm.usage import UsageMeter, ledger_total  # noqa: E402
from rankguard.models import Finding, SiteSnapshot  # noqa: E402

REGRESSIONS_DIR = REPO_ROOT / "fixtures" / "regressions"
SNAPSHOT_DIR = REPO_ROOT / ".work" / "snapshots"
RESULTS_LLM = REPO_ROOT / "docs" / "eval-llm.json"
LEDGER = REPO_ROOT / ".work" / "llm-spend.jsonl"
ROUND_CAP_USD = 3.0
EVAL_RUN_CAP_USD = 1.0

ClientFactory = Callable[[UsageMeter], LLMClient]


# --------------------------------------------------------------------------- io


def load_expected(slug: str) -> dict:
    return json.loads((REGRESSIONS_DIR / slug / "expected.json").read_text(encoding="utf-8"))


def all_slugs() -> list[str]:
    return sorted(p.name for p in REGRESSIONS_DIR.iterdir() if (p / "expected.json").exists())


def load_snapshot(slug: str, directory: Path = SNAPSHOT_DIR) -> SiteSnapshot:
    path = directory / f"{slug}.json"
    if not path.exists():
        raise SystemExit(f"missing {path}: run `uv run python scripts/eval.py` first")
    return SiteSnapshot.model_validate_json(path.read_text(encoding="utf-8"))


def load_results(path: Path = RESULTS_LLM) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_result(key: str, value: dict, path: Path = RESULTS_LLM) -> None:
    data = load_results(path)
    data[key] = value
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def spend_guard() -> str | None:
    """Reason to refuse real API calls, or None."""
    spent = ledger_total(LEDGER)
    if spent >= ROUND_CAP_USD:
        return f"round spend cap reached (${spent:.2f} >= ${ROUND_CAP_USD:.2f})"
    return None


def _matches(finding: Finding, rule_id: str, page_glob: str) -> bool:
    return finding.rule_id == rule_id and fnmatch.fnmatch(finding.page_path, page_glob)


# --------------------------------------------------------------------------- judge


def _blocked_reason(findings: list[Finding]) -> str | None:
    """If every judged finding came back unavailable, return the reason."""
    judged = [f for f in findings if f.judge is not None]
    if judged and all(f.judge.status == "unavailable" for f in judged):
        return judged[0].judge.rationale or "LLM unavailable"
    return None


def run_judge_eval(
    snapshots: dict[str, SiteSnapshot],
    expectations: dict[str, dict],
    client_factory: ClientFactory,
    runs: int = 3,
    meter: UsageMeter | None = None,
) -> dict:
    """Pure-ish core (no file I/O): scores the judge on every judge-* branch
    and re-checks recall on the other branches with the judge switched on."""
    meter = meter or UsageMeter()
    base = snapshots["master"]
    cases = []
    for slug in sorted(s for s in expectations if s.startswith("judge-")):
        exp = expectations[slug]
        target = exp["expected_after_judge"][0]
        severities: list[str | None] = []
        details = []
        for _ in range(runs):
            findings = diff_site(base, snapshots[slug], set(exp.get("labels", [])))
            judge_findings(findings, base, snapshots[slug], client_factory(meter))
            hit = next(
                (f for f in findings if _matches(f, target["rule_id"], target["page_path"])), None
            )
            if hit is None:
                severities.append(None)
                details.append({"status": "no deterministic finding"})
                continue
            reason = _blocked_reason([hit])
            if reason:
                return {"status": "blocked", "reason": reason, "generated_at": _now()}
            if hit.judge is not None and hit.judge.status == "budget":
                return {
                    "status": "blocked",
                    "reason": "eval budget reached",
                    "generated_at": _now(),
                }
            severities.append(hit.severity.value)
            details.append(
                {
                    "verdict": hit.judge.verdict if hit.judge else None,
                    "severity": hit.severity.value,
                    "rationale": hit.judge.rationale if hit.judge else None,
                }
            )
        first = severities[0] if severities else None
        majority = Counter(severities).most_common(1)[0][0] if severities else None
        cases.append(
            {
                "branch": slug,
                "rule_id": target["rule_id"],
                "page_path": target["page_path"],
                "expected": target["severity"],
                "runs": severities,
                "correct": first in target["severity"],
                "majority_correct": majority in target["severity"],
                "consistent": len(set(severities)) == 1,
                "detail": details[0] if details else {},
            }
        )

    # Guardrail: recall on every non-judge branch with the judge enabled.
    expected_total = hit_total = 0
    misses = []
    for slug in sorted(s for s in expectations if not s.startswith("judge-")):
        if slug not in snapshots:
            continue
        exp = expectations[slug]
        findings = diff_site(base, snapshots[slug], set(exp.get("labels", [])))
        judge_findings(findings, base, snapshots[slug], client_factory(meter))
        for e in exp["expected_findings"]:
            expected_total += 1
            if any(
                _matches(f, e["rule_id"], e["page_path"]) and f.severity == e["severity"]
                for f in findings
            ):
                hit_total += 1
            else:
                misses.append(f"{slug}: {e['rule_id']} {e['page_path']} {e['severity']}")

    n = len(cases)
    usage = meter.summary()
    return {
        "status": "ok",
        "generated_at": _now(),
        "runs": runs,
        "accuracy": sum(c["correct"] for c in cases) / n if n else 0.0,
        "correct": sum(c["correct"] for c in cases),
        "majority_correct": sum(c["majority_correct"] for c in cases),
        "consistency": sum(c["consistent"] for c in cases) / n if n else 0.0,
        "cases": cases,
        "total": n,
        "guardrail_recall": {"hit": hit_total, "expected": expected_total, "missed": misses},
        "usage": usage.model_dump(),
    }


def _judge_factory(cfg, model: str) -> ClientFactory:
    # No disk cache here: consistency needs independent calls.
    return lambda meter: make_client(
        model,
        meter,
        cache_dir=None,
        provider=cfg.llm.provider,
        reasoning_effort=cfg.llm.judge_reasoning_effort,
        max_tokens=cfg.llm.judge_max_tokens,
    )


def cmd_judge(args: argparse.Namespace) -> int:
    cfg = load_config(REPO_ROOT / "rankguard.yml")
    model = args.model or cfg.llm.judge_model
    reason = spend_guard()
    result: dict
    if reason:
        result = {"status": "blocked", "reason": reason, "generated_at": _now()}
    else:
        snapshots = {s: load_snapshot(s) for s in ["master", *all_slugs()]}
        expectations = {s: load_expected(s) for s in all_slugs()}
        meter = UsageMeter(max_cost_usd=EVAL_RUN_CAP_USD, ledger_path=LEDGER, ledger_tag="judge")
        try:
            factory = _judge_factory(cfg, model)
            factory(meter)  # fail fast with no key
            result = run_judge_eval(snapshots, expectations, factory, args.runs, meter)
        except LLMError as exc:
            result = {"status": "blocked", "reason": str(exc), "generated_at": _now()}
    result["model"] = f"{cfg.llm.provider}/{model}"
    save_result("judge", result)
    render_into_results_md()
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))
    return 0


# --------------------------------------------------------------------------- root cause


def git_out(*args: str) -> str:
    import subprocess

    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout


def branch_diff(slug: str) -> str:
    """The branch's own commit (stable however far master has moved)."""
    return git_out("diff", f"regression/{slug}~1", f"regression/{slug}")


def head_checkout(slug: str) -> Path:
    """The branch's worktree from scripts/fixture.py, verified at the branch tip."""
    wt = REPO_ROOT / ".work" / slug
    want = git_out("rev-parse", f"regression/{slug}").strip()
    if not wt.exists():
        raise SystemExit(f"missing worktree {wt}: run `uv run python scripts/eval.py` first")
    import subprocess

    have = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True
    ).stdout.strip()
    if have != want:
        raise SystemExit(f"{wt} is at {have[:8]}, expected {want[:8]}: rerun scripts/eval.py")
    return wt


def target_finding(findings: list[Finding], expected: dict) -> Finding | None:
    """The actual finding that corresponds to the branch's first expected one."""
    e = expected["expected_findings"][0]
    exact = [
        f
        for f in findings
        if _matches(f, e["rule_id"], e["page_path"]) and f.severity == e["severity"]
    ]
    loose = [f for f in findings if _matches(f, e["rule_id"], e["page_path"])]
    return (exact or loose or [None])[0]


def root_cause_cases(snapshots: dict[str, SiteSnapshot], expectations: dict[str, dict]):
    """(slug, finding, diff_text, culprit_files) for every branch with an
    expected finding."""
    base = snapshots["master"]
    for slug in sorted(expectations):
        exp = expectations[slug]
        if not exp["expected_findings"] or slug not in snapshots:
            continue
        findings = diff_site(base, snapshots[slug], set(exp.get("labels", [])))
        finding = target_finding(findings, exp)
        yield slug, finding, exp["culprit_files"]


def score_ranking(ranked: list[str], culprits: list[str]) -> tuple[bool, bool]:
    return (bool(ranked) and ranked[0] in culprits, any(p in culprits for p in ranked[:3]))


def run_baseline_eval(cases) -> dict:
    """cases: iterable of (slug, finding, sandbox, culprit_files)."""
    from rankguard.agent.baseline import explain_baseline

    rows = []
    for slug, finding, sb, culprits in cases:
        if finding is None:
            rows.append(
                {"branch": slug, "top1": False, "top3": False, "ranked": [], "note": "no finding"}
            )
            continue
        rc = explain_baseline(finding, sb)
        ranked = [s.path for s in rc.suspected_files]
        top1, top3 = score_ranking(ranked, culprits)
        rows.append(
            {
                "branch": slug,
                "rule_id": finding.rule_id,
                "culprits": culprits,
                "ranked": ranked,
                "changed_files": len(sb.diff),
                "top1": top1,
                "top3": top3,
            }
        )
    n = len(rows)
    t1 = sum(r["top1"] for r in rows)
    t3 = sum(r["top3"] for r in rows)
    multi = [r for r in rows if r.get("changed_files", 0) > 1]
    return {
        "status": "ok",
        "generated_at": _now(),
        "total": n,
        "top1": t1,
        "top3": t3,
        "top1_rate": t1 / n if n else 0.0,
        "top3_rate": t3 / n if n else 0.0,
        "multi_file_cases": len(multi),
        "multi_file_top1": sum(r["top1"] for r in multi),
        "cases": rows,
    }


def _sandbox_cases(snapshots, expectations):
    from rankguard.agent.tools import RepoSandbox

    base = snapshots["master"]
    for slug, finding, culprits in root_cause_cases(snapshots, expectations):
        sb = RepoSandbox(head_checkout(slug), branch_diff(slug), base, snapshots[slug])
        yield slug, finding, sb, culprits


def cmd_baseline(args: argparse.Namespace) -> int:
    snapshots = {s: load_snapshot(s) for s in ["master", *all_slugs()]}
    expectations = {s: load_expected(s) for s in all_slugs()}
    result = run_baseline_eval(_sandbox_cases(snapshots, expectations))
    save_result("baseline", result)
    render_into_results_md()
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))
    return 0


def run_agent_eval(cases, client_factory: ClientFactory, meter: UsageMeter, cfg=None) -> dict:
    """cases: iterable of (slug, finding, sandbox, culprit_files). Scores the
    agent exactly like the baseline (top-1/top-3) plus patch apply rate."""
    from rankguard.agent.patches import validator_for
    from rankguard.agent.root_cause import explain

    max_calls = cfg.llm.agent_max_tool_calls if cfg else 8
    max_tokens = cfg.llm.agent_max_tokens if cfg else 40_000
    rows = []
    for slug, finding, sb, culprits in cases:
        if finding is None:
            rows.append(
                {"branch": slug, "top1": False, "top3": False, "ranked": [], "note": "no finding"}
            )
            continue
        before = meter.summary()
        rc = explain(
            finding,
            sb,
            client_factory(meter),
            max_tool_calls=max_calls,
            max_tokens=max_tokens,
            validate_patch=validator_for(sb.root),
        )
        after = meter.summary()
        if rc.error and rc.error.startswith(("http_error", "unavailable", "budget")):
            return {"status": "blocked", "reason": rc.error, "generated_at": _now()}
        ranked = [f.path for f in rc.suspected_files]
        top1, top3 = score_ranking(ranked, culprits)
        rows.append(
            {
                "branch": slug,
                "rule_id": finding.rule_id,
                "culprits": culprits,
                "ranked": ranked,
                "top1": top1,
                "top3": top3,
                "confidence": rc.confidence,
                "explanation": rc.explanation,
                "patch": rc.patch,
                "patch_valid": rc.patch_valid,
                "tool_calls": rc.tool_calls,
                "error": rc.error,
                "calls": after.calls - before.calls,
                "tokens": (after.prompt_tokens + after.completion_tokens)
                - (before.prompt_tokens + before.completion_tokens),
                "cost_usd": after.cost_usd - before.cost_usd,
                "latency_s": after.latency_s - before.latency_s,
            }
        )
    n = len(rows)
    t1 = sum(r["top1"] for r in rows)
    t3 = sum(r["top3"] for r in rows)
    usage = meter.summary()
    return {
        "status": "ok",
        "generated_at": _now(),
        "total": n,
        "top1": t1,
        "top3": t3,
        "top1_rate": t1 / n if n else 0.0,
        "top3_rate": t3 / n if n else 0.0,
        "patch_apply": sum(1 for r in rows if r.get("patch_valid")),
        "avg_tool_calls": sum(r.get("tool_calls", 0) for r in rows) / n if n else 0.0,
        "cost_per_finding_usd": usage.cost_usd / n if n else 0.0,
        "cases": rows,
        "usage": usage.model_dump(),
    }


def cmd_agent(args: argparse.Namespace) -> int:
    from rankguard.agent.root_cause import PROMPT_VERSION

    cfg = load_config(REPO_ROOT / "rankguard.yml")
    model = args.model or cfg.llm.agent_model
    reason = spend_guard()
    if reason:
        result: dict = {"status": "blocked", "reason": reason, "generated_at": _now()}
    else:
        snapshots = {s: load_snapshot(s) for s in ["master", *all_slugs()]}
        expectations = {s: load_expected(s) for s in all_slugs()}
        meter = UsageMeter(max_cost_usd=EVAL_RUN_CAP_USD, ledger_path=LEDGER, ledger_tag="agent")

        def factory(m: UsageMeter) -> LLMClient:
            return make_client(
                model,
                m,
                cache_dir=REPO_ROOT / cfg.llm.cache_dir,
                prompt_version=PROMPT_VERSION,
                provider=cfg.llm.provider,
                reasoning_effort=cfg.llm.agent_reasoning_effort,
                max_tokens=cfg.llm.agent_max_tokens_per_turn,
            )

        try:
            factory(meter)  # fail fast with no key
            result = run_agent_eval(_sandbox_cases(snapshots, expectations), factory, meter, cfg)
        except LLMError as exc:
            result = {"status": "blocked", "reason": str(exc), "generated_at": _now()}
    result["model"] = f"{cfg.llm.provider}/{model}"
    save_result("agent", result)
    render_into_results_md()
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))
    return 0


# --------------------------------------------------------------------------- patch fix rate

PATCH_PORT = 3002


def _rmtree(path: Path) -> None:
    import os
    import shutil
    import stat

    def make_writable(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        shutil.rmtree(path, onexc=make_writable)


def remove_worktree(path: Path) -> None:
    import subprocess

    subprocess.run(
        ["git", "worktree", "remove", "--force", str(path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    _rmtree(path)  # node_modules/.next leftovers git may refuse to delete
    subprocess.run(["git", "worktree", "prune"], cwd=REPO_ROOT, capture_output=True, text=True)


def _keys(findings: list[Finding]) -> set[tuple[str, str]]:
    return {(f.rule_id, f.page_path) for f in findings}


def patch_fix_case(slug: str, patch: str, snapshots: dict, expected: dict) -> dict:
    """Apply `patch` to a fresh worktree of the branch, build, serve, re-diff.

    fixed = the target finding is gone; new_findings = (rule, page) pairs
    that were not in the unpatched branch's findings. The worktree is
    always removed afterwards.
    """
    import asyncio
    import subprocess

    import fixture as fixture_lib

    from rankguard.agent.patches import apply_patch
    from rankguard.snapshot.capture import capture_site

    variant = f"patch-{slug}"
    wt = REPO_ROOT / ".work" / variant
    remove_worktree(wt)
    base = snapshots["master"]
    labels = set(expected.get("labels", []))
    before = diff_site(base, snapshots[slug], labels)
    target = target_finding(before, expected)
    out: dict = {"branch": slug, "applied": False, "fixed": False, "new_findings": []}
    proc = None
    try:
        git_out("worktree", "add", "--detach", str(wt), f"regression/{slug}")
        ok, msg = apply_patch(patch, wt)
        out["applied"] = ok
        if not ok:
            out["error"] = msg
            return out
        site = wt / "fixtures" / "site"
        npm = fixture_lib.npm_exe()
        for cmd in ([npm, "ci", "--prefer-offline"], [npm, "run", "build"]):
            r = subprocess.run(cmd, cwd=site, capture_output=True, text=True, errors="replace")
            if r.returncode != 0:
                out["error"] = f"{' '.join(cmd[1:])} failed"
                return out
        proc = fixture_lib.start_server(variant, PATCH_PORT)
        url = f"http://localhost:{PATCH_PORT}"
        if not fixture_lib.wait_for_http_200(f"{url}/", 60):
            out["error"] = "patched site never came up"
            return out
        paths_file = REPO_ROOT / ".work" / "patch_paths.txt"
        paths_file.write_text("\n".join(sorted(base.pages)), encoding="utf-8")
        patched = asyncio.run(capture_site(url, paths_file=paths_file))
        after = diff_site(base, patched, labels)
        gone = target is not None and (target.rule_id, target.page_path) not in _keys(after)
        out["fixed"] = gone
        out["new_findings"] = sorted(f"{r} {p}" for r, p in _keys(after) - _keys(before))
        return out
    finally:
        if proc is not None:
            fixture_lib.kill_pid(proc.pid)
        remove_worktree(wt)


def oracle_patch(slug: str) -> str:
    """The exact reverse of the branch commit: a known-good fix, used to
    validate the fix-rate pipeline itself."""
    return git_out("diff", f"regression/{slug}", f"regression/{slug}~1")


def cmd_patches(args: argparse.Namespace) -> int:
    snapshots = {s: load_snapshot(s) for s in ["master", *all_slugs()]}
    expectations = {s: load_expected(s) for s in all_slugs()}
    if args.oracle:
        slugs = [s for s in all_slugs() if expectations[s]["expected_findings"]]
        if args.only:
            slugs = [s for s in slugs if s in args.only]
        patches = {s: oracle_patch(s) for s in slugs[: args.limit or None]}
        key = "patches_oracle"
    else:
        agent = load_results().get("agent") or {}
        if agent.get("status") != "ok":
            print("no agent results to validate (agent eval blocked or not run)")
            return 0
        patches = {c["branch"]: c["patch"] for c in agent["cases"] if c.get("patch")}
        key = "patches_agent"
    rows = []
    for slug, patch in patches.items():
        print(f"patch fix check: {slug} ...")
        rows.append(patch_fix_case(slug, patch, snapshots, expectations[slug]))
    result = {
        "status": "ok",
        "generated_at": _now(),
        "total": len(rows),
        "applied": sum(r["applied"] for r in rows),
        "fixed": sum(r["fixed"] for r in rows),
        "fixed_clean": sum(r["fixed"] and not r["new_findings"] for r in rows),
        "cases": rows,
    }
    save_result(key, result)
    render_into_results_md()
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, indent=2))
    leftovers = [p.name for p in (REPO_ROOT / ".work").glob("patch-*")]
    if leftovers:
        print(f"WARNING: leftover patch worktrees: {leftovers}")
        return 1
    return 0


# --------------------------------------------------------------------------- render


def render_llm_sections(results: dict) -> str:
    """Markdown for docs/eval-results.md (appended after the deterministic part)."""
    if not results:
        return ""
    lines = ["", "## LLM layer (Phase 6-7)", ""]
    judge = results.get("judge")
    if judge:
        lines += [f"### Judge ({judge.get('model', '?')})", ""]
        if judge.get("status") != "ok":
            lines += [f"**Blocked:** {judge.get('reason')} ({judge.get('generated_at')})", ""]
        else:
            g = judge["guardrail_recall"]
            u = judge["usage"]
            lines += [
                f"- Verdict accuracy: {judge['correct']}/{judge['total']} "
                f"(majority of {judge['runs']} runs: {judge['majority_correct']}/{judge['total']})",
                f"- Consistency ({judge['runs']} runs agree): {judge['consistency']:.0%}",
                f"- Recall on the other branches with the judge on: {g['hit']}/{g['expected']}",
                f"- Cost: {u['calls']} calls, {u['prompt_tokens']}+{u['completion_tokens']} "
                f"tokens, ~${u['cost_usd']:.4f}, {u['latency_s']:.1f}s",
                "",
                "| Branch | Expected | Runs | Correct |",
                "|---|---|---|---|",
            ]
            for c in judge["cases"]:
                lines.append(
                    f"| {c['branch']} | {' or '.join(c['expected'])} | "
                    f"{', '.join(str(r) for r in c['runs'])} | {'yes' if c['correct'] else 'no'} |"
                )
            lines.append("")
    for key, title in (
        ("patches_oracle", "Patch pipeline check (oracle = reverse of the branch commit)"),
        ("patches_agent", "Agent patches applied in temp worktrees"),
    ):
        block = results.get(key)
        if block and block.get("status") == "ok":
            lines += [
                f"### {title}",
                "",
                f"- Applied: {block['applied']}/{block['total']}; finding gone: "
                f"{block['fixed']}/{block['total']}; gone with no new findings: "
                f"{block['fixed_clean']}/{block['total']}",
                "",
            ]
    for key, title in (
        ("baseline", "Root cause: deterministic baseline"),
        ("agent", "Root cause: agent"),
    ):
        block = results.get(key)
        if not block:
            continue
        lines += [f"### {title}", ""]
        if block.get("status") != "ok":
            lines += [f"**Blocked:** {block.get('reason')} ({block.get('generated_at')})", ""]
            continue
        lines += [
            f"- Top-1 file accuracy: {block['top1']}/{block['total']} ({block['top1_rate']:.0%})",
            f"- Top-3 file accuracy: {block['top3']}/{block['total']} ({block['top3_rate']:.0%})",
        ]
        if "multi_file_cases" in block:
            lines.append(
                f"- Branches whose commit touches more than one file: "
                f"{block['multi_file_cases']} (top-1 on those: {block['multi_file_top1']})"
            )
        if "patch_apply" in block:
            fixed = (results.get("patches_agent") or {}).get("fixed_clean", "-")
            lines.append(
                f"- Patch apply rate (`git apply --check`): {block['patch_apply']}/{block['total']}"
                f"; fix rate (finding gone, nothing new): {fixed}/{block['total']}"
            )
        if "usage" in block:
            u = block["usage"]
            lines.append(
                f"- Cost: {u['calls']} calls, {u['prompt_tokens']}+{u['completion_tokens']} "
                f"tokens, ~${u['cost_usd']:.4f} (~${block.get('cost_per_finding_usd', 0):.4f}"
                f"/finding), avg {block.get('avg_tool_calls', 0):.1f} tool calls"
            )
        lines.append("")
    lines += side_by_side(results)
    return "\n".join(lines)


def side_by_side(results: dict) -> list[str]:
    """Agent vs baseline per branch (agent column says why when blocked)."""
    base = results.get("baseline") or {}
    if base.get("status") != "ok":
        return []
    agent = results.get("agent") or {}
    agent_ok = agent.get("status") == "ok"
    by_branch = {c["branch"]: c for c in agent.get("cases", [])} if agent_ok else {}
    agent_col = "Agent top-1" if agent_ok else "Agent top-1 (blocked)"
    out = [
        "### Root cause: agent vs baseline",
        "",
        f"| Branch | Culprit file(s) | Baseline top-1 | {agent_col} |",
        "|---|---|---|---|",
    ]
    for c in base["cases"]:
        a = by_branch.get(c["branch"])
        if a is not None:
            agent_cell = f"{'yes' if a['top1'] else 'no'} ({(a['ranked'] or ['-'])[0]})"
        else:
            agent_cell = "-"
        culprits = ", ".join(f"`{p}`" for p in c.get("culprits", []))
        top = (c["ranked"] or ["-"])[0]
        out.append(
            f"| {c['branch']} | {culprits} | {'yes' if c['top1'] else 'no'} (`{top}`) "
            f"| {agent_cell} |"
        )
    totals_agent = f"{agent['top1']}/{agent['total']}" if agent_ok else "blocked"
    out += ["", f"Top-1 totals: baseline {base['top1']}/{base['total']}, agent {totals_agent}.", ""]
    return out


def render_into_results_md(path: Path | None = None) -> None:
    path = path or (REPO_ROOT / "docs" / "eval-results.md")
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    marker = "\n## LLM layer (Phase 6-7)"
    if marker in text:
        text = text[: text.index(marker)].rstrip() + "\n"
    path.write_text(text + render_llm_sections(load_results()), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("judge")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--model")
    p.set_defaults(func=cmd_judge)
    sub.add_parser("baseline").set_defaults(func=cmd_baseline)
    pa = sub.add_parser("agent")
    pa.add_argument("--model")
    pa.set_defaults(func=cmd_agent)
    pp = sub.add_parser("patches")
    pp.add_argument(
        "--oracle", action="store_true", help="validate the pipeline with reverse diffs"
    )
    pp.add_argument("--limit", type=int, default=0)
    pp.add_argument("--only", nargs="*")
    pp.set_defaults(func=cmd_patches)
    sub.add_parser("render").set_defaults(func=lambda a: render_into_results_md() or 0)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
