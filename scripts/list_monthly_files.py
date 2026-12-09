#!/usr/bin/env python3
"""List YYYY-MM monthly CSV exports in deterministic chronological order."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

MONTH_PATTERN = re.compile(r"(?<!\d)(\d{4})[-_](\d{2})(?!\d)")


def monthly_files(input_dir: Path) -> list[tuple[str, Path]]:
    """Return CSVs with a YYYY-MM identifier, sorted by month then filename."""
    found: list[tuple[str, Path]] = []
    for path in input_dir.glob("*.csv"):
        match = MONTH_PATTERN.search(path.stem)
        if match:
            found.append((f"{match.group(1)}-{match.group(2)}", path))
    return sorted(found, key=lambda item: (item[0], item[1].name))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discover monthly CSV files in a directory")
    parser.add_argument("--input-dir", default="data/raw", help="directory containing monthly CSV exports")
    parser.add_argument("--expected", type=int, default=12, help="expected monthly file count (default: 12)")
    args = parser.parse_args(argv)
    files = monthly_files(Path(args.input_dir))
    print("Monthly CSV files (ordered):")
    for month, path in files:
        print(f"{month}: {path}")
    print(f"Count: {len(files)}")
    if len(files) < args.expected:
        print(f"ERROR: expected at least {args.expected} monthly CSV files, found {len(files)}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
