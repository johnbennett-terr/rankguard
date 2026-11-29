"""Generates fixtures/traffic.csv: synthetic clicks/impressions per fixture
path, skewed so home and widget-a are high-traffic and /fr/about is
deliberately low-traffic (per PLAN Phase 5). Run once; the output is
committed, this script is just how it was produced.
"""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "fixtures" / "traffic.csv"

# path, clicks, impressions
ROWS = [
    ("/", 5000, 20000),
    ("/products", 1200, 6000),
    ("/products/widget-a", 2000, 9000),
    ("/products/widget-b", 300, 1800),
    ("/products/widget-c", 150, 900),
    ("/products/widget-d", 80, 600),
    ("/blog", 400, 2500),
    ("/blog/hello-world", 60, 500),
    ("/blog/choosing-the-right-widget", 500, 3000),
    ("/blog/widget-maintenance-schedule", 90, 700),
    ("/blog/shipping-and-returns-explained", 70, 600),
    ("/blog/customer-spotlight-cabinetry-shop", 40, 400),
    ("/blog/five-years-of-acme-widgets", 55, 450),
    ("/about", 120, 900),
    ("/fr/about", 5, 60),
    ("/docs/getting-started", 200, 1200),
]


def main() -> None:
    with open(OUTPUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["path", "clicks", "impressions"])
        writer.writerows(ROWS)
    print(f"wrote {len(ROWS)} rows to {OUTPUT}")


if __name__ == "__main__":
    main()
