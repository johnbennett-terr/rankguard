"""RankGuard CLI entry point."""

from __future__ import annotations

import typer

app = typer.Typer(help="SEO regression detector for pull requests.")


@app.command()
def compare(
    before: str = typer.Argument(..., help="Production site URL"),
    after: str = typer.Argument(..., help="Preview deployment URL"),
    llm: bool = typer.Option(False, "--llm", help="Enable LLM-based semantic judgment"),
) -> None:
    """Compare BEFORE and AFTER sites and report SEO regressions."""
    raise NotImplementedError("Implemented in Phase 2+")


if __name__ == "__main__":
    app()
