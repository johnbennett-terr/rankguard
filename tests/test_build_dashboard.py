"""Unit tests for scripts/build_dashboard.py. Builds from small sample
history, not the real docs/eval-history.jsonl.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import build_dashboard  # scripts/build_dashboard.py, sibling module  # noqa: E402

TWO_RUN_HISTORY = [
    {
        "timestamp": "2026-11-29T00:00:00+00:00",
        "git_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "recall": 0.5,
        "precision": 0.4,
        "false_positives": 2,
        "branches": {
            "title-removed": {"expected": 1, "hit": 0, "non_info_findings": 3},
        },
        "rule_hits": {},
    },
    {
        "timestamp": "2026-11-30T00:00:00+00:00",
        "git_sha": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        "recall": 1.0,
        "precision": 1.0,
        "false_positives": 0,
        "branches": {
            "title-removed": {"expected": 1, "hit": 1, "non_info_findings": 1},
            "control-content-edit": {"expected": 0, "hit": 0, "non_info_findings": 0},
        },
        "rule_hits": {"title_changed": 1},
    },
]


def test_build_dashboard_html_contains_branch_names():
    html = build_dashboard.build_dashboard_html(TWO_RUN_HISTORY)
    assert "title-removed" in html
    assert "control-content-edit" in html
    assert "<!DOCTYPE html>" in html


def test_build_dashboard_html_shows_latest_run_summary():
    html = build_dashboard.build_dashboard_html(TWO_RUN_HISTORY)
    assert "100%" in html  # latest recall and precision are both 1.0
    assert "bbbbbbbbbbbb" in html  # truncated git sha of the latest run


def test_single_run_history_does_not_crash():
    html = build_dashboard.build_dashboard_html([TWO_RUN_HISTORY[1]])
    assert "<!DOCTYPE html>" in html
    assert "title-removed" in html


def test_empty_history_renders_without_crashing():
    html = build_dashboard.build_dashboard_html([])
    assert "<!DOCTYPE html>" in html
    assert "No history yet." in html


def test_noise_column_computed_as_non_info_minus_expected():
    html = build_dashboard.build_dashboard_html(TWO_RUN_HISTORY)
    # latest run: title-removed has non_info_findings=1, expected=1 -> noise 0
    assert "<td>title-removed</td><td>1</td><td>1</td><td>1</td><td>0</td>" in html


def test_rule_coverage_table_marks_uncovered_rules():
    html = build_dashboard.build_dashboard_html(TWO_RUN_HISTORY)
    assert "uncovered" in html  # most real rules got 0 hits in this sample history
    assert "covered" in html  # title_changed got 1 hit


def test_load_history_handles_missing_file(tmp_path):
    assert build_dashboard.load_history(tmp_path / "does-not-exist.jsonl") == []


def test_load_history_parses_jsonl(tmp_path):
    path = tmp_path / "history.jsonl"
    path.write_text('{"a": 1}\n{"a": 2}\n', encoding="utf-8")
    assert build_dashboard.load_history(path) == [{"a": 1}, {"a": 2}]


@pytest.mark.parametrize("values", [[], [0.5], [0.1, 0.9, 0.4]])
def test_svg_line_chart_never_crashes(values):
    svg = build_dashboard._svg_line_chart(values, color="#000")
    assert svg  # either an <svg> or the "no history" message


def test_llm_cards_ok_and_blocked():
    llm = {
        "judge": {
            "status": "ok",
            "correct": 5,
            "total": 6,
            "consistency": 1.0,
            "runs": 3,
            "usage": {"cost_usd": 0.01},
        },
        "baseline": {"status": "ok", "top1": 19, "total": 21},
        "agent": {"status": "blocked", "reason": "Mistral returned 402"},
    }
    html_out = build_dashboard.build_dashboard_html(TWO_RUN_HISTORY, llm)
    assert "LLM layer (Phase 6-7)" in html_out
    assert "Judge accuracy" in html_out and "5/6" in html_out
    assert "Root cause top-1 (baseline)" in html_out and "19/21" in html_out
    assert "Root cause top-1 (agent)" in html_out and "blocked" in html_out
    assert "Patch fix rate" in html_out


def test_no_llm_results_no_llm_section():
    assert "LLM layer" not in build_dashboard.build_dashboard_html(TWO_RUN_HISTORY)
