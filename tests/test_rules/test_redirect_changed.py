from rankguard.models import Severity
from rankguard.rules.redirect_changed import check

from .conftest import make_ctx, make_page

TARGET = "https://fixture.rankguard.dev/products"


def test_permanent_to_temporary_is_warning():
    before = make_page(path="/old-products", status_code=308, redirect_chain=[(308, TARGET)])
    after = make_page(path="/old-products", status_code=307, redirect_chain=[(307, TARGET)])
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert "permanent -> temporary" in findings[0].message


def test_unchanged_redirect_is_silent():
    before = make_page(path="/old-products", status_code=308, redirect_chain=[(308, TARGET)])
    after = make_page(path="/old-products", status_code=308, redirect_chain=[(308, TARGET)])
    assert check(before, after, make_ctx()) == []


def test_target_changed_is_flagged():
    before = make_page(path="/old-products", status_code=308, redirect_chain=[(308, TARGET)])
    after = make_page(
        path="/old-products",
        status_code=308,
        redirect_chain=[(308, "https://fixture.rankguard.dev/blog")],
    )
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert "target" in findings[0].message


def test_non_redirect_pages_are_silent():
    before = make_page(status_code=200)
    after = make_page(status_code=200)
    assert check(before, after, make_ctx()) == []


def test_redirect_becoming_a_normal_page_is_not_this_rules_concern():
    before = make_page(path="/old-products", status_code=308, redirect_chain=[(308, TARGET)])
    after = make_page(path="/old-products", status_code=200, redirect_chain=[])
    assert check(before, after, make_ctx()) == []
