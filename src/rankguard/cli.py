"""RankGuard CLI entry point."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from rankguard.config import filter_findings as apply_config_filters
from rankguard.config import load_config, should_fail
from rankguard.diff import diff_site
from rankguard.impact import adjust as apply_traffic_impact
from rankguard.impact import load_traffic
from rankguard.llm.client import LLMClient, LLMError, make_client
from rankguard.llm.usage import UsageMeter
from rankguard.models import Finding, SiteSnapshot
from rankguard.report.html import render_html
from rankguard.report.markdown import render as render_markdown
from rankguard.snapshot.capture import capture_site

app = typer.Typer(help="SEO regression detector for pull requests.")
console = Console()


def _parse_labels(labels: str) -> set[str]:
    return {label.strip() for label in labels.split(",") if label.strip()}


def _print_table(findings: list[Finding]) -> None:
    if not findings:
        console.print("[green]No SEO regressions detected.[/green]")
        return
    table = Table(title="RankGuard findings")
    table.add_column("Severity")
    table.add_column("Rule")
    table.add_column("Page")
    table.add_column("Message")
    severity_order = {"critical": 0, "warning": 1, "info": 2}
    for finding in sorted(findings, key=lambda f: severity_order[f.severity]):
        color = {"critical": "red", "warning": "yellow", "info": "blue"}[finding.severity]
        table.add_row(
            f"[{color}]{finding.severity}[/{color}]",
            finding.rule_id,
            finding.page_path,
            finding.message,
        )
    console.print(table)


def _build_llm_client(model: str, meter: UsageMeter, cache_dir: str, prompt_version: str):
    """Real Mistral client behind the disk cache. Tests monkeypatch this."""
    return make_client(model, meter, cache_dir=cache_dir, prompt_version=prompt_version)


def _write_outputs(
    findings: list[Finding],
    json_out: Path | None,
    md_out: Path | None,
    html_out: Path | None,
    meta: dict,
) -> None:
    """JSON stays a plain list of findings unless the LLM layer ran; then it
    is {"findings": [...], "llm_usage": {...}}."""
    if json_out:
        payload: list | dict = [f.model_dump(mode="json") for f in findings]
        if meta.get("llm_usage") is not None:
            payload = {"findings": payload, "llm_usage": meta["llm_usage"]}
        json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    if md_out:
        md_out.write_text(
            render_markdown(findings, llm_usage=meta.get("llm_usage")), encoding="utf-8"
        )
    if html_out:
        html_out.write_text(render_html(findings, meta), encoding="utf-8")


def _run_diff(
    base_site: SiteSnapshot,
    head_site: SiteSnapshot,
    labels: set[str],
    config_path: Path | None,
    json_out: Path | None,
    md_out: Path | None,
    fail_on: str | None,
    traffic_path: Path | None = None,
    html_out: Path | None = None,
    llm: bool = False,
    llm_model: str | None = None,
    max_llm_cost: float | None = None,
) -> int:
    cfg = load_config(config_path)
    findings = diff_site(base_site, head_site, labels)
    findings = apply_config_filters(findings, cfg)

    if traffic_path:
        traffic = load_traffic(traffic_path)
        findings = apply_traffic_impact(
            findings, traffic, cfg.low_traffic_clicks, cfg.high_traffic_clicks
        )

    meta = {
        "base_url": base_site.base_url,
        "head_url": head_site.base_url,
        "generated_at": datetime.now(UTC).isoformat(),
    }

    if llm:
        meter = UsageMeter(
            max_calls=cfg.llm.max_calls_per_run,
            max_cost_usd=max_llm_cost if max_llm_cost is not None else cfg.llm.max_cost_usd_per_run,
        )
        findings = _run_judge(findings, base_site, head_site, cfg, meter, llm_model)
        meta["llm_usage"] = meter.summary().model_dump()
        console.print(meter.summary().line())

    _print_table(findings)
    _write_outputs(findings, json_out, md_out, html_out, meta)

    effective_fail_on = fail_on or cfg.fail_on
    return 1 if should_fail(findings, effective_fail_on) else 0


def _run_judge(
    findings: list[Finding],
    base_site: SiteSnapshot,
    head_site: SiteSnapshot,
    cfg,
    meter: UsageMeter,
    llm_model: str | None,
) -> list[Finding]:
    from rankguard.llm.judge import PROMPT_VERSION, judge_findings

    model = llm_model or cfg.llm.judge_model
    client: LLMClient | None
    try:
        client = _build_llm_client(model, meter, cfg.llm.cache_dir, PROMPT_VERSION)
    except LLMError as exc:
        console.print(f"[yellow]--llm: judge disabled ({exc.reason}); rules-only output.[/yellow]")
        client = None
    return judge_findings(
        findings, base_site, head_site, client, batch_size=cfg.llm.judge_batch_size
    )


@app.command()
def snapshot(
    url: str = typer.Argument(..., help="Site to crawl, e.g. http://localhost:3000"),
    output: Path = typer.Option(..., "-o", "--output", help="Where to write the snapshot JSON"),
    render: bool = typer.Option(
        False, "--render", help="Also capture rendered-HTML word counts via Playwright"
    ),
    paths: Path | None = typer.Option(
        None, "--paths", help="Extra file of newline-separated paths to include"
    ),
) -> None:
    """Crawl URL and write a SiteSnapshot as JSON to --output."""
    site = asyncio.run(capture_site(url, paths_file=paths, render=render))
    output.write_text(site.model_dump_json(indent=2), encoding="utf-8")
    typer.echo(f"Captured {len(site.pages)} pages from {url} -> {output}")


@app.command()
def diff(
    base: str = typer.Option(..., "--base", help="Production site URL"),
    head: str = typer.Option(..., "--head", help="Preview deployment URL"),
    labels: str = typer.Option("", "--labels", help="Comma-separated labels"),
    config: Path | None = typer.Option(None, "--config", help="Path to rankguard.yml"),
    json_out: Path | None = typer.Option(None, "--json", help="Write findings as JSON"),
    md_out: Path | None = typer.Option(None, "--md", help="Write findings as Markdown"),
    html_out: Path | None = typer.Option(
        None, "--html", help="Write findings as a self-contained HTML report"
    ),
    fail_on: str | None = typer.Option(
        None, "--fail-on", help="critical|warning|never (default: critical, or rankguard.yml)"
    ),
    traffic: Path | None = typer.Option(
        None, "--traffic", help="Path to a path,clicks,impressions CSV for impact weighting"
    ),
    llm: bool = typer.Option(
        False, "--llm", help="Let the LLM judge re-rate ambiguous findings (needs MISTRAL_API_KEY)"
    ),
    llm_model: str | None = typer.Option(
        None, "--llm-model", help="Override the judge model from rankguard.yml"
    ),
    max_llm_cost: float | None = typer.Option(
        None, "--max-llm-cost", help="Per-run LLM budget in USD (default from rankguard.yml)"
    ),
) -> None:
    """Snapshot BASE and HEAD, diff them, and report SEO regressions."""
    base_site = asyncio.run(capture_site(base))
    head_site = asyncio.run(capture_site(head))
    exit_code = _run_diff(
        base_site,
        head_site,
        _parse_labels(labels),
        config,
        json_out,
        md_out,
        fail_on,
        traffic,
        html_out,
        llm=llm,
        llm_model=llm_model,
        max_llm_cost=max_llm_cost,
    )
    raise typer.Exit(code=exit_code)


@app.command(name="diff-snapshots")
def diff_snapshots(
    base_file: Path = typer.Argument(..., help="Base SiteSnapshot JSON file"),
    head_file: Path = typer.Argument(..., help="Head SiteSnapshot JSON file"),
    labels: str = typer.Option("", "--labels", help="Comma-separated labels"),
    config: Path | None = typer.Option(None, "--config", help="Path to rankguard.yml"),
    json_out: Path | None = typer.Option(None, "--json", help="Write findings as JSON"),
    md_out: Path | None = typer.Option(None, "--md", help="Write findings as Markdown"),
    html_out: Path | None = typer.Option(
        None, "--html", help="Write findings as a self-contained HTML report"
    ),
    fail_on: str | None = typer.Option(
        None, "--fail-on", help="critical|warning|never (default: critical, or rankguard.yml)"
    ),
    traffic: Path | None = typer.Option(
        None, "--traffic", help="Path to a path,clicks,impressions CSV for impact weighting"
    ),
    llm: bool = typer.Option(
        False, "--llm", help="Let the LLM judge re-rate ambiguous findings (needs MISTRAL_API_KEY)"
    ),
    llm_model: str | None = typer.Option(
        None, "--llm-model", help="Override the judge model from rankguard.yml"
    ),
    max_llm_cost: float | None = typer.Option(
        None, "--max-llm-cost", help="Per-run LLM budget in USD (default from rankguard.yml)"
    ),
) -> None:
    """Diff two already-captured SiteSnapshot JSON files (offline, no network)."""
    base_site = SiteSnapshot.model_validate_json(base_file.read_text(encoding="utf-8"))
    head_site = SiteSnapshot.model_validate_json(head_file.read_text(encoding="utf-8"))
    exit_code = _run_diff(
        base_site,
        head_site,
        _parse_labels(labels),
        config,
        json_out,
        md_out,
        fail_on,
        traffic,
        html_out,
        llm=llm,
        llm_model=llm_model,
        max_llm_cost=max_llm_cost,
    )
    raise typer.Exit(code=exit_code)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind address"),
    port: int = typer.Option(8000, "--port", help="Bind port"),
) -> None:
    """Run the playground web app (FastAPI + uvicorn)."""
    import uvicorn

    from rankguard.server.app import app as fastapi_app

    uvicorn.run(fastapi_app, host=host, port=port)


if __name__ == "__main__":
    app()
