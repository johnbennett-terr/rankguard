"""Validates action/action.yml and .github/workflows/example.yml as YAML.

Neither can actually be executed outside a real GitHub Actions PR context
(the workflow needs github.event.pull_request; the action needs `gh`), so
this only checks they parse and have the shape the plan describes.
"""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).parent.parent


def test_action_yml_is_valid_composite_action():
    data = yaml.safe_load((REPO_ROOT / "action" / "action.yml").read_text(encoding="utf-8"))
    assert data["runs"]["using"] == "composite"
    for required in ("base-url", "head-url"):
        assert data["inputs"][required]["required"] is True
    for optional in ("fail-on", "traffic-csv", "config"):
        assert data["inputs"][optional]["required"] is False
    assert "exit-code" in data["outputs"]


def test_example_workflow_yml_is_valid():
    data = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "example.yml").read_text(encoding="utf-8")
    )
    assert "pull_request" in data["on"]
    job = data["jobs"]["rankguard"]
    assert job["runs-on"] == "ubuntu-latest"
    assert any(step.get("uses") == "./head/action" for step in job["steps"])
