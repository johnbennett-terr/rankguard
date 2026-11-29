from rankguard.models import Severity
from rankguard.rules.title_changed import check

from .conftest import make_ctx, make_page


def test_title_removed_is_critical():
    before = make_page(title="Acme Widgets")
    after = make_page(title="")
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert findings[0].message == "Title tag removed"


def test_title_unchanged_is_silent():
    before = make_page(title="Acme Widgets")
    after = make_page(title="Acme Widgets")
    assert check(before, after, make_ctx()) == []


def test_title_text_changed_is_warning():
    before = make_page(title="Widget C")
    after = make_page(title="Widget C Mini")
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].message == "Title text changed"


def test_title_none_to_empty_is_silent():
    before = make_page(title=None)
    after = make_page(title="")
    assert check(before, after, make_ctx()) == []
