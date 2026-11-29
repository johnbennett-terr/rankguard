"""Unit tests for scripts/eval.py's eval-history.jsonl writer. Pure (no
servers needed) — builds a fake `results` dict by hand rather than running
the live eval.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import eval as eval_script  # scripts/eval.py, sibling module  # noqa: E402

FAKE_RESULTS = {
    "branches": [
        {
            "regression": "title-removed",
            "expected_total": 1,
            "hit": 1,
            "hit_rule_ids": ["title_changed"],
            "missed": [],
            "false_positives": [],
            "non_info_findings": 1,
            "all_findings": 1,
        },
        {
            "regression": "control-content-edit",
            "expected_total": 0,
            "hit": 0,
            "hit_rule_ids": [],
            "missed": [],
            "false_positives": [],
            "non_info_findings": 0,
            "all_findings": 0,
        },
    ],
    "rule_hits": {"title_changed": 1},
    "summary": {
        "total_expected": 1,
        "total_hit": 1,
        "total_non_info_findings": 1,
        "recall": 1.0,
        "precision": 1.0,
        "total_false_positives": 0,
    },
}


def test_build_history_entry_shape():
    entry = eval_script.build_history_entry(FAKE_RESULTS, "2026-11-30T00:00:00+00:00", "abc123")

    assert entry["timestamp"] == "2026-11-30T00:00:00+00:00"
    assert entry["git_sha"] == "abc123"
    assert entry["recall"] == 1.0
    assert entry["precision"] == 1.0
    assert entry["false_positives"] == 0
    assert entry["branches"]["title-removed"] == {
        "expected": 1,
        "hit": 1,
        "non_info_findings": 1,
    }
    assert entry["rule_hits"] == {"title_changed": 1}


def test_append_history_writes_valid_jsonl_line(tmp_path):
    path = tmp_path / "eval-history.jsonl"
    entry = eval_script.build_history_entry(FAKE_RESULTS, "2026-11-30T00:00:00+00:00", "abc123")

    eval_script.append_history(entry, path=path)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == entry


def test_append_history_appends_not_overwrites(tmp_path):
    path = tmp_path / "eval-history.jsonl"
    entry = eval_script.build_history_entry(FAKE_RESULTS, "t1", "sha1")

    eval_script.append_history(entry, path=path)
    eval_script.append_history(entry, path=path)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2


def test_git_sha_returns_a_string():
    sha = eval_script._git_sha()
    assert isinstance(sha, str)
    assert sha
