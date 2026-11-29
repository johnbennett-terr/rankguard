"""Phase 6 stub: judge() must not call any LLM API, just echo the finding."""

from rankguard.llm.judge import judge
from rankguard.models import Finding, PageSnapshot


def test_judge_returns_finding_unchanged():
    finding = Finding(rule_id="title_changed", page_path="/", severity="critical", message="x")
    before = PageSnapshot(url="https://fixture.rankguard.dev/", path="/", status_code=200)
    after = PageSnapshot(url="https://fixture.rankguard.dev/", path="/", status_code=200)

    result = judge(finding, before, after)

    assert result is finding
