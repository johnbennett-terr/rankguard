"""Phase 7 stub: explain() must not call any LLM API or touch the repo, just
return an empty RootCause.
"""

from rankguard.agent.root_cause import RootCause, explain
from rankguard.models import Finding


def test_explain_returns_empty_root_cause():
    finding = Finding(rule_id="title_changed", page_path="/", severity="critical", message="x")

    result = explain(finding, repo_path=".", diff_text="")

    assert result == RootCause(suspected_files=[], explanation="", patch=None)
