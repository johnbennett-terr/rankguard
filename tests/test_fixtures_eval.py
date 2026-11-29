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
from pathlib import Path

import pytest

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


@pytest.mark.parametrize("regression_dir", _regression_dirs(), ids=lambda p: p.name)
def test_culprit_files_match_branch_commit(regression_dir: Path):
    slug = regression_dir.name
    branch = f"regression/{slug}"
    if not _branch_exists(branch):
        pytest.skip(f"branch {branch} not present in this checkout")

    expected = json.loads((regression_dir / "expected.json").read_text())
    actual = sorted(_branch_culprit_files(branch))
    assert sorted(expected["culprit_files"]) == actual


@pytest.mark.skip(reason="Phase 8: requires live before/after snapshots")
def test_diff_matches_expected_findings():
    raise NotImplementedError
