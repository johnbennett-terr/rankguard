from rankguard.models import Severity
from rankguard.rules.heading_changed import check

from .conftest import make_ctx, make_heading, make_page


def test_h1_removed_is_warning():
    before = make_page(headings=[make_heading(1, "About Acme")])
    after = make_page(headings=[])
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].message == "H1 removed"
    assert findings[0].before == "About Acme"
    assert findings[0].after is None


def test_unchanged_single_h1_is_silent():
    before = make_page(headings=[make_heading(1, "About Acme")])
    after = make_page(headings=[make_heading(1, "About Acme")])
    assert check(before, after, make_ctx()) == []


def test_h1_text_change_with_count_stable_is_silent():
    before = make_page(headings=[make_heading(1, "About Acme")])
    after = make_page(headings=[make_heading(1, "About Us")])
    assert check(before, after, make_ctx()) == []


def test_extra_h1_added_is_warning():
    before = make_page(headings=[make_heading(1, "About Acme")])
    after = make_page(headings=[make_heading(1, "About Acme"), make_heading(1, "Also a heading")])
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].message == "Page now has multiple H1s"


def test_already_missing_h1_before_is_not_flagged():
    before = make_page(headings=[])
    after = make_page(headings=[])
    assert check(before, after, make_ctx()) == []
