from rankguard.models import Severity
from rankguard.rules.internal_links_lost import check

from .conftest import make_ctx, make_page


def test_links_dropped_to_zero_is_warning():
    base_pages = {
        "/": make_page("/", internal_links=["/products"]),
        "/blog": make_page("/blog", internal_links=["/products"]),
    }
    head_pages = {
        "/": make_page("/", internal_links=[]),
        "/blog": make_page("/blog", internal_links=[]),
    }
    findings = check(make_ctx(base_pages=base_pages, head_pages=head_pages))
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].page_path == "/products"
    assert findings[0].before == "2 inlinks"
    assert findings[0].after == "0 inlinks"


def test_unchanged_inlink_count_is_silent():
    pages = {"/": make_page("/", internal_links=["/products"])}
    assert check(make_ctx(base_pages=pages, head_pages=pages)) == []


def test_small_drop_under_threshold_is_silent():
    base_pages = {f"/p{i}": make_page(f"/p{i}", internal_links=["/products"]) for i in range(10)}
    head_pages = dict(base_pages)
    head_pages["/p9"] = make_page("/p9", internal_links=[])  # drops 1/10 = 10%
    assert check(make_ctx(base_pages=base_pages, head_pages=head_pages)) == []


def test_page_with_no_inlinks_on_base_is_never_flagged():
    base_pages = {"/": make_page("/", internal_links=[])}
    head_pages = {"/": make_page("/", internal_links=[])}
    assert check(make_ctx(base_pages=base_pages, head_pages=head_pages)) == []
