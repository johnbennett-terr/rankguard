"""Unit tests for diff.py's pairing/orchestration logic.

Uses fake page/site rules monkeypatched into the registry so these tests
exercise diff_site's pairing, site-rule, and label-downgrade behavior
independently of any real rule implementation (those land in T3.2-T3.4).
"""

from datetime import UTC, datetime

import pytest

import rankguard.diff as diff_module
from rankguard.models import DiffContext, Finding, PageSnapshot, Severity, SiteSnapshot


def _page(path: str, status: int = 200) -> PageSnapshot:
    return PageSnapshot(url=f"https://fixture.rankguard.dev{path}", path=path, status_code=status)


def _site(pages: dict[str, PageSnapshot]) -> SiteSnapshot:
    return SiteSnapshot(
        base_url="https://fixture.rankguard.dev", pages=pages, captured_at=datetime.now(UTC)
    )


@pytest.fixture
def fake_page_rule(monkeypatch):
    calls = []

    def rule(before, after, ctx):
        calls.append((before.path, after.path))
        return [
            Finding(
                rule_id="title_changed",
                page_path=before.path,
                severity=Severity.WARNING,
                message="fake page finding",
            )
        ]

    monkeypatch.setattr(diff_module, "PAGE_RULES", [rule])
    return calls


@pytest.fixture
def fake_site_rule(monkeypatch):
    calls = []

    def rule(ctx: DiffContext):
        calls.append(ctx)
        return [
            Finding(
                rule_id="internal_links_lost",
                page_path="/products",
                severity=Severity.WARNING,
                message="fake site finding",
            )
        ]

    monkeypatch.setattr(diff_module, "SITE_RULES", [rule])
    return calls


def test_diff_site_pairs_by_path_and_skips_unmatched(fake_page_rule):
    base = _site({"/": _page("/"), "/about": _page("/about"), "/only-base": _page("/only-base")})
    head = _site({"/": _page("/"), "/about": _page("/about"), "/only-head": _page("/only-head")})

    diff_module.diff_site(base, head)

    # "/only-base" has no head counterpart at all -> skipped (not compared).
    # "/only-head" is a new page, not a regression -> never diffed.
    assert sorted(fake_page_rule) == [("/", "/"), ("/about", "/about")]


def test_diff_site_runs_site_rules_once(fake_page_rule, fake_site_rule):
    base = _site({"/": _page("/")})
    head = _site({"/": _page("/")})

    findings = diff_module.diff_site(base, head)

    assert len(fake_site_rule) == 1
    assert any(f.rule_id == "internal_links_lost" for f in findings)


def test_diff_site_only_compares_paths_present_on_both_sides(fake_page_rule):
    base = _site({"/": _page("/")})
    head = _site({})  # head never fetched "/" at all

    diff_module.diff_site(base, head)

    assert fake_page_rule == []


def test_seo_change_intended_label_downgrades_title_and_meta_findings(fake_page_rule):
    base = _site({"/": _page("/")})
    head = _site({"/": _page("/")})

    findings = diff_module.diff_site(base, head, labels={"seo-change-intended"})

    assert len(findings) == 1
    assert findings[0].rule_id == "title_changed"
    assert findings[0].severity == Severity.INFO


def test_without_label_severity_is_untouched(fake_page_rule):
    base = _site({"/": _page("/")})
    head = _site({"/": _page("/")})

    findings = diff_module.diff_site(base, head)

    assert findings[0].severity == Severity.WARNING


def test_fold_cascading_link_findings_merges_into_status_code_changed():
    status_finding = Finding(
        rule_id="status_code_changed",
        page_path="/products/widget-b",
        severity=Severity.CRITICAL,
        message="Page status code regressed from 200 to 404",
    )
    link_finding = Finding(
        rule_id="internal_link_broken",
        page_path="/products/widget-b",
        severity=Severity.CRITICAL,
        message="Internal link target returns 404 (linked from 1 page)",
        related_paths=["/products"],
    )

    result = diff_module._fold_cascading_link_findings([status_finding, link_finding])

    assert len(result) == 1
    assert result[0] is status_finding
    assert result[0].related_paths == ["/products"]


def test_fold_cascading_link_findings_leaves_unrelated_findings_alone():
    link_finding = Finding(
        rule_id="internal_link_broken",
        page_path="/abuot",
        severity=Severity.CRITICAL,
        message="Internal link target returns 404 (linked from 16 pages)",
        related_paths=["/", "/about"],
    )
    other = Finding(rule_id="title_changed", page_path="/", severity=Severity.WARNING, message="x")

    result = diff_module._fold_cascading_link_findings([link_finding, other])

    # "/abuot" never had a status_code_changed finding to fold into, so it stays.
    assert result == [link_finding, other]


def test_status_code_changed_suppresses_other_page_rules():
    # A 404 page's missing title/canonical/etc. are a side effect of the
    # status code regression, not independent findings.
    before = PageSnapshot(
        url="https://fixture.rankguard.dev/products/widget-b",
        path="/products/widget-b",
        status_code=200,
        title="Widget B",
        canonical="https://fixture.rankguard.dev/products/widget-b",
    )
    after = PageSnapshot(
        url="https://fixture.rankguard.dev/products/widget-b",
        path="/products/widget-b",
        status_code=404,
        title="",
        canonical=None,
    )
    ctx = DiffContext(
        base=_site({before.path: before}), head=_site({after.path: after}), labels=set()
    )

    findings = diff_module.diff_pages(before, after, ctx)

    assert [f.rule_id for f in findings] == ["status_code_changed"]


def test_fold_cascading_link_findings_merges_related_paths_without_duplicates():
    status_finding = Finding(
        rule_id="status_code_changed",
        page_path="/x",
        severity=Severity.CRITICAL,
        message="m",
        related_paths=["/a"],
    )
    link_finding = Finding(
        rule_id="internal_link_broken",
        page_path="/x",
        severity=Severity.CRITICAL,
        message="m",
        related_paths=["/a", "/b"],
    )

    result = diff_module._fold_cascading_link_findings([status_finding, link_finding])

    assert len(result) == 1
    assert result[0].related_paths == ["/a", "/b"]
