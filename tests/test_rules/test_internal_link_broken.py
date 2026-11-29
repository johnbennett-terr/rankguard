from rankguard.models import Severity
from rankguard.rules.internal_link_broken import check

from .conftest import make_ctx, make_page


def test_typo_d_link_target_is_critical():
    base_pages = {
        "/": make_page("/", internal_links=["/about"]),
        "/about": make_page("/about", status_code=200),
    }
    head_pages = {
        "/": make_page("/", internal_links=["/abuot"]),
        "/abuot": make_page("/abuot", status_code=404),
    }
    findings = check(make_ctx(base_pages=base_pages, head_pages=head_pages))
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert findings[0].page_path == "/"
    assert findings[0].message == "Internal link target returns 404"


def test_healthy_links_are_silent():
    pages = {
        "/": make_page("/", internal_links=["/about"]),
        "/about": make_page("/about", status_code=200),
    }
    assert check(make_ctx(base_pages=pages, head_pages=pages)) == []


def test_already_broken_link_is_not_reflagged():
    pages = {
        "/": make_page("/", internal_links=["/gone"]),
        "/gone": make_page("/gone", status_code=404),
    }
    assert check(make_ctx(base_pages=pages, head_pages=pages)) == []


def test_target_not_crawled_is_silent():
    head_pages = {"/": make_page("/", internal_links=["/somewhere"])}
    base_pages = {"/": make_page("/", internal_links=["/somewhere"])}
    assert check(make_ctx(base_pages=base_pages, head_pages=head_pages)) == []


def test_link_newly_pointing_at_a_now_working_page_is_silent():
    base_pages = {
        "/": make_page("/", internal_links=["/old"]),
        "/old": make_page("/old", status_code=404),
    }
    head_pages = {
        "/": make_page("/", internal_links=["/new"]),
        "/new": make_page("/new", status_code=200),
    }
    assert check(make_ctx(base_pages=base_pages, head_pages=head_pages)) == []
