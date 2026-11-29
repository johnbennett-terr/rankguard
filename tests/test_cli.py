"""CLI tests using diff-snapshots (offline, no network) via typer's CliRunner."""

import json
from datetime import UTC, datetime

from typer.testing import CliRunner

from rankguard.cli import app
from rankguard.models import PageSnapshot, SiteSnapshot

runner = CliRunner()


def _write_site(path, pages: dict[str, PageSnapshot]):
    site = SiteSnapshot(
        base_url="https://fixture.rankguard.dev", pages=pages, captured_at=datetime.now(UTC)
    )
    path.write_text(site.model_dump_json(), encoding="utf-8")


def test_diff_snapshots_exits_1_on_critical_regression(tmp_path):
    base_file, head_file = tmp_path / "base.json", tmp_path / "head.json"
    _write_site(
        base_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title="Home"
            )
        },
    )
    _write_site(
        head_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title=""
            )
        },
    )

    result = runner.invoke(app, ["diff-snapshots", str(base_file), str(head_file)])
    assert result.exit_code == 1
    assert "title_changed" in result.output or "RankGuard" in result.output


def test_diff_snapshots_exits_0_on_clean_pair(tmp_path):
    base_file, head_file = tmp_path / "base.json", tmp_path / "head.json"
    page = PageSnapshot(
        url="https://fixture.rankguard.dev/", path="/", status_code=200, title="Home"
    )
    _write_site(base_file, {"/": page})
    _write_site(head_file, {"/": page.model_copy()})

    result = runner.invoke(app, ["diff-snapshots", str(base_file), str(head_file)])
    assert result.exit_code == 0


def test_diff_snapshots_writes_json_and_markdown(tmp_path):
    base_file, head_file = tmp_path / "base.json", tmp_path / "head.json"
    _write_site(
        base_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title="Home"
            )
        },
    )
    _write_site(
        head_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title=""
            )
        },
    )
    json_out, md_out = tmp_path / "out.json", tmp_path / "out.md"

    result = runner.invoke(
        app,
        [
            "diff-snapshots",
            str(base_file),
            str(head_file),
            "--json",
            str(json_out),
            "--md",
            str(md_out),
        ],
    )
    assert result.exit_code == 1
    findings = json.loads(json_out.read_text(encoding="utf-8"))
    assert findings[0]["rule_id"] == "title_changed"
    assert "RankGuard" in md_out.read_text(encoding="utf-8")


def test_diff_snapshots_fail_on_never_always_exits_0(tmp_path):
    base_file, head_file = tmp_path / "base.json", tmp_path / "head.json"
    _write_site(
        base_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title="Home"
            )
        },
    )
    _write_site(
        head_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title=""
            )
        },
    )

    result = runner.invoke(
        app, ["diff-snapshots", str(base_file), str(head_file), "--fail-on", "never"]
    )
    assert result.exit_code == 0


def test_diff_snapshots_respects_ignore_rules_config(tmp_path):
    base_file, head_file = tmp_path / "base.json", tmp_path / "head.json"
    _write_site(
        base_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title="Home"
            )
        },
    )
    _write_site(
        head_file,
        {
            "/": PageSnapshot(
                url="https://fixture.rankguard.dev/", path="/", status_code=200, title=""
            )
        },
    )
    config_file = tmp_path / "rankguard.yml"
    config_file.write_text("ignore_rules:\n  - title_changed\n", encoding="utf-8")

    result = runner.invoke(
        app, ["diff-snapshots", str(base_file), str(head_file), "--config", str(config_file)]
    )
    assert result.exit_code == 0


def test_diff_snapshots_traffic_downgrades_critical_on_low_traffic_page(tmp_path):
    base_file, head_file = tmp_path / "base.json", tmp_path / "head.json"
    _write_site(
        base_file,
        {
            "/fr/about": PageSnapshot(
                url="https://fixture.rankguard.dev/fr/about",
                path="/fr/about",
                status_code=200,
                title="A propos",
            )
        },
    )
    _write_site(
        head_file,
        {
            "/fr/about": PageSnapshot(
                url="https://fixture.rankguard.dev/fr/about",
                path="/fr/about",
                status_code=200,
                title="",
            )
        },
    )
    traffic_file = tmp_path / "traffic.csv"
    traffic_file.write_text("path,clicks,impressions\n/fr/about,5,60\n", encoding="utf-8")

    result = runner.invoke(
        app,
        ["diff-snapshots", str(base_file), str(head_file), "--traffic", str(traffic_file)],
    )
    # title_changed on "/" is critical by default, but 5 clicks < low_traffic_clicks (10)
    # downgrades it to warning, so --fail-on critical (the default) exits 0.
    assert result.exit_code == 0
