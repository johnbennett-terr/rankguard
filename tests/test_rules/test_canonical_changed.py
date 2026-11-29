from rankguard.models import Severity
from rankguard.rules.canonical_changed import check

from .conftest import make_ctx, make_page


def test_canonical_points_elsewhere_is_critical():
    before = make_page(
        path="/products/widget-b", canonical="https://fixture.rankguard.dev/products/widget-b"
    )
    after = make_page(
        path="/products/widget-b", canonical="https://fixture.rankguard.dev/products/widget-a"
    )
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert findings[0].message == "Canonical points to a different page"


def test_canonical_removed_is_warning():
    before = make_page(canonical="https://fixture.rankguard.dev/about")
    after = make_page(canonical=None)
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].message == "Canonical tag removed"


def test_unchanged_canonical_is_silent():
    before = make_page(canonical="https://fixture.rankguard.dev/about")
    after = make_page(canonical="https://fixture.rankguard.dev/about")
    assert check(before, after, make_ctx()) == []


def test_relative_vs_absolute_same_target_is_silent():
    before = make_page(canonical="/about")
    after = make_page(canonical="https://fixture.rankguard.dev/about")
    assert check(before, after, make_ctx()) == []


def test_trailing_slash_normalization_is_silent():
    before = make_page(canonical="https://fixture.rankguard.dev/about")
    after = make_page(canonical="https://fixture.rankguard.dev/about/")
    assert check(before, after, make_ctx()) == []
