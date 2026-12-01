"""Schema + cross-check tests for web/demo/*.json (built by
scripts/build_demo.py). No servers needed: validates the already-committed
files against fixtures/regressions/*/expected.json and .work/eval.json.
"""

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
DEMO_DIR = REPO_ROOT / "web" / "demo"
REGRESSIONS_DIR = REPO_ROOT / "fixtures" / "regressions"
EVAL_JSON = REPO_ROOT / ".work" / "eval.json"


def _demo_files() -> list[Path]:
    if not DEMO_DIR.exists():
        return []
    return sorted(DEMO_DIR.glob("*.json"))


def _known_slugs() -> list[str]:
    if not REGRESSIONS_DIR.exists():
        return []
    return sorted(p.name for p in REGRESSIONS_DIR.iterdir() if p.is_dir())


def test_one_demo_file_per_fixture_branch():
    # 16 original branches + 6 Phase 6 judge branches (Round 3)
    assert len(_demo_files()) == len(_known_slugs()) == 22


@pytest.mark.parametrize("slug", _known_slugs())
def test_every_known_slug_has_a_demo_file(slug):
    assert (DEMO_DIR / f"{slug}.json").exists()


@pytest.mark.parametrize("demo_file", _demo_files(), ids=lambda p: p.stem)
def test_demo_file_loads_and_has_expected_shape(demo_file):
    data = json.loads(demo_file.read_text(encoding="utf-8"))
    assert data["slug"] == demo_file.stem
    assert isinstance(data["description"], str)
    assert isinstance(data["findings"], list)
    assert "<!DOCTYPE html>" in data["html"]
    for finding in data["findings"]:
        assert finding["rule_id"]
        assert finding["page_path"]
        assert finding["severity"] in ("critical", "warning", "info")


@pytest.mark.parametrize("demo_file", _demo_files(), ids=lambda p: p.stem)
def test_demo_findings_match_expected_json_rule_ids(demo_file):
    """Every rule_id in expected_findings for this branch shows up in the
    demo file's findings (loose cross-check; exact glob/severity matching
    is scripts/eval.py's job, already covered by test_fixtures_eval.py).
    """
    slug = demo_file.stem
    expected = json.loads((REGRESSIONS_DIR / slug / "expected.json").read_text(encoding="utf-8"))
    demo = json.loads(demo_file.read_text(encoding="utf-8"))

    demo_rule_ids = {f["rule_id"] for f in demo["findings"]}
    for exp in expected["expected_findings"]:
        assert exp["rule_id"] in demo_rule_ids, (
            f"{slug}: expected rule {exp['rule_id']!r} missing from demo findings"
        )


@pytest.mark.skipif(not EVAL_JSON.exists(), reason=".work/eval.json not present this run")
@pytest.mark.parametrize("demo_file", _demo_files(), ids=lambda p: p.stem)
def test_demo_non_info_finding_count_matches_last_eval_run(demo_file):
    """Cross-check against the most recent scripts/eval.py run's per-branch
    non_info_findings count, when that file happens to exist (it's
    gitignored — this is a sanity check for whoever runs both scripts back
    to back locally, not a hard CI requirement).
    """
    eval_results = json.loads(EVAL_JSON.read_text(encoding="utf-8"))
    slug = demo_file.stem
    branch_result = next((b for b in eval_results["branches"] if b["regression"] == slug), None)
    if branch_result is None:
        pytest.skip(f"{slug} not present in .work/eval.json")

    demo = json.loads(demo_file.read_text(encoding="utf-8"))
    demo_non_info = sum(1 for f in demo["findings"] if f["severity"] != "info")
    assert demo_non_info == branch_result["non_info_findings"]
