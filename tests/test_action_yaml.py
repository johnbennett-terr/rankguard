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


def test_action_yml_installs_via_uv_tool_not_uv_sync():
    data = yaml.safe_load((REPO_ROOT / "action" / "action.yml").read_text(encoding="utf-8"))
    install_steps = [
        s for s in data["runs"]["steps"] if "run" in s and "uv tool install" in s["run"]
    ]
    assert install_steps, "expected a step running `uv tool install`"
    assert "github.action_path" in install_steps[0]["run"]
    assert not any("uv sync" in s.get("run", "") for s in data["runs"]["steps"])


def test_action_yml_never_inlines_inputs_inside_a_run_block():
    """inputs.* must be passed through `env:`, never interpolated directly
    into a `run:` script (PLAN 10.3) — env vars are substituted by the
    shell, not by Actions' expression engine, which is the safer path for
    values that could contain shell metacharacters.
    """
    data = yaml.safe_load((REPO_ROOT / "action" / "action.yml").read_text(encoding="utf-8"))
    for step in data["runs"]["steps"]:
        run_script = step.get("run", "")
        assert "${{ inputs." not in run_script, f"inline inputs. in step: {step.get('name')}"


def test_action_yml_uploads_html_report_artifact_and_links_run():
    data = yaml.safe_load((REPO_ROOT / "action" / "action.yml").read_text(encoding="utf-8"))
    steps = data["runs"]["steps"]

    upload_steps = [s for s in steps if s.get("uses", "").startswith("actions/upload-artifact")]
    assert upload_steps, "expected an actions/upload-artifact step"
    assert upload_steps[0]["with"]["path"] == "rankguard-report.html"

    diff_step = next(s for s in steps if "run" in s and "rankguard diff" in s["run"])
    assert "--html rankguard-report.html" in diff_step["run"]

    comment_step = next(s for s in steps if "run" in s and "gh pr comment" in s["run"])
    assert "github.run_id" in comment_step["env"]["RUN_URL"]


def test_example_workflow_yml_is_valid():
    data = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "example.yml").read_text(encoding="utf-8")
    )
    assert "pull_request" in data["on"]
    job = data["jobs"]["rankguard"]
    assert job["runs-on"] == "ubuntu-latest"
    assert any(step.get("uses") == "./head/action" for step in job["steps"])
