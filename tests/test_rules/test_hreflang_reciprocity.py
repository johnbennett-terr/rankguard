from rankguard.models import Severity
from rankguard.rules.hreflang_reciprocity import check

from .conftest import make_ctx, make_page

FULL_HREFLANG = {
    "/about": {
        "en": "https://fixture.rankguard.dev/about",
        "fr": "https://fixture.rankguard.dev/fr/about",
        "x-default": "https://fixture.rankguard.dev/about",
    },
    "/fr/about": {
        "en": "https://fixture.rankguard.dev/about",
        "fr": "https://fixture.rankguard.dev/fr/about",
        "x-default": "https://fixture.rankguard.dev/about",
    },
}

BROKEN_HREFLANG_FR = {
    "fr": "https://fixture.rankguard.dev/fr/about",
    "x-default": "https://fixture.rankguard.dev/about",
}


def _pages(fr_hreflang: dict) -> dict:
    return {
        "/about": make_page("/about", hreflang=dict(FULL_HREFLANG["/about"])),
        "/fr/about": make_page("/fr/about", hreflang=fr_hreflang),
    }


def test_broken_reciprocity_flags_the_other_page():
    base_pages = _pages(dict(FULL_HREFLANG["/fr/about"]))
    head_pages = _pages(dict(BROKEN_HREFLANG_FR))

    findings = check(make_ctx(base_pages=base_pages, head_pages=head_pages))

    assert len(findings) == 1
    assert findings[0].page_path == "/about"
    assert findings[0].severity == Severity.WARNING
    assert "/fr/about" in findings[0].message


def test_fully_reciprocal_pages_are_silent():
    pages = _pages(dict(FULL_HREFLANG["/fr/about"]))
    assert check(make_ctx(base_pages=pages, head_pages=pages)) == []


def test_already_broken_on_base_is_not_reflagged():
    base_pages = _pages(dict(BROKEN_HREFLANG_FR))
    head_pages = _pages(dict(BROKEN_HREFLANG_FR))
    assert check(make_ctx(base_pages=base_pages, head_pages=head_pages)) == []


def test_pages_with_no_hreflang_are_silent():
    pages = {"/about": make_page("/about"), "/fr/about": make_page("/fr/about")}
    assert check(make_ctx(base_pages=pages, head_pages=pages)) == []


def test_target_page_not_crawled_is_silent():
    base_pages = {"/about": make_page("/about", hreflang=dict(FULL_HREFLANG["/about"]))}
    head_pages = {"/about": make_page("/about", hreflang=dict(FULL_HREFLANG["/about"]))}
    assert check(make_ctx(base_pages=base_pages, head_pages=head_pages)) == []
