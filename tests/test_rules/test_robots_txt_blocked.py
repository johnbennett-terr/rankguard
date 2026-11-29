from rankguard.models import Severity
from rankguard.rules.robots_txt_blocked import check

from .conftest import make_ctx, make_page

ALLOW_ALL = "User-Agent: *\nAllow: /\nSitemap: https://fixture.rankguard.dev/sitemap.xml\n"
BLOCK_BLOG = ALLOW_ALL + "Disallow: /blog/\n"


def test_newly_blocked_paths_grouped_into_glob():
    base_pages = {
        "/": make_page("/"),
        "/blog": make_page("/blog"),
        "/blog/hello-world": make_page("/blog/hello-world"),
        "/blog/choosing-the-right-widget": make_page("/blog/choosing-the-right-widget"),
    }
    ctx = make_ctx(
        base_pages=base_pages,
        head_pages=base_pages,
        base_robots_txt=ALLOW_ALL,
        head_robots_txt=BLOCK_BLOG,
    )
    findings = check(ctx)
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert findings[0].page_path == "/blog/*"


def test_unchanged_robots_txt_is_silent():
    base_pages = {"/": make_page("/"), "/blog": make_page("/blog")}
    ctx = make_ctx(
        base_pages=base_pages,
        head_pages=base_pages,
        base_robots_txt=ALLOW_ALL,
        head_robots_txt=ALLOW_ALL,
    )
    assert check(ctx) == []


def test_already_blocked_path_is_not_flagged_again():
    base_pages = {"/blog/hello-world": make_page("/blog/hello-world")}
    ctx = make_ctx(
        base_pages=base_pages,
        head_pages=base_pages,
        base_robots_txt=BLOCK_BLOG,
        head_robots_txt=BLOCK_BLOG,
    )
    assert check(ctx) == []


def test_single_newly_blocked_path_reports_itself_not_a_glob():
    base_pages = {"/about": make_page("/about")}
    ctx = make_ctx(
        base_pages=base_pages,
        head_pages=base_pages,
        base_robots_txt=ALLOW_ALL,
        head_robots_txt=ALLOW_ALL + "Disallow: /about\n",
    )
    findings = check(ctx)
    assert len(findings) == 1
    assert findings[0].page_path == "/about"


def test_missing_robots_txt_on_both_sides_is_silent():
    base_pages = {"/": make_page("/")}
    ctx = make_ctx(base_pages=base_pages, head_pages=base_pages)
    assert check(ctx) == []
