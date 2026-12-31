"""One-command end-to-end CivicPulse warehouse rebuild."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Support direct execution from a source checkout without installing the package.
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from civicpulse import checks, loader, measures, warehouse

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def run_pipeline(raw_dir: Path, db_path: Path) -> int:
    """Run the full CivicPulse pipeline programmatically for any raw_dir and db_path."""
    if sys.version_info < (3, 11):
        print("ERROR: CivicPulse requires Python 3.11 or higher.", file=sys.stderr)
        return 1

    print(f"CivicPulse end-to-end rebuild — Python {sys.version.split()[0]}")
    files = sorted(raw_dir.glob("*.csv"), key=lambda path: path.name)
    print(f"\n1/4: Raw docket loader ({len(files)} monthly CSV file(s))")
    if files:
        results = loader.load_batch(files, db_path)
        for result in results:
            print(f"  {result['source_file']}: {result['status']}")
        if any(result.get("status") != "SUCCESS" for result in results):
            print("ERROR: one or more monthly files failed; see etl_run_log.", file=sys.stderr)
            return 1
    else:
        print(f"  No CSV files in {raw_dir}; building an empty warehouse (no fixture fallback).")

    print("\n2/4: Data quality checks")
    checks.run()
    print("\n3/4: DuckDB warehouse SQL build")
    warehouse.initialize_warehouse(db_path)
    print(f"  SQL build complete: {db_path}")
    print("\n4/4: Service measures")
    measures.run()
    print("\nAll pipeline steps completed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Load raw monthly CSVs, then rebuild all SQL warehouse tables.

    ``--raw-dir`` and ``--database`` make clean rebuilds reproducible in tests
    and local environments. An empty raw directory is valid: initialize an
    empty warehouse rather than inventing or copying sample consumer data.
    """
    parser = argparse.ArgumentParser(description="Rebuild the CivicPulse warehouse")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data" / "raw",
                        help="directory of source monthly CSVs (default: data/raw)")
    parser.add_argument("--database", type=Path, default=warehouse.DEFAULT_DATABASE,
                        help="DuckDB destination (default: data/warehouse/civicpulse.duckdb)")
    args = parser.parse_args([] if argv is None else argv)

    return run_pipeline(args.raw_dir, args.database)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
