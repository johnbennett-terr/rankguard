from rankguard.models import Severity
from rankguard.rules.status_code_changed import check

from .conftest import make_ctx, make_page


def test_200_to_404_is_critical():
    before = make_page(status_code=200)
    after = make_page(status_code=404)
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert findings[0].before == "200"
    assert findings[0].after == "404"


def test_200_to_500_is_critical():
    before = make_page(status_code=200)
    after = make_page(status_code=500)
    assert check(before, after, make_ctx())[0].severity == Severity.CRITICAL


def test_200_to_301_is_warning():
    before = make_page(status_code=200)
    after = make_page(status_code=301)
    findings = check(before, after, make_ctx())
    assert findings[0].severity == Severity.WARNING


def test_unchanged_is_silent():
    before = make_page(status_code=200)
    after = make_page(status_code=200)
    assert check(before, after, make_ctx()) == []


def test_already_broken_before_is_not_flagged():
    before = make_page(status_code=404)
    after = make_page(status_code=500)
    assert check(before, after, make_ctx()) == []


def test_404_to_200_recovery_is_not_flagged():
    before = make_page(status_code=404)
    after = make_page(status_code=200)
    assert check(before, after, make_ctx()) == []
