from rankguard.impact import adjust, load_traffic
from rankguard.models import Finding, Severity


def _finding(page_path="/about", severity=Severity.CRITICAL) -> Finding:
    return Finding(rule_id="x", page_path=page_path, severity=severity, message="m")


def test_critical_on_low_traffic_page_downgrades_to_warning():
    findings = [_finding(page_path="/fr/about", severity=Severity.CRITICAL)]
    traffic = {"/fr/about": 5}
    adjusted = adjust(findings, traffic, low_traffic_clicks=10, high_traffic_clicks=1000)
    assert adjusted[0].severity == Severity.WARNING
    assert adjusted[0].clicks == 5


def test_warning_on_high_traffic_page_upgrades_to_critical():
    findings = [_finding(page_path="/", severity=Severity.WARNING)]
    traffic = {"/": 5000}
    adjusted = adjust(findings, traffic, low_traffic_clicks=10, high_traffic_clicks=1000)
    assert adjusted[0].severity == Severity.CRITICAL
    assert adjusted[0].clicks == 5000


def test_missing_traffic_data_is_not_adjusted():
    findings = [_finding(page_path="/unknown", severity=Severity.CRITICAL)]
    adjusted = adjust(findings, {})
    assert adjusted[0].severity == Severity.CRITICAL
    assert adjusted[0].clicks is None


def test_mid_traffic_findings_are_unaffected():
    findings = [
        _finding(page_path="/about", severity=Severity.CRITICAL),
        _finding(page_path="/about", severity=Severity.WARNING),
    ]
    adjusted = adjust(findings, {"/about": 120}, low_traffic_clicks=10, high_traffic_clicks=1000)
    severities = {f.severity for f in adjusted}
    assert severities == {Severity.CRITICAL, Severity.WARNING}


def test_sorted_by_severity_then_clicks_descending():
    findings = [
        _finding(page_path="/low", severity=Severity.WARNING),
        _finding(page_path="/high", severity=Severity.WARNING),
        _finding(page_path="/crit", severity=Severity.CRITICAL),
    ]
    traffic = {"/low": 50, "/high": 500, "/crit": 999}
    adjusted = adjust(findings, traffic, low_traffic_clicks=10, high_traffic_clicks=100000)
    assert [f.page_path for f in adjusted] == ["/crit", "/high", "/low"]


def test_load_traffic_csv(tmp_path):
    p = tmp_path / "traffic.csv"
    p.write_text("path,clicks,impressions\n/,100,500\n/about,10,50\n", encoding="utf-8")
    traffic = load_traffic(p)
    assert traffic == {"/": 100, "/about": 10}


def test_fixture_traffic_csv_is_loadable_and_skewed():
    from pathlib import Path

    import rankguard.impact as impact_module

    repo_root = Path(impact_module.__file__).resolve().parents[2]
    traffic = load_traffic(repo_root / "fixtures" / "traffic.csv")
    assert traffic["/"] > traffic["/fr/about"]
    assert traffic["/products/widget-a"] > traffic["/products/widget-d"]
