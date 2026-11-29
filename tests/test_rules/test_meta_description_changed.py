from rankguard.models import Severity
from rankguard.rules.meta_description_changed import check

from .conftest import make_ctx, make_page


def test_removed_is_warning():
    before = make_page(meta_description="A sturdy widget.")
    after = make_page(meta_description=None)
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].message == "Meta description removed"


def test_unchanged_is_silent():
    before = make_page(meta_description="Same text.")
    after = make_page(meta_description="Same text.")
    assert check(before, after, make_ctx()) == []


def test_text_changed_is_info():
    before = make_page(meta_description="Old description.")
    after = make_page(meta_description="New description.")
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.INFO
    assert findings[0].message == "Meta description changed"


def test_added_where_none_existed_is_info():
    before = make_page(meta_description=None)
    after = make_page(meta_description="Brand new description.")
    findings = check(before, after, make_ctx())
    assert findings[0].severity == Severity.INFO
