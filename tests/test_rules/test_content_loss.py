from rankguard.models import Severity
from rankguard.rules.content_loss import check

from .conftest import make_ctx, make_page


def test_full_drop_is_critical():
    before = make_page(word_count_raw=342)
    after = make_page(word_count_raw=0)
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert "70%" in findings[0].message


def test_60_percent_drop_is_warning():
    before = make_page(word_count_raw=100)
    after = make_page(word_count_raw=40)
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert "50%" in findings[0].message


def test_small_drop_is_silent():
    before = make_page(word_count_raw=400)
    after = make_page(word_count_raw=380)
    assert check(before, after, make_ctx()) == []


def test_unchanged_is_silent():
    before = make_page(word_count_raw=400)
    after = make_page(word_count_raw=400)
    assert check(before, after, make_ctx()) == []


def test_raw_much_lower_than_rendered_is_critical_even_without_a_drop():
    # before/after raw counts are identical (no before-vs-after regression),
    # but the after page's own raw count is far below its rendered count.
    before = make_page(word_count_raw=10)
    after = make_page(word_count_raw=10, word_count_rendered=400)
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.CRITICAL
    assert "rendered" in findings[0].message


def test_zero_word_count_before_does_not_divide_by_zero():
    before = make_page(word_count_raw=0)
    after = make_page(word_count_raw=0)
    assert check(before, after, make_ctx()) == []
