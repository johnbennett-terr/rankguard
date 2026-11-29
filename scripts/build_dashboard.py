"""Builds web/dashboard/index.html from docs/eval-history.jsonl: summary
cards, per-branch and per-rule tables from the latest run, and recall/
precision-over-time charts (inline SVG) across the whole history.

Self-contained like the HTML report: inline CSS, no CDN, no JS framework.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HISTORY_PATH = ROOT / "docs" / "eval-history.jsonl"
OUTPUT_PATH = ROOT / "web" / "dashboard" / "index.html"

sys.path.insert(0, str(ROOT / "src"))


def load_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            entries.append(json.loads(line))
    return entries


def all_known_rule_ids() -> list[str]:
    from rankguard.rules.registry import PAGE_RULES, SITE_RULES

    ids = set()
    for fn in list(PAGE_RULES) + list(SITE_RULES):
        module = sys.modules[fn.__module__]
        rule_id = getattr(module, "RULE_ID", None)
        if rule_id:
            ids.add(rule_id)
    return sorted(ids)


def _svg_line_chart(
    values: list[float], *, width: int = 560, height: int = 120, color: str, y_max: float = 1.0
) -> str:
    if not values:
        return '<p class="empty">No history yet.</p>'

    n = len(values)
    pad = 10
    plot_w = width - 2 * pad
    plot_h = height - 2 * pad

    def point(i: int, v: float) -> tuple[float, float]:
        x = pad if n == 1 else pad + (i / (n - 1)) * plot_w
        y = pad + plot_h - min(v, y_max) / y_max * plot_h
        return x, y

    coords = [point(i, v) for i, v in enumerate(values)]
    circles = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}" />' for x, y in coords
    )

    if n == 1:
        return (
            f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-label="single data point">{circles}</svg>'
        )

    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    return (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">'
        f'<polyline points="{polyline}" fill="none" stroke="{color}" stroke-width="2" />'
        f"{circles}</svg>"
    )


def build_dashboard_html(history: list[dict]) -> str:
    if not history:
        latest: dict = {
            "recall": 0.0,
            "precision": 0.0,
            "false_positives": 0,
            "branches": {},
            "rule_hits": {},
            "timestamp": "",
            "git_sha": "",
        }
    else:
        latest = history[-1]

    recall_pct = f"{latest['recall']:.0%}"
    precision_pct = f"{latest['precision']:.0%}"
    branch_count = len(latest["branches"])

    branch_rows = []
    for name, b in sorted(latest["branches"].items()):
        noise = b["non_info_findings"] - b["expected"]
        status = "hit" if b["hit"] >= b["expected"] and b["expected"] > 0 else "miss"
        if b["expected"] == 0:
            status = "control"
        branch_rows.append(
            f"<tr><td>{html.escape(name)}</td><td>{b['expected']}</td><td>{b['hit']}</td>"
            f"<td>{b['non_info_findings']}</td><td>{noise}</td>"
            f'<td class="status-{status}">{status}</td></tr>'
        )

    known_rules = all_known_rule_ids()
    rule_hits = latest["rule_hits"]
    rule_rows = []
    for rule_id in known_rules:
        hits = rule_hits.get(rule_id, 0)
        covered = "covered" if hits > 0 else "uncovered"
        rule_rows.append(
            f"<tr><td>{html.escape(rule_id)}</td><td>{hits}</td>"
            f'<td class="status-{covered}">{covered}</td></tr>'
        )

    recall_chart = _svg_line_chart([e["recall"] for e in history], color="#2563eb")
    precision_chart = _svg_line_chart(
        [min(e["precision"], 1.5) for e in history], color="#2f9e44", y_max=1.5
    )

    branch_rows_html = "".join(branch_rows) or (
        '<tr><td colspan="6" class="empty">No branches in history.</td></tr>'
    )
    rule_rows_html = "".join(rule_rows) or (
        '<tr><td colspan="3" class="empty">No rules discovered.</td></tr>'
    )
    cards = [
        ("Recall", recall_pct),
        ("Precision", precision_pct),
        ("False positives", latest["false_positives"]),
        ("Branches", branch_count),
    ]
    cards_html = "".join(
        f'<div class="card"><div class="label">{label}</div><div class="value">{value}</div></div>'
        for label, value in cards
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RankGuard Eval Dashboard</title>
<style>
  :root {{
    --bg: #ffffff; --bg-alt: #f6f7f9; --fg: #1a1d21; --muted: #5b6168;
    --border: #e1e4e8; --accent: #2563eb; --good: #2f9e44; --bad: #b42318;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #15181c; --bg-alt: #1d2126; --fg: #e7e9ea; --muted: #9aa1a8;
      --border: #30353b; --accent: #6ab0ff; --good: #5ec26a; --bad: #ff6b5e;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    background: var(--bg); color: var(--fg); margin: 0; padding: 1.5rem;
    font-family: -apple-system, system-ui, "Segoe UI", Roboto, sans-serif; line-height: 1.5;
  }}
  h1 {{ font-size: 1.4rem; margin: 0 0 0.25rem; }}
  .meta {{ color: var(--muted); font-size: 0.9rem; margin-bottom: 1.25rem; }}
  .cards {{ display: flex; flex-wrap: wrap; gap: 1rem; margin-bottom: 1.5rem; }}
  .card {{
    background: var(--bg-alt); border: 1px solid var(--border); border-radius: 8px;
    padding: 1rem 1.25rem; min-width: 140px;
  }}
  .card .label {{ color: var(--muted); font-size: 0.8rem; text-transform: uppercase; }}
  .card .value {{ font-size: 1.6rem; font-weight: 700; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 1.5rem; font-size: 0.9rem; }}
  th, td {{ text-align: left; padding: 0.5rem 0.6rem; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-weight: 600; font-size: 0.8rem; text-transform: uppercase; }}
  .status-hit, .status-covered {{ color: var(--good); }}
  .status-miss, .status-uncovered {{ color: var(--bad); }}
  .status-control {{ color: var(--muted); }}
  .charts {{ display: flex; flex-wrap: wrap; gap: 2rem; margin-bottom: 1.5rem; }}
  .chart h3 {{ font-size: 0.95rem; margin: 0 0 0.4rem; }}
  .empty {{ color: var(--muted); font-style: italic; }}
</style>
</head>
<body>
<header>
  <h1>RankGuard Eval Dashboard</h1>
  <div class="meta">
    Latest run: {html.escape(str(latest.get("timestamp", "-")))}
    &middot; {html.escape(str(latest.get("git_sha", "-"))[:12])}
    &middot; {len(history)} run(s) in history
  </div>
</header>

<section class="cards">
  {cards_html}
</section>

<section class="charts">
  <div class="chart">
    <h3>Recall over time</h3>
    {recall_chart}
  </div>
  <div class="chart">
    <h3>Precision over time</h3>
    {precision_chart}
  </div>
</section>

<h2>Per-branch (latest run)</h2>
<table>
  <thead><tr>
    <th>Branch</th><th>Expected</th><th>Hit</th>
    <th>Non-info findings</th><th>Noise</th><th>Status</th>
  </tr></thead>
  <tbody>
    {branch_rows_html}
  </tbody>
</table>

<h2>Per-rule coverage (latest run)</h2>
<table>
  <thead><tr><th>Rule</th><th>Hits</th><th>Status</th></tr></thead>
  <tbody>
    {rule_rows_html}
  </tbody>
</table>
</body>
</html>
"""


def main() -> int:
    history = load_history(HISTORY_PATH)
    html_out = build_dashboard_html(history)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(html_out, encoding="utf-8")
    print(f"wrote {OUTPUT_PATH} from {len(history)} history entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
