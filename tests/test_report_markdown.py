"""Golden-file tests for report/markdown.py and the JSON finding shape it pairs with."""

import json
from pathlib import Path

from rankguard.models import Finding, Severity
from rankguard.report.markdown import MAX_ROWS, render

GOLDEN_DIR = Path(__file__).parent / "data" / "golden"

SAMPLE_FINDINGS = [
    Finding(
        rule_id="title_changed",
        page_path="/",
        severity=Severity.CRITICAL,
        before="Acme Widgets",
        after="",
        message="Title tag removed",
    ),
    Finding(
        rule_id="meta_description_changed",
        page_path="/products/widget-a",
        severity=Severity.WARNING,
        before="A sturdy widget.",
        after=None,
        message="Meta description removed",
    ),
    Finding(
        rule_id="title_changed",
        page_path="/products/widget-c",
        severity=Severity.INFO,
        before="Widget C",
        after="Widget C Mini",
        message="Title text changed",
    ),
]


def test_markdown_matches_golden_file():
    expected = (GOLDEN_DIR / "sample_report.md").read_text(encoding="utf-8")
    assert render(SAMPLE_FINDINGS) == expected


def test_json_shape_matches_golden_file():
    expected = json.loads((GOLDEN_DIR / "sample_report.json").read_text(encoding="utf-8"))
    actual = [f.model_dump() for f in SAMPLE_FINDINGS]
    assert actual == expected


def test_no_findings_renders_clean_message():
    md = render([])
    assert "No SEO regressions detected." in md
    assert md.startswith("<!-- rankguard -->")


def test_findings_are_grouped_by_severity_critical_first():
    mixed = [
        Finding(rule_id="x", page_path="/a", severity=Severity.INFO, message="info one"),
        Finding(rule_id="x", page_path="/b", severity=Severity.CRITICAL, message="critical one"),
        Finding(rule_id="x", page_path="/c", severity=Severity.WARNING, message="warning one"),
    ]
    md = render(mixed)
    assert md.index("critical one") < md.index("warning one") < md.index("info one")


def test_more_than_max_rows_truncates_with_footer():
    many = [
        Finding(rule_id="x", page_path=f"/p{i}", severity=Severity.WARNING, message="m")
        for i in range(MAX_ROWS + 5)
    ]
    md = render(many)
    assert md.count("| x |") == MAX_ROWS
    assert "5 more in JSON." in md


def test_custom_marker_is_used():
    md = render(SAMPLE_FINDINGS, marker="<!-- custom-marker -->")
    assert md.startswith("<!-- custom-marker -->")


def test_related_paths_render_as_collapsible_detail():
    findings = [
        Finding(
            rule_id="internal_link_broken",
            page_path="/abuot",
            severity=Severity.CRITICAL,
            message="Internal link target returns 404 (linked from 2 pages)",
            related_paths=["/", "/about"],
        )
    ]
    md = render(findings)
    assert "<details><summary>2 related page(s)</summary>" in md
    assert "/, /about" in md
