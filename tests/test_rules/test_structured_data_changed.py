from rankguard.models import Severity, StructuredDataBlock
from rankguard.rules.structured_data_changed import check

from .conftest import make_ctx, make_page


def product_block(**overrides) -> StructuredDataBlock:
    raw = {"name": "Widget A", "offers": {"@type": "Offer", "price": "19.99"}}
    raw.update(overrides)
    return StructuredDataBlock(schema_type="Product", raw=raw)


def test_product_block_removed_is_warning():
    before = make_page(structured_data=[product_block()])
    after = make_page(structured_data=[])
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].message == "Product structured data removed"


def test_unchanged_is_silent():
    before = make_page(structured_data=[product_block()])
    after = make_page(structured_data=[product_block()])
    assert check(before, after, make_ctx()) == []


def test_jsonld_becomes_invalid_is_warning():
    before = make_page(
        structured_data=[StructuredDataBlock(schema_type="Article", raw={"headline": "Hi"})],
        structured_data_errors=[],
    )
    after = make_page(structured_data=[], structured_data_errors=["invalid JSON-LD: bad"])
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].after == "invalid JSON"


def test_required_field_dropped_is_warning():
    before = make_page(structured_data=[product_block()])
    after = make_page(
        structured_data=[StructuredDataBlock(schema_type="Product", raw={"name": "Widget A"})]
    )
    findings = check(before, after, make_ctx())
    assert len(findings) == 1
    assert "offers" in findings[0].message


def test_already_missing_structured_data_is_not_flagged():
    before = make_page(structured_data=[])
    after = make_page(structured_data=[])
    assert check(before, after, make_ctx()) == []
