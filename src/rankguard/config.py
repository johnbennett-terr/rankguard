"""rankguard.yml loading + applying ignore_paths/ignore_rules to findings."""

from __future__ import annotations

import fnmatch
from pathlib import Path

import yaml
from pydantic import BaseModel

from rankguard.models import Finding

VALID_FAIL_ON = ("critical", "warning", "never")


class Config(BaseModel):
    fail_on: str = "critical"
    ignore_paths: list[str] = []
    ignore_rules: list[str] = []
    low_traffic_clicks: int = 10
    high_traffic_clicks: int = 1000


def load_config(path: str | Path | None) -> Config:
    if not path:
        return Config()
    p = Path(path)
    if not p.exists():
        return Config()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config(**data)


def filter_findings(findings: list[Finding], config: Config) -> list[Finding]:
    """Drop findings on ignored rules or paths matching an ignore_paths glob."""
    kept: list[Finding] = []
    for finding in findings:
        if finding.rule_id in config.ignore_rules:
            continue
        if any(fnmatch.fnmatch(finding.page_path, pattern) for pattern in config.ignore_paths):
            continue
        kept.append(finding)
    return kept


_SEVERITY_ORDER = {"info": 0, "warning": 1, "critical": 2}


def should_fail(findings: list[Finding], fail_on: str) -> bool:
    if fail_on == "never":
        return False
    threshold = _SEVERITY_ORDER[fail_on]
    return any(_SEVERITY_ORDER[f.severity] >= threshold for f in findings)
