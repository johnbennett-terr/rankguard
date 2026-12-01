"""Unit tests for rankguard.snapshot.parser.parse_page.

Uses saved HTML files under tests/data/html/ — no network involved.
"""

from pathlib import Path

from rankguard.snapshot.parser import parse_page

HTML_DIR = Path(__file__).parent / "data" / "html"
KNOWN_HOSTS = {"fixture.rankguard.dev", "localhost:3000", "localhost:3001"}


def _load(name: str) -> str:
    return (HTML_DIR / name).read_text(encoding="utf-8")


def test_full_page_fields():
    html = _load("full_page.html")
    page = parse_page(
        html,
        headers={"X-Robots-Tag": "noarchive"},
        status=200,
        url="https://fixture.rankguard.dev/products/widget-a",
        known_hosts=KNOWN_HOSTS,
    )

    assert page.title == "Widget A | Acme Widgets"
    assert page.meta_description == "A sturdy, all-purpose widget for everyday tasks."
    assert page.canonical == "https://fixture.rankguard.dev/products/widget-a"
    assert page.x_robots_tag == "noarchive"
    assert page.path == "/products/widget-a"
    assert page.status_code == 200
    assert page.h1s == ["Widget A"]
    assert page.hreflang == {
        "en": "https://fixture.rankguard.dev/products/widget-a",
        "fr": "https://fixture.rankguard.dev/fr/products/widget-a",
        "x-default": "https://fixture.rankguard.dev/products/widget-a",
    }
    assert len(page.structured_data) == 1
    assert page.structured_data[0].schema_type == "Product"
    assert page.structured_data[0].raw["name"] == "Widget A"
    assert page.structured_data_errors == []
    # internal links only: "/" and "/products" (external partner link dropped)
    assert page.internal_links == ["/", "/products"]
    # nav (4 words) + h1 (2 words) + body paragraph (12 words); script/style
    # text ("tracking pixel noise", "color: black") must not be counted.
    assert page.word_count_raw == 18
    # main_text: <main> only (nav excluded), scripts/styles excluded
    assert page.main_text is not None
    assert page.main_text.startswith("Widget A")
    assert len(page.main_text.split()) == 14
    assert "tracking" not in page.main_text


def test_main_text_falls_back_to_body_without_main():
    page = parse_page(
        "<html><body><p>Hello there world</p><script>x()</script></body></html>",
        headers={},
        status=200,
        url="https://fixture.rankguard.dev/",
        known_hosts=KNOWN_HOSTS,
    )
    assert page.main_text == "Hello there world"


def test_missing_fields_are_none_not_crashes():
    html = _load("missing_fields.html")
    page = parse_page(
        html,
        headers={},
        status=200,
        url="https://fixture.rankguard.dev/blank",
        known_hosts=KNOWN_HOSTS,
    )

    assert page.title == ""
    assert page.meta_description is None
    assert page.canonical is None
    assert page.robots_meta is None
    assert page.x_robots_tag is None
    assert page.h1s == []
    assert page.structured_data == []
    assert page.structured_data_errors == []
    assert page.internal_links == []
    assert page.word_count_raw > 0


def test_invalid_jsonld_is_recorded_as_error():
    html = _load("invalid_jsonld.html")
    page = parse_page(
        html,
        headers={},
        status=200,
        url="https://fixture.rankguard.dev/blog/shipping-and-returns-explained",
        known_hosts=KNOWN_HOSTS,
    )

    assert page.structured_data == []
    assert len(page.structured_data_errors) == 1
    assert "invalid JSON-LD" in page.structured_data_errors[0]


def test_relative_canonical_and_robots_meta_and_multiple_h1():
    html = _load("relative_canonical.html")
    page = parse_page(
        html,
        headers={},
        status=200,
        url="https://fixture.rankguard.dev/about",
        known_hosts=KNOWN_HOSTS,
    )

    # canonical is stored as-authored (relative); rules normalize it via to_path.
    assert page.canonical == "/about"
    assert page.robots_meta == "noindex, follow"
    assert page.h1s == ["About Acme", "A second H1, which should not be here"]
    assert len(page.headings) == 2


def test_x_robots_tag_header_is_case_insensitive():
    html = _load("missing_fields.html")
    page = parse_page(
        html,
        headers={"x-robots-tag": "noindex"},
        status=200,
        url="https://fixture.rankguard.dev/blank",
        known_hosts=KNOWN_HOSTS,
    )
    assert page.x_robots_tag == "noindex"
