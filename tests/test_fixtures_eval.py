"""Phase 8 eval harness: walks fixtures/regressions/, diffs baseline against
each regression branch, and asserts findings match expected.json.

Stub — real implementation lands in Phase 8 once diff_site() and the CLI
can run against two live (or checked-out + served) copies of fixtures/site.
"""

import json
from pathlib import Path

import pytest

REGRESSIONS_DIR = Path(__file__).parent.parent / "fixtures" / "regressions"


def _regression_dirs() -> list[Path]:
    if not REGRESSIONS_DIR.exists():
        return []
    return sorted(p for p in REGRESSIONS_DIR.iterdir() if p.is_dir())


@pytest.mark.parametrize("regression_dir", _regression_dirs(), ids=lambda p: p.name)
def test_expected_json_is_well_formed(regression_dir: Path):
    expected = json.loads((regression_dir / "expected.json").read_text())
    assert expected["regression"] == regression_dir.name
    assert expected["branch"] == f"regression/{regression_dir.name}"
    assert expected["expected_findings"]


@pytest.mark.skip(reason="Phase 8: requires live before/after snapshots")
def test_diff_matches_expected_findings():
    raise NotImplementedError
