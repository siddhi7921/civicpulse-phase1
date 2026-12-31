"""Populate canonical KPI tables in report/findings.md from DuckDB.

Usage:
    python scripts/generate_report_metrics.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from civicpulse.measures import (
    get_all_measures,
    get_median_time_to_close,
    get_open_backlog,
    get_p90_time_to_close,
    get_share_closed_within_allowed_time,
    get_volume,
)
from civicpulse.warehouse import DEFAULT_DATABASE

REPORT_PATH = ROOT / "report" / "findings.md"


def _fmt_num(val: float | int | None, suffix: str = "") -> str:
    if val is None:
        return "N/A"
    if isinstance(val, int):
        return f"{val:,}{suffix}"
    return f"{val:.2f}{suffix}"


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100.0:.2f}%"


def build_metrics_table(db_path: Path) -> str:
    overall = get_all_measures(db_path)
    urban = get_all_measures(db_path, area="URBAN")
    rural = get_all_measures(db_path, area="RURAL")

    lines = [
        "| Measure | Function (`measures.py`) | Overall | Urban | Rural | Notes |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
        f"| **Volume** | `get_volume()` | {_fmt_num(overall['volume'])} | {_fmt_num(urban['volume'])} | {_fmt_num(rural['volume'])} | All in-scope logged dockets |",
        f"| **Median Close Time (hrs)** | `get_median_time_to_close()` | {_fmt_num(overall['median_time_to_close_hours'])} | {_fmt_num(urban['median_time_to_close_hours'])} | {_fmt_num(rural['median_time_to_close_hours'])} | Closed dockets (`quantile_cont` 0.50) |",
        f"| **P90 Close Time (hrs)** | `get_p90_time_to_close()` | {_fmt_num(overall['p90_time_to_close_hours'])} | {_fmt_num(urban['p90_time_to_close_hours'])} | {_fmt_num(rural['p90_time_to_close_hours'])} | Closed dockets (`quantile_cont` 0.90) |",
        f"| **Open Backlog** | `get_open_backlog()` | {_fmt_num(overall['open_backlog'])} | {_fmt_num(urban['open_backlog'])} | {_fmt_num(rural['open_backlog'])} | `closed_at IS NULL` or `OPEN`/`PENDING` |",
        f"| **SLA Share (%)** | `get_share_closed_within_allowed_time()` | {_fmt_pct(overall['share_closed_within_allowed_time'])} | {_fmt_pct(urban['share_closed_within_allowed_time'])} | {_fmt_pct(rural['share_closed_within_allowed_time'])} | 4h Urban / 24h Rural NO SUPPLY; planned shutdowns excluded |",
    ]
    return "\n".join(lines)


def main() -> int:
    db_path = Path(DEFAULT_DATABASE)
    if not db_path.is_file():
        print(
            f"[generate_report_metrics] DuckDB warehouse not found at {db_path}. "
            "Load the 12 monthly CSVs with `python pipeline.py` first."
        )
        return 1

    table = build_metrics_table(db_path)
    content = REPORT_PATH.read_text(encoding="utf-8")
    updated = re.sub(
        r"<!-- METRICS_START -->.*?<!-- METRICS_END -->",
        f"<!-- METRICS_START -->\n{table}\n<!-- METRICS_END -->",
        content,
        flags=re.DOTALL,
    )
    REPORT_PATH.write_text(updated, encoding="utf-8")
    print(f"[generate_report_metrics] Updated {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
