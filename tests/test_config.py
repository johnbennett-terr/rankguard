from pathlib import Path

from rankguard.config import Config, filter_findings, load_config, should_fail
from rankguard.models import Finding, Severity


def _finding(rule_id="title_changed", page_path="/", severity=Severity.CRITICAL) -> Finding:
    return Finding(rule_id=rule_id, page_path=page_path, severity=severity, message="x")


def test_load_config_missing_file_returns_defaults(tmp_path):
    cfg = load_config(tmp_path / "does-not-exist.yml")
    assert cfg == Config()


def test_load_config_none_returns_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no rankguard.yml in cwd
    assert load_config(None) == Config()


def test_load_config_none_picks_up_rankguard_yml_in_cwd(tmp_path, monkeypatch):
    (tmp_path / "rankguard.yml").write_text(
        "fail_on: warning\nllm:\n  agent_model: mistral-large-latest\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    cfg = load_config(None)
    assert cfg.fail_on == "warning"
    assert cfg.llm.agent_model == "mistral-large-latest"
    assert cfg.llm.judge_model == "openai/gpt-oss-20b"
    assert cfg.llm.provider == "groq"


def test_repo_rankguard_yml_loads():
    cfg = load_config(Path(__file__).parent.parent / "rankguard.yml")
    assert cfg.llm.judge_model and cfg.llm.agent_model


def test_load_config_reads_yaml(tmp_path):
    p = tmp_path / "rankguard.yml"
    p.write_text(
        "fail_on: warning\n"
        "ignore_paths:\n"
        "  - '/fr/*'\n"
        "ignore_rules:\n"
        "  - meta_description_changed\n",
        encoding="utf-8",
    )
    cfg = load_config(p)
    assert cfg.fail_on == "warning"
    assert cfg.ignore_paths == ["/fr/*"]
    assert cfg.ignore_rules == ["meta_description_changed"]


def test_filter_findings_drops_ignored_rule():
    findings = [_finding(rule_id="meta_description_changed"), _finding(rule_id="title_changed")]
    cfg = Config(ignore_rules=["meta_description_changed"])
    kept = filter_findings(findings, cfg)
    assert [f.rule_id for f in kept] == ["title_changed"]


def test_filter_findings_drops_ignored_path_glob():
    findings = [_finding(page_path="/fr/about"), _finding(page_path="/about")]
    cfg = Config(ignore_paths=["/fr/*"])
    kept = filter_findings(findings, cfg)
    assert [f.page_path for f in kept] == ["/about"]


def test_should_fail_critical_threshold():
    findings = [_finding(severity=Severity.WARNING)]
    assert should_fail(findings, "critical") is False
    assert should_fail(findings, "warning") is True


def test_should_fail_never_always_false():
    findings = [_finding(severity=Severity.CRITICAL)]
    assert should_fail(findings, "never") is False


def test_should_fail_empty_findings_is_false():
    assert should_fail([], "critical") is False
