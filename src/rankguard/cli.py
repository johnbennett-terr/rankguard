"""RankGuard CLI entry point."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer

from rankguard.snapshot.capture import capture_site

app = typer.Typer(help="SEO regression detector for pull requests.")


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
def compare(
    before: str = typer.Argument(..., help="Production site URL"),
    after: str = typer.Argument(..., help="Preview deployment URL"),
    llm: bool = typer.Option(False, "--llm", help="Enable LLM-based semantic judgment"),
) -> None:
    """Compare BEFORE and AFTER sites and report SEO regressions."""
    raise NotImplementedError("Implemented in Phase 4 (rankguard diff)")


if __name__ == "__main__":
    app()
