"""structured_data_changed: a schema type removed, JSON became invalid, or a
required field dropped from a block of the same type (Product: name,
offers; Article: headline, datePublished).
"""

from __future__ import annotations

from rankguard.models import DiffContext, Finding, PageSnapshot, Severity

RULE_ID = "structured_data_changed"

_REQUIRED_FIELDS = {
    "Product": ["name", "offers"],
    "Article": ["headline", "datePublished"],
}


def _types(page: PageSnapshot) -> set[str]:
    return {b.schema_type for b in page.structured_data if b.schema_type}


def check(before: PageSnapshot, after: PageSnapshot, ctx: DiffContext) -> list[Finding]:
    if not before.structured_data_errors and after.structured_data_errors:
        before_types = _types(before)
        return [
            Finding(
                rule_id=RULE_ID,
                page_path=before.path,
                severity=Severity.WARNING,
                before=", ".join(sorted(before_types)) if before_types else None,
                after="invalid JSON",
                message="Structured data block is not valid JSON",
            )
        ]

    removed_types = _types(before) - _types(after)
    if removed_types:
        removed = sorted(removed_types)[0]
        return [
            Finding(
                rule_id=RULE_ID,
                page_path=before.path,
                severity=Severity.WARNING,
                before=removed,
                after=None,
                message=f"{removed} structured data removed",
            )
        ]

    for after_block in after.structured_data:
        required = _REQUIRED_FIELDS.get(after_block.schema_type or "")
        if not required:
            continue
        before_block = next(
            (b for b in before.structured_data if b.schema_type == after_block.schema_type),
            None,
        )
        if before_block is None:
            continue
        for field_name in required:
            if field_name in before_block.raw and field_name not in after_block.raw:
                return [
                    Finding(
                        rule_id=RULE_ID,
                        page_path=before.path,
                        severity=Severity.WARNING,
                        before=field_name,
                        after=None,
                        message=(
                            f"{after_block.schema_type} missing required field '{field_name}'"
                        ),
                    )
                ]

    return []
