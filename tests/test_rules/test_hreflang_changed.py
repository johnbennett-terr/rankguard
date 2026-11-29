from rankguard.models import Severity
from rankguard.rules.hreflang_changed import check

from .conftest import make_ctx, make_page

HREFLANG = {
    "en": "https://fixture.rankguard.dev/about",
    "fr": "https://fixture.rankguard.dev/fr/about",
    "x-default": "https://fixture.rankguard.dev/about",
}


def test_alternate_removed_is_warning():
    before = make_page(hreflang=HREFLANG)
    after = make_page(hreflang={k: v for k, v in HREFLANG.items() if k != "en"})
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].message == "hreflang alternate removed"
    assert findings[0].before == "en, fr, x-default"
    assert findings[0].after == "fr, x-default"


def test_unchanged_is_silent():
    before = make_page(hreflang=HREFLANG)
    after = make_page(hreflang=dict(HREFLANG))
    assert check(before, after, make_ctx()) == []


def test_value_changed_without_removal_is_flagged():
    before = make_page(hreflang=HREFLANG)
    changed = dict(HREFLANG)
    changed["fr"] = "https://fixture.rankguard.dev/fr/a-propos"
    after = make_page(hreflang=changed)
    findings = check(before, after, make_ctx())
    assert findings[0].message == "hreflang alternates changed"


def test_no_hreflang_on_either_side_is_silent():
    before = make_page(hreflang={})
    after = make_page(hreflang={})
    assert check(before, after, make_ctx()) == []
