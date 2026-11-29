"""Live check (PLAN 11.1 Done note): generate the HTML report for the real
noindex-added regression against running fixture servers, then parse it
(not just substring-match) to confirm the filter/search controls exist.
Needs `fixture.py up noindex-added`; excluded from plain pytest via -m live.
"""

import asyncio
import sys
from pathlib import Path

import pytest
from selectolax.lexbor import LexborHTMLParser

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import fixture as fixture_lib  # scripts/fixture.py, sibling module  # noqa: E402

from rankguard.diff import diff_site  # noqa: E402
from rankguard.report.html import render_html  # noqa: E402
from rankguard.snapshot.capture import capture_site  # noqa: E402

BASE_PORT = 3000
HEAD_PORT = 3001


@pytest.mark.live
def test_noindex_added_report_has_filter_and_search_elements():
    assert fixture_lib.prepare("master")
    assert fixture_lib.prepare("noindex-added")

    base_proc = fixture_lib.start_server("master", BASE_PORT)
    head_proc = fixture_lib.start_server("noindex-added", HEAD_PORT)
    try:
        assert fixture_lib.wait_for_http_200(f"http://localhost:{BASE_PORT}/", 60.0)
        assert fixture_lib.wait_for_http_200(f"http://localhost:{HEAD_PORT}/", 60.0)

        base_site = asyncio.run(capture_site(f"http://localhost:{BASE_PORT}"))
        head_site = asyncio.run(capture_site(f"http://localhost:{HEAD_PORT}"))
        findings = diff_site(base_site, head_site)
        assert findings, "expected noindex-added to produce at least one finding"

        html = render_html(
            findings, {"base_url": base_site.base_url, "head_url": head_site.base_url}
        )
    finally:
        fixture_lib.kill_pid(head_proc.pid)
        fixture_lib.kill_pid(base_proc.pid)

    tree = LexborHTMLParser(html)
    assert tree.css_first("#search") is not None
    assert tree.css_first("#rule-filter") is not None
    assert len(tree.css(".sev-filter")) == 3
    assert any(f.rule_id == "robots_meta_changed" for f in findings)
