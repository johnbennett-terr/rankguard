from rankguard.models import Severity
from rankguard.rules.robots_meta_changed import check

from .conftest import make_ctx, make_page


def test_noindex_added_via_meta_is_critical():
    before = make_page(robots_meta=None)
    after = make_page(robots_meta="noindex, follow")
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert findings[0].message == "Page marked noindex"


def test_nofollow_added_via_x_robots_tag_header():
    before = make_page(x_robots_tag=None)
    after = make_page(x_robots_tag="nofollow")
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].message == "Page marked nofollow"


def test_unchanged_clean_page_is_silent():
    before = make_page(robots_meta=None)
    after = make_page(robots_meta=None)
    assert check(before, after, make_ctx()) == []


def test_already_noindex_before_is_not_flagged():
    before = make_page(robots_meta="noindex")
    after = make_page(robots_meta="noindex")
    assert check(before, after, make_ctx()) == []


def test_noindex_removed_is_not_flagged_by_this_rule():
    before = make_page(robots_meta="noindex")
    after = make_page(robots_meta=None)
    assert check(before, after, make_ctx()) == []


def test_unrelated_robots_directive_is_not_blocking():
    before = make_page(robots_meta="max-snippet:-1")
    after = make_page(robots_meta="max-snippet:-1, noarchive")
    assert check(before, after, make_ctx()) == []
