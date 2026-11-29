"""Weight findings by traffic: critical on low-traffic pages gets
downgraded to warning, warning on high-traffic pages gets upgraded to
critical, and every finding gets its page's click count attached.
Missing traffic data for a path means no adjustment (clicks stays None).
"""

from __future__ import annotations

import csv
from pathlib import Path

from rankguard.models import Finding, Severity

DEFAULT_LOW_TRAFFIC_CLICKS = 10
DEFAULT_HIGH_TRAFFIC_CLICKS = 1000

_SEVERITY_ORDER = {Severity.CRITICAL: 0, Severity.WARNING: 1, Severity.INFO: 2}


def load_traffic(path: str | Path) -> dict[str, int]:
    """Read a `path,clicks,impressions` CSV into {path: clicks}."""
    clicks: dict[str, int] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            clicks[row["path"]] = int(row["clicks"])
    return clicks


def adjust(
    findings: list[Finding],
    traffic: dict[str, int],
    low_traffic_clicks: int = DEFAULT_LOW_TRAFFIC_CLICKS,
    high_traffic_clicks: int = DEFAULT_HIGH_TRAFFIC_CLICKS,
) -> list[Finding]:
    """Return a new list: severities adjusted by traffic, clicks attached,
    sorted by severity then by clicks (highest first).
    """
    adjusted: list[Finding] = []
    for finding in findings:
        clicks = traffic.get(finding.page_path)
        severity = finding.severity
        if clicks is not None:
            if severity == Severity.CRITICAL and clicks < low_traffic_clicks:
                severity = Severity.WARNING
            elif severity == Severity.WARNING and clicks >= high_traffic_clicks:
                severity = Severity.CRITICAL
        adjusted.append(finding.model_copy(update={"severity": severity, "clicks": clicks}))

    adjusted.sort(key=lambda f: (_SEVERITY_ORDER[f.severity], -(f.clicks or 0)))
    return adjusted
