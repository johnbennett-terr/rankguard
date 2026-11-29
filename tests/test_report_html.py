"""Tests for report/html.py: golden file, no external assets, HTML escaping,
and the presence of the client-side filter/search controls.
"""

import re
from pathlib import Path

from rankguard.models import Finding, Severity
from rankguard.report.html import render_html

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
        rule_id="internal_link_broken",
        page_path="/abuot",
        severity=Severity.CRITICAL,
        before="n/a",
        after="404",
        message="Internal link target returns 404 (linked from 2 pages)",
        related_paths=["/", "/about"],
        clicks=120,
    ),
]

SAMPLE_META = {
    "base_url": "http://localhost:3000",
    "head_url": "http://localhost:3001",
    "generated_at": "2026-11-30T00:00:00+00:00",
}


def test_html_matches_golden_file():
    expected = (GOLDEN_DIR / "sample_report.html").read_text(encoding="utf-8")
    assert render_html(SAMPLE_FINDINGS, SAMPLE_META) == expected


def test_no_external_assets():
    html = render_html(SAMPLE_FINDINGS, SAMPLE_META)
    # No CDN scripts/stylesheets/images. A finding's own text may legitimately
    # contain "http..." (canonical/redirect targets), but never as the value
    # of an asset-loading attribute.
    assert not re.search(r'<(script|link|img)\b[^>]*\b(src|href)="https?://', html)
    assert "<script src=" not in html


def test_title_with_script_tag_is_escaped():
    findings = [
        Finding(
            rule_id="title_changed",
            page_path="/",
            severity=Severity.CRITICAL,
            before="Acme Widgets",
            after="",
            message="Title changed to <script>alert(1)</script>",
        )
    ]
    html = render_html(findings, SAMPLE_META)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_page_path_with_script_tag_is_escaped():
    findings = [
        Finding(
            rule_id="title_changed",
            page_path="/<script>alert(1)</script>",
            severity=Severity.CRITICAL,
            message="x",
        )
    ]
    html = render_html(findings, SAMPLE_META)
    assert "<script>alert(1)</script>" not in html


def test_contains_filter_and_search_elements():
    html = render_html(SAMPLE_FINDINGS, SAMPLE_META)
    assert 'id="search"' in html
    assert 'id="rule-filter"' in html
    assert 'class="sev-filter"' in html
    assert html.count('class="sev-filter"') == 3  # critical, warning, info


def test_verdict_badge_reflects_worst_severity():
    critical_only = [Finding(rule_id="x", page_path="/", severity=Severity.CRITICAL, message="m")]
    warning_only = [Finding(rule_id="x", page_path="/", severity=Severity.WARNING, message="m")]
    assert "badge-block" in render_html(critical_only, SAMPLE_META)
    assert "badge-warn" in render_html(warning_only, SAMPLE_META)
    assert "badge-pass" in render_html([], SAMPLE_META)


def test_empty_findings_renders_clean_message():
    html = render_html([], SAMPLE_META)
    assert "No SEO regressions detected." in html


def test_related_paths_render_as_collapsible_detail():
    html = render_html(SAMPLE_FINDINGS, SAMPLE_META)
    assert "<details" in html
    assert "2 related page(s)" in html


def test_word_level_diff_highlights_changes():
    findings = [
        Finding(
            rule_id="title_changed",
            page_path="/",
            severity=Severity.WARNING,
            before="Widget C",
            after="Widget C Mini",
            message="Title text changed",
        )
    ]
    html = render_html(findings, SAMPLE_META)
    assert "<ins>Mini</ins>" in html
    assert "Widget C" in html
