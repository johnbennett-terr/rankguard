"""Phase 8 eval harness: walks fixtures/regressions/, diffs baseline against
each regression branch, and asserts findings match expected.json.

The schema test here also validates `culprit_files` against the regression
branch's own commit (its diff against its parent), not a live two-dot diff
against `master`. Each branch has exactly one commit on top of whatever
master looked like when it was created, so at creation time
`git diff --name-only master <branch>` and `git diff --name-only <branch>~1
<branch>` are identical. But master keeps moving (every completed task adds
a docs/PROGRESS.md and docs/TASKS.md commit), so a live `master..branch`
diff would start including those unrelated doc files and break this test on
every future session even though nothing about the regression itself
changed. Comparing against the branch's own parent is stable regardless of
how far master has moved on.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import eval as eval_script  # scripts/eval.py, sibling module  # noqa: E402

REPO_ROOT = Path(__file__).parent.parent
REGRESSIONS_DIR = REPO_ROOT / "fixtures" / "regressions"


def _regression_dirs() -> list[Path]:
    if not REGRESSIONS_DIR.exists():
        return []
    return sorted(p for p in REGRESSIONS_DIR.iterdir() if p.is_dir())


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def _branch_culprit_files(branch: str) -> list[str]:
    output = _git("diff", "--name-only", f"{branch}~1", branch)
    return [line.strip() for line in output.splitlines() if line.strip()]


def _branch_exists(branch: str) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", branch],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


@pytest.mark.parametrize("regression_dir", _regression_dirs(), ids=lambda p: p.name)
def test_expected_json_is_well_formed(regression_dir: Path):
    expected = json.loads((regression_dir / "expected.json").read_text())
    slug = regression_dir.name

    assert expected["regression"] == slug
    assert expected["branch"] == f"regression/{slug}"
    assert isinstance(expected.get("labels"), list)
    assert isinstance(expected.get("culprit_files"), list) and expected["culprit_files"]
    assert isinstance(expected.get("must_not_flag"), list)

    if slug.startswith("control-"):
        assert expected["expected_findings"] == [] or expected["expected_findings"]
    else:
        assert expected["expected_findings"], (
            f"{slug} is not a control branch and must have expected_findings"
        )

    for finding in expected["expected_findings"]:
        assert finding["rule_id"]
        assert finding["page_path"]
        assert finding["severity"] in ("critical", "warning", "info")
        assert finding["message"]

    # Phase 6 judge benchmark branches: post-judge expectations, each
    # pointing at one of the branch's own deterministic findings.
    if slug.startswith("judge-"):
        after = expected.get("expected_after_judge")
        assert isinstance(after, list) and after, f"{slug} needs expected_after_judge"
        deterministic = {(f["rule_id"], f["page_path"]) for f in expected["expected_findings"]}
        for item in after:
            assert (item["rule_id"], item["page_path"]) in deterministic
            assert isinstance(item["severity"], list) and item["severity"]
            assert set(item["severity"]) <= {"critical", "warning", "info"}
    else:
        assert "expected_after_judge" not in expected


def test_judge_benchmark_has_the_six_spec_branches():
    judge_slugs = {p.name for p in _regression_dirs() if p.name.startswith("judge-")}
    assert judge_slugs == {
        "judge-title-reworded",
        "judge-title-keyword-lost",
        "judge-meta-rewrite-ok",
        "judge-meta-wrong-product",
        "judge-content-boilerplate-trim",
        "judge-content-substance-cut",
    }


@pytest.mark.parametrize("regression_dir", _regression_dirs(), ids=lambda p: p.name)
def test_culprit_files_match_branch_commit(regression_dir: Path):
    slug = regression_dir.name
    branch = f"regression/{slug}"
    if not _branch_exists(branch):
        pytest.skip(f"branch {branch} not present in this checkout")

    expected = json.loads((regression_dir / "expected.json").read_text())
    actual = sorted(_branch_culprit_files(branch))
    assert sorted(expected["culprit_files"]) == actual


@pytest.mark.live
def test_eval_recall_and_false_positives():
    """Full live eval: builds every variant, serves base+each head in turn,
    diffs, and checks the project's actual target (PLAN Phase 8): 100%
    recall on the 14 non-control branches, 0 false positives. Needs
    `npm`/`npx` on PATH and network access for the first `npm ci`; excluded
    from plain `pytest` runs via the `live` marker.
    """
    results = eval_script.run_eval()
    summary = results["summary"]

    missed = [(r["regression"], r["missed"]) for r in results["branches"] if r["missed"]]
    assert summary["recall"] == 1.0, f"missed findings: {missed}"

    false_positives = [
        (r["regression"], r["false_positives"]) for r in results["branches"] if r["false_positives"]
    ]
    assert summary["total_false_positives"] == 0, f"false positives: {false_positives}"
